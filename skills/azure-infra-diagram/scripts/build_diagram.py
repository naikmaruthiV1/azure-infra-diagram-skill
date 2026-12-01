#!/usr/bin/env python3
"""Build an Azure infrastructure diagram from a model JSON file.

Usage:
    python build_diagram.py model.json --out OUTDIR

Writes OUTDIR/diagram.svg, OUTDIR/<name>.drawio and OUTDIR/<name>.html
(interactive page with tabs: diagram, IP plan, peerings, observations).
See references/model-schema.md for the model format.
"""
import argparse, html, json, os, sys, xml.dom.minidom

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from diagram_lib import D, tw, wrap  # noqa: E402

# ------------------------------------------------------------------ palette
C = dict(hub='#0078d4', peer='#c2410c', none='#8a8f98', er='#7a3db8', s2s='#107c10', p2s='#00838f',
         inet='#d83b01', uks='#0f6cbd', ukw='#7e57c2', ink='#1b2733', sub='#5b6670', policy='#8a6d00',
         r1='#0f6cbd', r2='#7e57c2', r3='#00838f', r4='#b45309')
HUB, PEER, NONE = 'hub', 'peer', 'none'
VSTYLE = {HUB: dict(fill='#f2f8fe', stroke=C['hub'], dash=None, badge='vWAN / hub connection', bfill=C['hub']),
          PEER: dict(fill='#fff6ef', stroke=C['peer'], dash='6,4', badge='Direct VNet peering', bfill=C['peer']),
          NONE: dict(fill='#f6f6f7', stroke=C['none'], dash='6,4', badge='Not hub-connected', bfill=C['none'])}
SCOPE_COL = {'reg': ('#e6f4ea', '#137333'), 'xr': ('#efe7fb', '#6a3fb5'), 'ext': ('#fde8e8', '#b42318')}
CONN_STYLE = {'er': (C['er'], None), 's2s': (C['s2s'], None), 'p2s': (C['p2s'], None), 'inet': (C['inet'], '9,5'),
              'other': ('#475569', None)}


def col(v, default='#5b6670'):
    if not v: return default
    return C.get(v, v)


def place_rect(d, idx, rid, x, y, w, h, **kw):
    d.items.insert(idx, dict(t='rect', id=rid, x=x, y=y, w=w, h=h, fill=kw.get('fill', '#fff'),
                             stroke=kw.get('stroke', '#999'), sw=kw.get('sw', 1), dash=kw.get('dash'),
                             r=kw.get('r', 6), parent=kw.get('parent'), opacity=1, shadow=kw.get('shadow', False)))


# ------------------------------------------------------------------ building blocks
def tile(d, x, y, w, ic, title, lines, color, parent, h=None, ips=None, ip_label=None):
    idx, rid = len(d.items), d.nid()
    d.icon(ic, x + 10, y + 10, 34, parent=rid)
    th = d.text(x + 52, y + 8, w - 60, title, fs=12.5, bold=True, color=C['ink'], parent=rid)
    bh = d.text(x + 52, y + 8 + th, w - 60, lines or '', fs=10.8, color=C['sub'], parent=rid) if lines else 0
    cy = y + 8 + th + bh + 6
    if ips:
        d.text(x + 12, cy, w - 24, [ip_label or f'Public IP addresses ({len(ips)})'], fs=11, bold=True, color=C['inet'], parent=rid)
        cy += 18
        cy += ip_chips(d, x + 12, cy, w - 24, ips, rid) + 10
    hh = h or max(56, cy - y + 4)
    place_rect(d, idx, rid, x, y, w, hh, fill='#ffffff', stroke=color, sw=1.4, r=6, parent=parent, shadow=True)
    return hh


def ip_chips(d, x, y, w, ips, parent):
    fs = 10.8; cw = 6.6 * 15 + 16; ch = 19; gap = 6
    per = max(1, int((w + gap) // (cw + gap)))
    for i, ip in enumerate(ips):
        cx = x + (i % per) * (cw + gap); cy = y + (i // per) * (ch + gap)
        d.rect(cx, cy, cw, ch, fill='#fff4ee', stroke=C['inet'], sw=1, r=4, parent=parent)
        d.text(cx + cw / 2, cy + 3, cw, [ip], fs=fs, bold=True, color='#9a3412', anchor='middle', parent=parent,
               family='Consolas, Menlo, monospace')
    return ((len(ips) + per - 1) // per) * (ch + gap) - gap


def measure(fn, *a, **k):
    scratch = D()
    return fn(scratch, *a, **k)


def table_block(d, x, y, w, spec, parent):
    """Titled block with an intro paragraph and a table. spec: icon,title,text,columns[{title,width}],rows,color."""
    idx, rid = len(d.items), d.nid()
    color = col(spec.get('color'), '#f38020')
    cy = y + 8
    if spec.get('icon'): d.icon(spec['icon'], x + 10, cy + 2, 34, parent=rid)
    cy += d.text(x + 52, cy, w - 60, spec.get('title', ''), fs=12.5, bold=True, color=C['ink'], parent=rid)
    if spec.get('text'):
        cy += d.text(x + 52, cy, w - 62, spec['text'], fs=10.8, color=C['sub'], parent=rid)
    cy += 8
    cols = spec['columns']; tx0 = x + 10; tw_ = w - 20
    tot = sum(c.get('width', 1) for c in cols)
    cws = [tw_ * c.get('width', 1) / tot for c in cols]
    cxs = [tx0]
    for cw in cws[:-1]: cxs.append(cxs[-1] + cw)
    d.rect(tx0, cy, tw_, 24, fill=color, stroke=color, r=4, parent=rid)
    for c, cx, cw in zip(cols, cxs, cws):
        d.text(cx + 8, cy + 5, cw - 10, [c['title']], fs=11, bold=True, color='#ffffff', parent=rid)
    cy += 24
    for i, row in enumerate(spec['rows']):
        ridx = len(d.items); ry = cy; rh = 0
        for j, (cell, cx, cw) in enumerate(zip(row, cxs, cws)):
            mono = cols[j].get('mono', False)
            rh = max(rh, d.text(cx + 8, ry + 6, cw - 14, str(cell), fs=10.6, bold=(j == 0), color=C['ink'] if j == 0 else C['sub'],
                                parent=rid, family='Consolas, Menlo, monospace' if mono else None))
        rh += 12
        place_rect(d, ridx, d.nid(), tx0, ry, tw_, rh, fill='#ffffff' if i % 2 == 0 else '#f7f9fb', stroke='#dfe5eb', sw=0.8, r=0, parent=rid)
        cy += rh
    cy += 8
    place_rect(d, idx, rid, x, y, w, cy - y, fill='#ffffff', stroke=color, sw=1.6, r=6, parent=parent, shadow=True)
    return cy - y


def draw_items(d, x, y, w, items, parent, columns=1):
    """Draw a list of external-box items; supports tile, table and row (side-by-side tiles)."""
    if columns > 1:
        cw = (w - 10 * (columns - 1)) / columns
        ys = [y] * columns
        for i, it in enumerate(items):
            c = i % columns
            ys[c] += draw_items(d, x + c * (cw + 10), ys[c], cw, [it], parent)
        return max(ys) - y
    cy = y
    for it in items:
        t = it.get('type', 'tile')
        if t == 'table':
            cy += table_block(d, x, cy, w, it, parent) + 8
        elif t == 'row':
            n = len(it['tiles']); tw2 = (w - 10 * (n - 1)) / n
            hs = [measure(tile, 0, 0, tw2, s['icon'], s['title'], s.get('text', ''), '#cfd6dd', None) for s in it['tiles']]
            for i, s in enumerate(it['tiles']):
                tile(d, x + i * (tw2 + 10), cy, tw2, s['icon'], s['title'], s.get('text', ''), '#cfd6dd', parent, h=max(hs))
            cy += max(hs) + 8
        else:
            cy += tile(d, x, cy, w, it['icon'], it['title'], it.get('text', ''), '#cfd6dd', parent) + 8
    return cy - y


def peer_table(d, x, y, w, peers, parent, big=False):
    idx, rid = len(d.items), d.nid()
    f1 = 12.5 if big else 11.5; f2 = 11 if big else 10.3
    cy = y + 8
    d.text(x + 12, cy, w - 24, [f'Direct VNet peerings ({len(peers)})'], fs=f1 + 0.5, bold=True, color=C['peer'], parent=rid)
    cy += f1 + 12
    namew = max(len(p['name']) * f1 * 0.6 for p in peers) + 10
    for p in peers:
        ridx, rrid = len(d.items), d.nid(); ry = cy
        sfill, scol = SCOPE_COL.get(p.get('scope', 'reg'), SCOPE_COL['reg'])
        pill = p.get('scope_label') or {'reg': 'Regional', 'xr': 'Cross-region', 'ext': 'External subscription'}[p.get('scope', 'reg')]
        pw = tw(pill, f2, True) + 16
        d.rect(x + w - 10 - pw, ry + 5, pw, f2 + 9, fill=sfill, stroke=scol, sw=1, r=(f2 + 9) / 2, parent=rrid)
        d.text(x + w - 10 - pw / 2, ry + 8, pw, [pill], fs=f2, bold=True, color=scol, anchor='middle', parent=rrid)
        d.text(x + 14, ry + 6, namew, [p['name']], fs=f1, bold=True, color='#7c2d12', parent=rrid, family='Consolas, Menlo, monospace')
        ax = x + 14 + namew
        d.text(ax, ry + 5, 24, ['→'], fs=f1 + 1, bold=True, color=C['peer'], parent=rrid)
        rem_w = w - 24 - (ax + 24 - x) - pw - 12
        rl = wrap(p['remote'], f1 + 0.5, rem_w, True)
        d.text(ax + 24, ry + 5, rem_w, rl, fs=f1 + 0.5, bold=True, color=C['ink'], parent=rrid)
        hh = 6 + max(len(rl) * (f1 + 0.5) * 1.3, f2 + 10) + 2
        bits = []
        if p.get('remote_subscription'): bits.append('Remote subscription: ' + p['remote_subscription'])
        if p.get('remote_rg'): bits.append(p['remote_rg'])
        if p.get('state'): bits.append(p['state'])
        if 'forwarded' in p: bits.append('forwarded traffic ' + ('allowed' if p['forwarded'] else 'blocked'))
        if bits: hh += d.text(x + 14, ry + hh, w - 40, ' · '.join(bits), fs=f2, color=C['sub'], parent=rrid) + 5
        place_rect(d, ridx, rrid, x + 6, ry, w - 12, hh, fill='#ffffff', stroke='#f1c9ad', sw=1, r=4, parent=rid)
        cy += hh + 5
    place_rect(d, idx, rid, x, y, w, cy - y + 3, fill='#fff3ea', stroke=C['peer'], sw=1.6 if big else 1.2, dash='6,4', r=6, parent=parent)
    return cy - y + 3


def vnet_card(d, x, y, w, v, parent):
    st = VSTYLE[v.get('state', HUB)]
    idx, rid = len(d.items), d.nid()
    cy = y + 8
    d.icon('vnet', x + 8, cy, 22, parent=rid)
    badge = v.get('badge') or st['badge']
    bw = tw(badge, 10, True) + 14
    nl = wrap(v['name'], 13, w - 50 - bw - 10, True)
    d.text(x + 36, cy - 1, w - 50 - bw, nl, fs=13, bold=True, color=C['ink'], parent=rid)
    d.badge(x + w - bw - 8, cy, badge, st['bfill'], fs=10, parent=rid)
    cy += max(24, len(nl) * 17) + 1
    meta = ' · '.join(p for p in [v.get('cidr'), v.get('role'), v.get('dns')] if p)
    if meta: cy += d.text(x + 36, cy - 4, w - 46, meta, fs=11, color=C['sub'], parent=rid) + 2
    for sn in v.get('subnets', []):
        name, pfx, res, ic = (list(sn) + ['', '', 'subnet'])[:4] if isinstance(sn, (list, tuple)) else \
            (sn['name'], sn.get('prefix', ''), sn.get('text', ''), sn.get('icon', 'subnet'))
        sidx, sid = len(d.items), d.nid(); sy = cy
        d.icon(ic or 'subnet', x + 18, sy + 5, 16, parent=sid)
        pw = tw(pfx, 11, True) + 4
        d.text(x + 40, sy + 4, w - 70 - pw, [name], fs=11.5, bold=True, color=C['ink'], parent=sid)
        d.text(x + w - 16, sy + 4, pw, [pfx], fs=11, bold=True, color=st['stroke'] if v.get('state', HUB) != NONE else '#555',
               anchor='end', parent=sid, family='Consolas, Menlo, monospace')
        hh = 21
        if res: hh += d.text(x + 40, sy + 20, w - 66, res, fs=10.5, color=C['sub'], parent=sid)
        hh += 4
        place_rect(d, sidx, sid, x + 10, sy, w - 20, hh, fill='#ffffff', stroke='#d5dde5', r=4, parent=rid)
        cy += hh + 4
    if v.get('peerings'):
        cy += 2 + peer_table(d, x + 10, cy + 2, w - 20, v['peerings'], rid, big=(v.get('state') == PEER)) + 4
    place_rect(d, idx, rid, x, y, w, cy - y + 6, fill=st['fill'], stroke=st['stroke'], sw=1.4, dash=st['dash'], r=6, parent=parent)
    return cy - y + 6


def services_grid(d, x, y, w, services, parent, cols=2):
    if not services: return 0
    cw = (w - 10 * (cols - 1)) / cols; cy = y
    for i in range(0, len(services), cols):
        rh = 0
        for j, s in enumerate(services[i:i + cols]):
            ic, t, txt = (s['icon'], s['title'], s.get('text', '')) if isinstance(s, dict) else s
            cx = x + j * (cw + 10)
            d.icon(ic, cx, cy + 2, 26, parent=parent)
            th = d.text(cx + 33, cy, cw - 36, t, fs=11.5, bold=True, color=C['ink'], parent=parent)
            sh = d.text(cx + 33, cy + th, cw - 36, txt, fs=10.5, color=C['sub'], parent=parent) if txt else 0
            rh = max(rh, th + sh, 30)
        cy += rh + 8
    return cy - y


def sub_box(d, x, y, w, s, parent):
    idx, rid = len(d.items), d.nid()
    d.icon(s.get('icon', 'sub'), x + 10, y + 9, 22, parent=rid)
    d.text(x + 38, y + 8, w - 50, [s['name']], fs=14.5, bold=True, color=C['ink'], parent=rid)
    sub = s.get('caption') or (('Subscription ' + s['id']) if s.get('id') else '')
    if sub: d.text(x + 38, y + 27, w - 50, [sub], fs=10, color='#7a8590', parent=rid)
    cy = y + 48
    for v in s.get('vnets', []): cy += vnet_card(d, x + 10, cy, w - 20, v, rid) + 8
    if s.get('services'): cy += 2 + services_grid(d, x + 14, cy + 2, w - 28, s['services'], rid)
    h = cy - y + 4
    place_rect(d, idx, d.nid(), x + 1, y + 1, w - 2, 42, fill='#e9eef3', stroke='#e9eef3', r=6, parent=rid)
    place_rect(d, idx, rid, x, y, w, h, fill='#ffffff', stroke='#8796a5', sw=1.2, r=8, parent=parent, shadow=True)
    return h


# ------------------------------------------------------------------ main layout
def build(model):
    d = D(); M = 30; COLW = model.get('column_width', 946)
    regions = model.get('regions', [])
    rw = [len(r['columns']) * COLW + 20 * (len(r['columns']) - 1) + 40 for r in regions]
    W = max(model.get('min_width', 2400), 2 * M + sum(rw) + 40 * max(0, len(regions) - 1))
    # ---- title
    d.text(M, 22, W - 700, [model['title']], fs=30, bold=True, color=C['ink'])
    if model.get('subtitle'): d.text(M, 64, W - 2 * M, wrap(model['subtitle'], 15, W - 2 * M), fs=15, color=C['sub'])
    if model.get('stamp'): d.text(W - M, 30, 600, [model['stamp']], fs=13, color='#7a8590', anchor='end')

    # ---- row A: external zone
    ext = model.get('external', {}); boxes = {}
    AY = 110; AH = 0
    if ext.get('boxes'):
        zidx, zid = len(d.items), d.nid()
        d.text(M + 16, AY + 10, 1200, [ext.get('title', 'On-premises, partners & internet')], fs=18, bold=True, color=C['ink'], parent=zid)
        by = AY + 44; avail = W - 2 * M - 32 - 20 * (len(ext['boxes']) - 1)
        tot = sum(b.get('weight', 1) for b in ext['boxes']); bx = M + 16; hs = []
        for b in ext['boxes']:
            bw = avail * b.get('weight', 1) / tot
            gidx, gid = len(d.items), d.nid()
            color = col(b.get('color'))
            d.icon(b.get('icon', 'globe'), bx + 10, by + 8, 26, parent=gid)
            d.text(bx + 42, by + 11, bw - 50, [b['title']], fs=14, bold=True, color=color, parent=gid)
            h = 44 + draw_items(d, bx + 10, by + 44, bw - 20, b.get('items', []), gid, b.get('columns', 1)) + 2
            boxes[b['key']] = [bx, by, bw, h, gid, gidx, color]
            hs.append(h); bx += bw + 20
        rowh = max(hs)
        for k, (x, y, w, h, gid, gidx, color) in sorted(boxes.items(), key=lambda kv: -kv[1][5]):
            place_rect(d, gidx, gid, x, y, w, rowh, fill='#fbfcfd', stroke=color, sw=1.6, r=8, parent=zid)
        AH = rowh + 60
        place_rect(d, zidx, zid, M, AY, W - 2 * M, AH, fill='#f4f6f8', stroke='#b9c2cc', sw=1.2, dash='8,5', r=12)
    ybot = AY + AH
    conns = model.get('connections', [])
    BY = ybot + max(110, 40 + 20 * len(conns)) if ext.get('boxes') else 110

    # ---- region x positions
    rx = []; x = M
    for w in rw: rx.append(x); x += w + 40
    rx_by_key = {r['key']: (rx[i], rw[i]) for i, r in enumerate(regions)}

    # ---- row B: hubs
    hubs = model.get('hubs', []); hub_tiles = {}; hub_box = {}; HH = 0
    vw_w = 420 if (model.get('vwan') and len(hubs) >= 2) else 0
    for i, hb in enumerate(hubs):
        rx0, rww = rx_by_key[hb['region']]
        color = col(hb.get('color'), C['r1'] if i == 0 else C['r2'])
        if i == 0 and len(hubs) >= 2:
            hw = min(hb.get('width', rww), rww - vw_w - 80); hx = rx0 + rww - vw_w - 40 - hw
        else:
            hw = min(hb.get('width', rww), rww); hx = rx0
        gidx, gid = len(d.items), d.nid()
        d.icon(hb.get('icon', 'vhub'), hx + 12, BY + 10, 34, parent=gid)
        d.text(hx + 54, BY + 10, hw - 60, [hb['title']], fs=16, bold=True, color=color, parent=gid)
        if hb.get('subtitle'): d.text(hx + 54, BY + 32, hw - 60, [hb['subtitle']], fs=11.5, color=C['sub'], parent=gid)
        tl = hb.get('tiles', []); wts = [t.get('weight', 1.75 if t.get('ips') else 1) for t in tl]
        unit = (hw - 20 - 10 * (len(tl) - 1)) / max(1, sum(wts))
        hmax = 92; tx = hx + 10
        for t, wt in zip(tl, wts):
            hmax = max(hmax, measure(tile, tx, BY + 62, unit * wt, t['icon'], t['title'], t.get('text', ''), col(t.get('color')), None,
                                     ips=t.get('ips'), ip_label=t.get('ip_label')))
            tx += unit * wt + 10
        tx = hx + 10
        for t, wt in zip(tl, wts):
            tile(d, tx, BY + 62, unit * wt, t['icon'], t['title'], t.get('text', ''), col(t.get('color')), gid, h=hmax,
                 ips=t.get('ips'), ip_label=t.get('ip_label'))
            hub_tiles[(hb['key'], t['key'])] = (tx, unit * wt)
            tx += unit * wt + 10
        H = 62 + hmax + 12; HH = max(HH, H)
        place_rect(d, gidx, gid, hx, BY, hw, H, fill='#eef5fc' if i % 2 == 0 else '#f4f0fa', stroke=color, sw=2.2, r=10, shadow=True)
        hub_box[hb['key']] = (hx, hw, H, color)
    if vw_w and model.get('vwan'):
        v = model['vwan']; h0 = hub_box[hubs[0]['key']]; h1 = hub_box[hubs[1]['key']]
        vx = h0[0] + h0[1] + 40; vwid = h1[0] - vx - 40
        vidx, vid = len(d.items), d.nid()
        d.icon('vwan', vx + vwid / 2 - 22, BY + 16, 44, parent=vid)
        d.text(vx + vwid / 2, BY + 66, vwid - 16, [v['title']], fs=13, bold=True, anchor='middle', color=C['ink'], parent=vid)
        if v.get('text'): d.text(vx + vwid / 2, BY + 84, vwid - 16, wrap(v['text'], 11, vwid - 20), fs=11, anchor='middle', color=C['sub'], parent=vid)
        place_rect(d, vidx, vid, vx, BY + 4, vwid, 112, fill='#ffffff', stroke='#5b6b7b', sw=1.4, r=10, shadow=True)
        d.line([(h0[0] + h0[1], BY + 140), (h1[0], BY + 140)], color='#33475b', sw=3, arrow_start=True,
               label=v.get('link_label', 'Hub-to-hub'), lpos=((h0[0] + h0[1] + h1[0]) / 2, BY + 140), lw=200)

    # ---- row C: regions
    CY = BY + (HH + 110 if hubs else 0); RH = 0; reg_draw = []
    for i, r in enumerate(regions):
        x0, w0 = rx[i], rw[i]; color = col(r.get('color'), [C['r1'], C['r2'], C['r3'], C['r4']][i % 4])
        gidx, gid = len(d.items), d.nid()
        d.text(x0 + 20, CY + 14, w0 - 40, [r['title']], fs=20, bold=True, color=color, parent=gid)
        if r.get('subtitle'): d.text(x0 + 20, CY + 42, w0 - 40, [r['subtitle']], fs=12, color=C['sub'], parent=gid)
        ymax = CY + 74
        for j, column in enumerate(r['columns']):
            cy = CY + 74
            for s in column: cy += sub_box(d, x0 + 20 + j * (COLW + 20), cy, COLW, s, gid) + 18
            ymax = max(ymax, cy)
        RH = max(RH, ymax - CY + 4); reg_draw.append((gidx, gid, x0, w0, color, i))
    for gidx, gid, x0, w0, color, i in sorted(reg_draw, key=lambda t: -t[0]):
        place_rect(d, gidx, gid, x0, CY, w0, RH, fill='#f6fafe' if i % 2 == 0 else '#faf8fd', stroke=color, sw=2.4, r=14)

    # ---- edges: external -> hub tiles (auto levels: longest horizontal run highest)
    if conns and hubs:
        LY = BY - 14; plan = []
        slots = {}
        for c in conns:
            bx_, _, bw_, *_ = boxes[c['from']]
            hk, tk = c['to']; tx_, tw2 = hub_tiles[(hk, tk)]
            slots.setdefault(c['from'], []).append(c)
            plan.append((c, bx_, bw_, tx_ + tw2 / 2))
        # spread sources along each box bottom
        src_x = {}
        for k, lst in slots.items():
            bx_, _, bw_, *_ = boxes[k]
            for n, c in enumerate(lst): src_x[id(c)] = bx_ + bw_ * (n + 1) / (len(lst) + 1)
        tgt_count = {}
        order = sorted(plan, key=lambda p: -abs(src_x[id(p[0])] - p[3]))
        for lvl, (c, bx_, bw_, txc) in enumerate(order):
            key = tuple(c['to']); k = tgt_count.get(key, 0); tgt_count[key] = k + 1
            txc += k * 24
            level = ybot + 30 + lvl * ((BY - 34 - ybot - 30) / max(1, len(order) - 1)) if len(order) > 1 else BY - 40
            color, dash = CONN_STYLE.get(c.get('kind', 'other'), CONN_STYLE['other'])
            sx = src_x[id(c)]
            d.line([(sx, ybot), (sx, level), (txc, level), (txc, BY)], color=col(c.get('color'), color), sw=3, dash=c.get('dash', dash),
                   label=c.get('label'), lpos=(txc, LY - (k * 22)), lw=c.get('label_width', 240), lfs=10.5)
    # hub -> region
    for hb in hubs:
        hx, hw, H, color = hub_box[hb['key']]
        if hb.get('region_label') is not None:
            d.line([(hx + 200, BY + H), (hx + 200, CY)], color=color, sw=5,
                   label=hb.get('region_label') or None, lpos=(hx + 200, BY + H + 55), lw=420)

    # ---- row D: global services, legend, notes
    DY = CY + RH + 40
    LW = 600; NW = 700 if model.get('notes') else 0
    GW = W - 2 * M - LW - (NW + 20 if NW else 0) - 20
    glob = model.get('global', {})
    gidx, gid = len(d.items), d.nid()
    d.text(M + 16, DY + 12, GW, [glob.get('title', 'Tenant-wide, identity, security & operations services')], fs=18, bold=True, color=C['ink'], parent=gid)
    gh = 48 + draw_items(d, M + 20, DY + 48, GW - 40, glob.get('tiles', []), gid, glob.get('columns', 3)) + 10
    LX = M + GW + 20
    lidx, lid = len(d.items), d.nid()
    d.text(LX + 16, DY + 12, LW, ['Legend'], fs=18, bold=True, color=C['ink'], parent=lid)
    ly = DY + 50
    used = {c.get('kind', 'other') for c in conns}
    leg = [(k, lab) for k, lab in [('er', 'ExpressRoute'), ('s2s', 'Site-to-site IPsec VPN'), ('p2s', 'Point-to-site VPN'),
                                     ('inet', 'Inbound internet via firewall'), ('other', 'Other connectivity')] if k in used]
    for k, lab in leg:
        c_, dsh = CONN_STYLE[k]
        d.line([(LX + 20, ly + 8), (LX + 90, ly + 8)], color=c_, sw=3, dash=dsh); d.text(LX + 104, ly, LW - 120, [lab], fs=12, parent=lid); ly += 26
    if len(hubs) >= 2:
        d.line([(LX + 20, ly + 8), (LX + 90, ly + 8)], color='#33475b', sw=3); d.text(LX + 104, ly, LW - 120, ['Hub-to-hub'], fs=12, parent=lid); ly += 26
    ly += 6
    for stt, lab in [(HUB, 'VNet connected to the regional hub'), (PEER, 'VNet reached by direct peering only'), (NONE, 'VNet not connected to the hub')]:
        st = VSTYLE[stt]
        d.rect(LX + 20, ly, 70, 22, fill=st['fill'], stroke=st['stroke'], dash=st['dash'], sw=1.4, r=4, parent=lid)
        d.text(LX + 104, ly + 3, LW - 120, [lab], fs=12, parent=lid); ly += 30
    for k, lab in [('reg', 'Peering scope: regional'), ('xr', 'Peering scope: cross-region'), ('ext', 'Peering to a subscription outside the estate')]:
        f_, s_ = SCOPE_COL[k]
        d.rect(LX + 20, ly + 1, 70, 18, fill=f_, stroke=s_, sw=1, r=9, parent=lid); d.text(LX + 104, ly + 2, LW - 120, [lab], fs=12, parent=lid); ly += 26
    d.icon('sub', LX + 20, ly, 22, parent=lid); d.text(LX + 52, ly + 3, LW - 70, ['Azure subscription'], fs=12, parent=lid); ly += 30
    ly += d.text(LX + 20, ly, LW - 40, 'Icons: Microsoft Azure architecture icons.', fs=11, color=C['sub'], parent=lid) + 10
    HD = max(gh, ly - DY)
    if NW:
        NX = LX + LW + 20; nidx, nid = len(d.items), d.nid()
        d.text(NX + 16, DY + 12, NW, ['Design notes'], fs=18, bold=True, color=C['ink'], parent=nid)
        ny = DY + 50
        for n in model['notes']:
            d.text(NX + 20, ny, 14, ['•'], fs=13, bold=True, parent=nid)
            ny += d.text(NX + 34, ny, NW - 54, n, fs=12, color=C['ink'], parent=nid) + 10
        HD = max(HD, ny - DY)
        place_rect(d, nidx, nid, NX, DY, NW, HD, fill='#fffdf5', stroke='#d6c58a', sw=1.2, r=12)
    place_rect(d, lidx, lid, LX, DY, LW, HD, fill='#ffffff', stroke='#b9c2cc', sw=1.2, r=12)
    place_rect(d, gidx, gid, M, DY, GW, HD, fill='#f4f6f8', stroke='#b9c2cc', sw=1.2, r=12)
    return d, W, int(DY + HD + 40)


# ------------------------------------------------------------------ HTML page
def html_page(model, svg):
    tabs = model.get('html', {})
    def table(rows, cols):
        h = '<table><thead><tr>' + ''.join(f'<th>{html.escape(c)}</th>' for c in cols) + '</tr></thead><tbody>'
        for r in rows:
            h += '<tr>' + ''.join(f'<td>{html.escape(str(r.get(c, "")))}</td>' for c in cols) + '</tr>'
        return h + '</tbody></table>'
    views = [('diagram', 'Architecture diagram', None)]
    if tabs.get('ip_plan'): views.append(('ip-plan', 'IP address plan', table(tabs['ip_plan'], list(tabs['ip_plan'][0].keys()))))
    if tabs.get('peerings'): views.append(('peerings', 'VNet connections & peerings', table(tabs['peerings'], list(tabs['peerings'][0].keys()))))
    if tabs.get('observations'):
        views.append(('observations', 'Observations', '<div class="obsgrid">' + ''.join(
            f'<div class="obs"><h4>{html.escape(o[0])}</h4><p>{html.escape(o[1])}</p></div>' for o in tabs['observations']) + '</div>'))
    nav = ''.join(f'<a href="#{k}" data-v="{k}">{html.escape(t)}</a>' for k, t, _ in views)
    secs = ''.join(f'<section class="view" id="v-{k}"><div class="wrap"><h2>{html.escape(t)}</h2>'
                   + (f'<input class="filter" placeholder="Filter…">' if k != 'observations' else '') + f'{body}</div></section>'
                   for k, t, body in views[1:])
    title = html.escape(model['title'])
    return f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>*{{box-sizing:border-box}}body{{margin:0;font-family:"Segoe UI",Helvetica,Arial,sans-serif;color:#1b2733;background:#f5f7f9}}
header{{display:flex;align-items:center;gap:24px;padding:12px 20px;background:#fff;border-bottom:1px solid #d9e0e7;position:sticky;top:0;z-index:5;flex-wrap:wrap}}
header h1{{font-size:17px;margin:0;font-weight:600}}nav{{display:flex;gap:4px;flex-wrap:wrap}}nav a{{padding:7px 14px;border-radius:6px;color:#5b6670;text-decoration:none;font-size:14px}}nav a.on{{background:#e8f1fb;color:#0f6cbd;font-weight:600}}
.view{{display:none}}.view.on{{display:block}}#stage{{position:relative;height:calc(100vh - 58px);overflow:hidden;background:#fff;cursor:grab}}#canvas{{transform-origin:0 0;position:absolute}}
.zoom{{position:absolute;right:16px;bottom:16px;display:flex;gap:6px}}.zoom button{{border:1px solid #d9e0e7;background:#fff;border-radius:6px;padding:6px 11px;cursor:pointer}}
.wrap{{padding:20px;max-width:1700px;margin:0 auto}}.filter{{margin:0 0 12px;padding:8px 10px;border:1px solid #d9e0e7;border-radius:6px;width:340px}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:12.5px;border:1px solid #d9e0e7}}th{{position:sticky;top:58px;background:#eef2f6;text-align:left;padding:7px 8px}}td{{padding:6px 8px;border-bottom:1px solid #edf1f4;vertical-align:top}}
.obsgrid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:12px}}.obs{{background:#fff;border:1px solid #d9e0e7;border-left:4px solid #d6a400;border-radius:8px;padding:12px 14px}}.obs h4{{margin:0 0 6px}}.obs p{{margin:0;font-size:13px;line-height:1.45}}
</style></head><body><header><h1>{title}</h1><nav>{nav}</nav></header>
<section class="view" id="v-diagram"><div id="stage"><div id="canvas">{svg}</div><div class="zoom"><button id="zo">−</button><button id="zf">Fit</button><button id="zi">+</button></div></div></section>{secs}
<script>
document.querySelectorAll('.filter').forEach(i=>i.addEventListener('input',()=>{{const q=i.value.toLowerCase();i.parentElement.querySelectorAll('tbody tr').forEach(r=>r.style.display=r.textContent.toLowerCase().includes(q)?'':'none')}}));
const views={json.dumps([k for k, _, _ in views])};
const st=document.getElementById('stage'),cv=document.getElementById('canvas'),sv=cv.querySelector('svg');const W=+sv.getAttribute('width'),H=+sv.getAttribute('height');let s=1,tx=0,ty=0,fitted=false;
function ap(){{cv.style.transform=`translate(${{tx}}px,${{ty}}px) scale(${{s}})`}}
function fit(){{const r=st.getBoundingClientRect();if(!r.width)return;s=Math.min(r.width/W,r.height/H)*0.98;tx=(r.width-W*s)/2;ty=(r.height-H*s)/2;ap();fitted=true}}
function zoomAt(f,cx,cy){{const ns=Math.max(0.1,Math.min(4,s*f));tx=cx-(cx-tx)*ns/s;ty=cy-(cy-ty)*ns/s;s=ns;ap()}}
function show(){{let v=location.hash.slice(1);if(!views.includes(v))v='diagram';views.forEach(x=>document.getElementById('v-'+x).classList.toggle('on',x===v));document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('on',a.dataset.v===v));if(v==='diagram'&&!fitted)fit()}}
st.addEventListener('wheel',e=>{{e.preventDefault();const r=st.getBoundingClientRect();zoomAt(e.deltaY<0?1.15:1/1.15,e.clientX-r.left,e.clientY-r.top)}},{{passive:false}});
let dr=null;st.addEventListener('pointerdown',e=>{{if(e.target.closest('button'))return;dr=[e.clientX-tx,e.clientY-ty];st.setPointerCapture(e.pointerId)}});
st.addEventListener('pointermove',e=>{{if(dr){{tx=e.clientX-dr[0];ty=e.clientY-dr[1];ap()}}}});st.addEventListener('pointerup',()=>dr=null);
const c=()=>{{const r=st.getBoundingClientRect();return[r.width/2,r.height/2]}};zi.onclick=()=>zoomAt(1.3,...c());zo.onclick=()=>zoomAt(1/1.3,...c());zf.onclick=fit;
window.addEventListener('hashchange',show);window.addEventListener('resize',()=>{{fitted=false;show()}});show();
</script></body></html>'''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('model'); ap.add_argument('--out', default='out'); ap.add_argument('--name', default=None)
    a = ap.parse_args()
    model = json.load(open(a.model, encoding='utf-8'))
    os.makedirs(a.out, exist_ok=True)
    name = a.name or model.get('file_name', 'Azure_Infrastructure')
    d, W, H = build(model)
    svg = d.to_svg(W, H)
    open(os.path.join(a.out, 'diagram.svg'), 'w', encoding='utf-8').write(svg)
    mx = d.to_drawio(W, H)
    f = f'<mxfile host="app.diagrams.net" type="device"><diagram id="azure-infra" name="Azure infrastructure">{mx}</diagram></mxfile>'
    xml.dom.minidom.parseString(f)  # validate
    open(os.path.join(a.out, name + '.drawio'), 'w', encoding='utf-8').write(f)
    open(os.path.join(a.out, name + '.html'), 'w', encoding='utf-8').write(html_page(model, svg))
    print(f'Built {W}x{H}px · {len(d.items)} shapes → {a.out}/diagram.svg, {name}.drawio, {name}.html')


if __name__ == '__main__':
    main()
