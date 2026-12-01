"""Diagram engine: drawing primitives rendered to both SVG and draw.io XML from one model.
Icons are loaded from ../assets/icons/<key>.svg."""
import base64, html, re, os, itertools

ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'icons')

def available_icons():
    return sorted(f[:-4] for f in os.listdir(ICON_DIR) if f.endswith('.svg'))

_icon_cache = {}
def icon_svg(name):
    if name in _icon_cache: return _icon_cache[name]
    path = os.path.join(ICON_DIR, name + '.svg')
    if not os.path.exists(path):
        raise KeyError(f'Unknown icon "{name}". Available: {", ".join(available_icons())}')
    s = open(path, encoding='utf-8').read()
    s = re.sub(r'<\?xml[^>]*\?>', '', s).strip()
    _icon_cache[name] = s
    return s

def icon_symbol(name):
    s = icon_svg(name)
    m = re.search(r'<svg([^>]*)>(.*)</svg>', s, re.S)
    attrs, body = m.group(1), m.group(2)
    vb = re.search(r'viewBox="([^"]+)"', attrs)
    if vb: vb = vb.group(1)
    else:
        w = re.search(r'width="([\d.]+)', attrs).group(1); h = re.search(r'height="([\d.]+)', attrs).group(1)
        vb = f'0 0 {w} {h}'
    pre = f'i_{name}_'
    ids = set(re.findall(r'id="([^"]+)"', body))
    for i in sorted(ids, key=len, reverse=True):
        body = body.replace(f'id="{i}"', f'id="{pre}{i}"').replace(f'url(#{i})', f'url(#{pre}{i})') \
                   .replace(f'href="#{i}"', f'href="#{pre}{i}"')
    # class-based styles inside icons: scope them
    body = re.sub(r'\.(cls-\d+)', lambda m_: f'.{pre}{m_.group(1)}', body)
    body = re.sub(r'class="([^"]+)"', lambda m_: 'class="' + ' '.join(pre + c for c in m_.group(1).split()) + '"', body)
    return f'<symbol id="sym_{name}" viewBox="{vb}">{body}</symbol>'

def icon_datauri(name):
    return 'data:image/svg+xml,' + base64.b64encode(icon_svg(name).encode()).decode()

# ---------------------------------------------------------------- text metrics
def tw(text, fs, bold=False):
    w = 0.0
    for ch in text:
        if ch in 'il.,:;|!\'` ': w += 0.28
        elif ch in 'fjrt()[]/-': w += 0.36
        elif ch in 'mwMW': w += 0.86
        elif ch.isupper() or ch in '0123456789': w += 0.62
        else: w += 0.53
    return w * fs * (1.10 if bold else 1.04)

def wrap(text, fs, width, bold=False):
    out = []
    for para in str(text).split('\n'):
        words = para.split(' ')
        line = ''
        for wd in words:
            t = (line + ' ' + wd).strip()
            if tw(t, fs, bold) <= width or not line:
                line = t
            else:
                out.append(line); line = wd
        out.append(line)
    return out

# ---------------------------------------------------------------- model
class D:
    def __init__(self):
        self.items = []      # dicts in z-order
        self._ids = itertools.count(2)
    def nid(self): return f'c{next(self._ids)}'
    def rect(self, x, y, w, h, fill='#fff', stroke='#999', sw=1, dash=None, r=6, parent=None,
             title=None, tfs=14, tcolor='#222', tbold=True, opacity=1, shadow=False):
        it = dict(t='rect', id=self.nid(), x=x, y=y, w=w, h=h, fill=fill, stroke=stroke, sw=sw,
                  dash=dash, r=r, parent=parent, opacity=opacity, shadow=shadow)
        self.items.append(it)
        return it['id']
    def text(self, x, y, w, lines, fs=12, color='#333', bold=False, italic=False, anchor='start',
             parent=None, lh=None, family=None):
        if isinstance(lines, str): lines = wrap(lines, fs, w, bold)
        lh = lh or fs * 1.3
        it = dict(t='text', id=self.nid(), x=x, y=y, w=w, lines=lines, fs=fs, color=color, bold=bold,
                  italic=italic, anchor=anchor, parent=parent, lh=lh, family=family)
        self.items.append(it)
        return len(lines) * lh
    def icon(self, name, x, y, s=24, parent=None):
        self.items.append(dict(t='icon', id=self.nid(), name=name, x=x, y=y, s=s, parent=parent))
    def line(self, pts, color='#555', sw=2, dash=None, arrow_end=True, arrow_start=False,
             label=None, lpos=None, lfs=11, lcolor=None, lw=260):
        self.items.append(dict(t='line', id=self.nid(), pts=pts, color=color, sw=sw, dash=dash,
                               ae=arrow_end, as_=arrow_start, label=label, lpos=lpos, lfs=lfs,
                               lcolor=lcolor or color, lw=lw))
    def badge(self, x, y, text, fill, color='#fff', fs=10.5, parent=None, stroke=None):
        w = tw(text, fs, True) + 14
        self.rect(x, y, w, fs + 8, fill=fill, stroke=stroke or fill, r=(fs + 8) / 2, parent=parent)
        self.text(x + w / 2, y + 3.2, w, [text], fs=fs, color=color, bold=True, anchor='middle', parent=parent)
        return w

    # ------------------------------------------------------------ SVG
    def to_svg(self, W, H, bg='#ffffff'):
        used = sorted({i['name'] for i in self.items if i['t'] == 'icon'})
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
               f'viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Segoe UI, Helvetica, Arial, sans-serif">']
        out.append('<defs>')
        out += [icon_symbol(n) for n in used]
        colors = sorted({i['color'] for i in self.items if i['t'] == 'line'})
        for c in colors:
            cid = c.strip('#')
            out.append(f'<marker id="ah_{cid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>')
        out.append('<filter id="sh" x="-5%" y="-5%" width="110%" height="115%"><feDropShadow dx="0" dy="1.5" stdDeviation="2" flood-color="#000" flood-opacity=".12"/></filter>')
        out.append('</defs>')
        out.append(f'<rect width="{W}" height="{H}" fill="{bg}"/>')
        labels = []
        for it in self.items:
            t = it['t']
            if t == 'rect':
                d = f' stroke-dasharray="{it["dash"]}"' if it['dash'] else ''
                f = ' filter="url(#sh)"' if it['shadow'] else ''
                op = f' opacity="{it["opacity"]}"' if it['opacity'] != 1 else ''
                out.append(f'<rect x="{it["x"]:.1f}" y="{it["y"]:.1f}" width="{it["w"]:.1f}" height="{it["h"]:.1f}" rx="{it["r"]}" fill="{it["fill"]}" stroke="{it["stroke"]}" stroke-width="{it["sw"]}"{d}{f}{op}/>')
            elif t == 'text':
                anc = it['anchor']
                fw_ = ' font-weight="600"' if it['bold'] else ''
                fi = ' font-style="italic"' if it['italic'] else ''
                ff = f' font-family="{it["family"]}"' if it['family'] else ''
                for k, ln in enumerate(it['lines']):
                    yy = it['y'] + it['fs'] + k * it['lh'] - it['fs'] * 0.2
                    out.append(f'<text x="{it["x"]:.1f}" y="{yy:.1f}" font-size="{it["fs"]}" fill="{it["color"]}" text-anchor="{anc}"{fw_}{fi}{ff}>{html.escape(ln)}</text>')
            elif t == 'icon':
                out.append(f'<use href="#sym_{it["name"]}" x="{it["x"]:.1f}" y="{it["y"]:.1f}" width="{it["s"]}" height="{it["s"]}"/>')
            elif t == 'line':
                pts = ' '.join(f'{x:.1f},{y:.1f}' for x, y in it['pts'])
                cid = it['color'].strip('#')
                d = f' stroke-dasharray="{it["dash"]}"' if it['dash'] else ''
                me = f' marker-end="url(#ah_{cid})"' if it['ae'] else ''
                ms = f' marker-start="url(#ah_{cid})"' if it['as_'] else ''
                out.append(f'<polyline points="{pts}" fill="none" stroke="{it["color"]}" stroke-width="{it["sw"]}" stroke-linejoin="round"{d}{me}{ms}/>')
                if it['label']: labels.append(it)
        for it in labels:  # labels on top
            lx, ly = it['lpos']
            lines = wrap(it['label'], it['lfs'], it['lw'])
            lh = it['lfs'] * 1.3
            wmax = max(tw(l, it['lfs']) for l in lines) + 12
            hh = len(lines) * lh + 6
            out.append(f'<rect x="{lx - wmax/2:.1f}" y="{ly - hh/2:.1f}" width="{wmax:.1f}" height="{hh:.1f}" rx="4" fill="#ffffff" stroke="{it["color"]}" stroke-width="1" opacity="0.96"/>')
            for k, ln in enumerate(lines):
                yy = ly - hh / 2 + 3 + it['lfs'] + k * lh - it['lfs'] * 0.2
                out.append(f'<text x="{lx:.1f}" y="{yy:.1f}" font-size="{it["lfs"]}" fill="{it["lcolor"]}" text-anchor="middle" font-weight="600">{html.escape(ln)}</text>')
        out.append('</svg>')
        return '\n'.join(out)

    # ------------------------------------------------------------ draw.io
    def to_drawio(self, W, H, name='Diagram'):
        q = html.escape
        cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
        pos = {it['id']: it for it in self.items if it['t'] == 'rect'}
        def rel(it, x, y):
            p = it.get('parent')
            if p and p in pos: return p, x - pos[p]['x'], y - pos[p]['y']
            return '1', x, y
        for it in self.items:
            t = it['t']
            if t == 'rect':
                par, x, y = rel(it, it['x'], it['y'])
                st = (f'rounded=1;arcSize={max(1,min(50,int(it["r"]*100/max(1,min(it["w"],it["h"])))))};absoluteArcSize=0;whiteSpace=wrap;html=1;'
                      f'fillColor={it["fill"]};strokeColor={it["stroke"]};strokeWidth={it["sw"]};')
                if it['dash']: st += 'dashed=1;dashPattern=' + it['dash'].replace(',', ' ') + ';'
                if it['shadow']: st += 'shadow=1;'
                if it['opacity'] != 1: st += f'opacity={int(it["opacity"]*100)};'
                st += 'container=1;collapsible=0;recursiveResize=0;'
                cells.append(f'<mxCell id="{it["id"]}" value="" style="{q(st)}" vertex="1" parent="{par}">'
                             f'<mxGeometry x="{x:.1f}" y="{y:.1f}" width="{it["w"]:.1f}" height="{it["h"]:.1f}" as="geometry"/></mxCell>')
            elif t == 'text':
                n = len(it['lines'])
                h = n * it['lh'] + 4
                if it['anchor'] == 'middle': x0, al = it['x'] - it['w'] / 2, 'center'
                elif it['anchor'] == 'end': x0, al = it['x'] - it['w'], 'right'
                else: x0, al = it['x'], 'left'
                par, x, y = rel(it, x0, it['y'] - 1)
                val = '<br>'.join(q(l) for l in it['lines'])
                st = (f'text;html=1;whiteSpace=nowrap;align={al};verticalAlign=top;spacing=0;spacingTop=0;'
                      f'fontSize={it["fs"]};fontColor={it["color"]};fontFamily=Segoe UI;'
                      f'fontStyle={(1 if it["bold"] else 0) + (2 if it["italic"] else 0)};')
                cells.append(f'<mxCell id="{it["id"]}" value="{q(val)}" style="{q(st)}" vertex="1" parent="{par}">'
                             f'<mxGeometry x="{x:.1f}" y="{y:.1f}" width="{it["w"]:.1f}" height="{h:.1f}" as="geometry"/></mxCell>')
            elif t == 'icon':
                par, x, y = rel(it, it['x'], it['y'])
                st = f'shape=image;verticalLabelPosition=bottom;aspect=fixed;imageAspect=0;image={icon_datauri(it["name"])};'
                cells.append(f'<mxCell id="{it["id"]}" value="" style="{q(st)}" vertex="1" parent="{par}">'
                             f'<mxGeometry x="{x:.1f}" y="{y:.1f}" width="{it["s"]}" height="{it["s"]}" as="geometry"/></mxCell>')
            elif t == 'line':
                p = it['pts']
                st = (f'edgeStyle=none;html=1;rounded=1;strokeColor={it["color"]};strokeWidth={it["sw"]};'
                      f'endArrow={"block" if it["ae"] else "none"};startArrow={"block" if it["as_"] else "none"};'
                      f'endFill=1;startFill=1;fontSize={it["lfs"]};fontColor={it["lcolor"]};fontStyle=1;'
                      f'labelBackgroundColor=#ffffff;labelBorderColor={it["color"]};whiteSpace=wrap;')
                if it['dash']: st += 'dashed=1;dashPattern=' + it['dash'].replace(',', ' ') + ';'
                mid = ''.join(f'<mxPoint x="{x:.1f}" y="{y:.1f}"/>' for x, y in p[1:-1])
                cells.append(f'<mxCell id="{it["id"]}" value="" style="{q(st)}" edge="1" parent="1">'
                             f'<mxGeometry relative="1" as="geometry"><mxPoint x="{p[0][0]:.1f}" y="{p[0][1]:.1f}" as="sourcePoint"/>'
                             f'<mxPoint x="{p[-1][0]:.1f}" y="{p[-1][1]:.1f}" as="targetPoint"/>'
                             + (f'<Array as="points">{mid}</Array>' if mid else '') + '</mxGeometry></mxCell>')
                if it['label']:
                    lx, ly = it['lpos']
                    lines = wrap(it['label'], it['lfs'], it['lw'])
                    wmax = max(tw(l, it['lfs']) for l in lines) + 14
                    hh = len(lines) * it['lfs'] * 1.3 + 8
                    st2 = (f'text;html=1;whiteSpace=wrap;align=center;verticalAlign=middle;fontSize={it["lfs"]};'
                           f'fontStyle=1;fontColor={it["lcolor"]};fillColor=#ffffff;strokeColor={it["color"]};rounded=1;fontFamily=Segoe UI;')
                    cells.append(f'<mxCell id="{it["id"]}l" value="{q("<br>".join(q(l) for l in lines))}" style="{q(st2)}" vertex="1" parent="1">'
                                 f'<mxGeometry x="{lx - wmax/2:.1f}" y="{ly - hh/2:.1f}" width="{wmax:.1f}" height="{hh:.1f}" as="geometry"/></mxCell>')
        model = (f'<mxGraphModel dx="{W}" dy="{H}" grid="0" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" '
                 f'fold="1" page="1" pageScale="1" pageWidth="{W}" pageHeight="{H}" math="0" shadow="0" background="#ffffff">'
                 f'<root>{"".join(cells)}</root></mxGraphModel>')
        return model
