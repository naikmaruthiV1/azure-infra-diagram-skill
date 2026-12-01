#!/usr/bin/env python3
"""Summarise Azure inventory exports and generate the network skeleton of the diagram model.

Usage:
    python summarise_inventory.py --subnets subnets.csv --peerings peerings.csv \
        [--resources resources.csv] [--hub-vnets name1,name2] --out work/

Outputs (in --out):
    inventory_summary.md   resources per subscription & type (noise types collapsed) – read it fully
    network_skeleton.json  regions -> subscriptions -> VNets (CIDRs, subnets, NSG/RT/NAT, DNS,
                           hub-connection state, direct peerings with scope) to paste into model.json
    html_tables.json       ip_plan + peerings rows for the HTML tabs
    findings.md            automatic checks: overlapping ranges, VNets without hub connection,
                           VNets without subnets, peerings to unknown subscriptions

Optional: --nics nics.csv and --pips pips.csv (queries in references/inventory-queries.md) put every VM,
its private IP and its public IP address into the right subnet automatically.

Expected columns (Azure Resource Graph exports – see references/inventory-queries.md):
  subnets : subscriptionName, subscriptionId, resourceGroup, location, vnetName, vnetAddressSpaces,
            dnsServers, subnetName, subnetAddressPrefix, subnetAddressPrefixes, networkSecurityGroupId,
            routeTableId, natGatewayId
  peerings: subscriptionName, subscriptionId, resourceGroup, location, sourceVNet, peeringName,
            peeringState, remoteVNetId, allowVirtualNetworkAccess, allowForwardedTraffic,
            allowGatewayTransit, useRemoteGateways
  resources: subscriptionName, subscriptionId, resourceGroup, resourceName, resourceType, location,
            skuName, tags
"""
import argparse, ipaddress, json, os
from collections import defaultdict
import pandas as pd

NOISE = {'microsoft.compute/virtualmachines/extensions', 'microsoft.compute/disks', 'microsoft.network/networkinterfaces',
         'microsoft.network/privatednszones/virtualnetworklinks', 'microsoft.eventgrid/systemtopics',
         'microsoft.alertsmanagement/smartdetectoralertrules', 'microsoft.compute/restorepointcollections',
         'microsoft.devtestlab/schedules', 'microsoft.insights/actiongroups', 'microsoft.automation/automationaccounts/runbooks',
         'microsoft.insights/activitylogalerts', 'microsoft.insights/metricalerts', 'microsoft.insights/workbooks',
         'microsoft.portal/dashboards', 'microsoft.compute/sshpublickeys', 'microsoft.operationsmanagement/solutions',
         'microsoft.compute/snapshots', 'microsoft.insights/scheduledqueryrules', 'microsoft.network/networkwatchers'}
REG = {'uksouth': 'UK South', 'ukwest': 'UK West', 'westeurope': 'West Europe', 'northeurope': 'North Europe',
       'eastus': 'East US', 'eastus2': 'East US 2', 'westus2': 'West US 2', 'centralus': 'Central US'}


def s(v):
    return v if isinstance(v, str) and v.strip() else ''


def clean_sub(n):
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--subnets', required=True); ap.add_argument('--peerings', required=True)
    ap.add_argument('--resources')
    ap.add_argument('--nics', help='optional NIC export (vm, subnetId, privateIp, publicIpId) – places VMs in subnets')
    ap.add_argument('--pips', help='optional public IP export (name, ipAddress[, attachedTo]) – adds addresses')
    ap.add_argument('--hub-vnets', default='', help='comma-separated hub VNet names (classic hub-spoke)')
    ap.add_argument('--strip-prefix', default='', help='text to strip from subscription names, e.g. "Contoso - "')
    ap.add_argument('--out', default='work')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    strip = lambda n: n.replace(a.strip_prefix, '') if a.strip_prefix else n
    sn = pd.read_csv(a.subnets); pe = pd.read_csv(a.peerings)
    hub_names = {h.strip() for h in a.hub_vnets.split(',') if h.strip()}

    subname = {r.subscriptionId: strip(r.subscriptionName) for r in pd.concat([sn[['subscriptionId', 'subscriptionName']], pe[['subscriptionId', 'subscriptionName']]]).itertuples()}
    vloc = {r.vnetName: r.location for r in sn.itertuples()}
    vloc.update({r.sourceVNet: r.location for r in pe.itertuples()})

    def truthy(v):
        return str(v).strip().lower() in ('1', 'true', 'yes')

    # ---- optional VM placement from NIC export
    pipaddr = {}
    if a.pips:
        pp = pd.read_csv(a.pips)
        pipaddr = {str(r.name).lower(): s(r.ipAddress) for r in pp.itertuples()}
    vms_in = defaultdict(list)
    if a.nics:
        nn = pd.read_csv(a.nics)
        for r in nn.itertuples():
            sid = s(r.subnetId)
            if not sid or not s(getattr(r, 'vm', '')): continue
            p = sid.split('/'); key = (p[-3].lower(), p[-1].lower())   # (vnet, subnet)
            label = f'{r.vm} ({s(r.privateIp)})' if s(getattr(r, 'privateIp', '')) else r.vm
            pid = s(getattr(r, 'publicIpId', ''))
            if pid:
                pn = pid.split('/')[-1]; addr = pipaddr.get(pn.lower(), '')
                label += f' → public IP {addr + " (" + pn + ")" if addr else pn}'
            vms_in[key].append(label)

    # ---- hub connections & direct peerings
    hubconn, peers = {}, defaultdict(list)
    for r in pe.itertuples():
        rid = r.remoteVNetId; parts = rid.split('/'); rsub, rrg, rvn = parts[2], parts[4], parts[-1]
        is_hub = r.peeringName.startswith('RemoteVnetToHub') or rvn.startswith('HV_') or rvn in hub_names
        if is_hub:
            hubconn[r.sourceVNet] = rvn; continue
        rl = vloc.get(rvn)
        if rsub not in subname: scope, lab = 'ext', 'External subscription'
        elif rl == r.location: scope, lab = 'reg', 'Regional · ' + REG.get(r.location, r.location)
        else: scope, lab = 'xr', f'Cross-region · {REG.get(r.location, r.location)} → {REG.get(rl, rl or "?")}'
        peers[r.sourceVNet].append(dict(name=r.peeringName, remote=rvn,
                                        remote_subscription=subname.get(rsub, f'subscription {rsub[:8]}… (outside estate)'),
                                        remote_rg=rrg, scope=scope, scope_label=lab, state=r.peeringState,
                                        forwarded=truthy(r.allowForwardedTraffic)))

    # ---- skeleton
    regions = defaultdict(lambda: defaultdict(dict))
    ip_rows = []
    for r in sn.itertuples():
        pfx = s(r.subnetAddressPrefix) or s(getattr(r, 'subnetAddressPrefixes', ''))
        v = regions[r.location][r.subscriptionId].setdefault(r.vnetName, dict(
            name=r.vnetName, cidr=s(r.vnetAddressSpaces).replace(';', ' · '), role='',
            dns=('DNS: ' + s(r.dnsServers).replace(';', ', ')) if s(r.dnsServers) else 'Azure-provided DNS',
            state='hub' if r.vnetName in hubconn else ('peer' if r.vnetName in peers else 'none'),
            subnets=[], peerings=peers.get(r.vnetName, []), _rg=r.resourceGroup))
        extras = [x for x, f in [('NSG', s(r.networkSecurityGroupId)), ('route table', s(r.routeTableId)), ('NAT gateway', s(r.natGatewayId))] if f]
        vms = vms_in.get((r.vnetName.lower(), r.subnetName.lower()), [])
        txt = ' · '.join(vms + extras)
        v['subnets'].append([r.subnetName, pfx, txt, 'vm' if vms else 'subnet'])
        ip_rows.append({'Subscription': strip(r.subscriptionName), 'Region': REG.get(r.location, r.location), 'VNet': r.vnetName,
                        'Address space': s(r.vnetAddressSpaces).replace(';', ', '), 'Subnet': r.subnetName, 'Prefix': pfx,
                        'NSG': 'Yes' if s(r.networkSecurityGroupId) else '—', 'Route table': 'Yes' if s(r.routeTableId) else '—',
                        'NAT GW': 'Yes' if s(r.natGatewayId) else '—', 'DNS servers': s(r.dnsServers).replace(';', ', ') or 'Azure-provided',
                        'Connectivity': 'Hub' if r.vnetName in hubconn else ('Direct peering' if r.vnetName in peers else 'Not connected')})
    # VNets known only from peerings (no subnets)
    for r in pe.itertuples():
        found = any(r.sourceVNet in subs.get(r.subscriptionId, {}) for subs in regions.values())
        if not found:
            regions[r.location][r.subscriptionId].setdefault(r.sourceVNet, dict(
                name=r.sourceVNet, cidr='No subnets defined', role='', state='hub' if r.sourceVNet in hubconn else 'peer',
                subnets=[], peerings=peers.get(r.sourceVNet, [])))
    skel = []
    for loc, subs in regions.items():
        reg = dict(key=loc, title=REG.get(loc, loc), subtitle='', columns=[[]])
        for sid, vnets in subs.items():
            for v in vnets.values(): v.pop('_rg', None)
            reg['columns'][0].append(dict(name=subname.get(sid, sid), id=sid, vnets=list(vnets.values()), services=[]))
        skel.append(reg)
    json.dump(dict(regions=skel), open(os.path.join(a.out, 'network_skeleton.json'), 'w'), indent=1)

    peer_rows = []
    for r in pe.itertuples():
        rvn = r.remoteVNetId.split('/')[-1]
        peer_rows.append({'Subscription': strip(r.subscriptionName), 'Local VNet': r.sourceVNet, 'Peering / connection': r.peeringName,
                          'Remote': ('Hub ' + rvn) if r.sourceVNet in hubconn and hubconn[r.sourceVNet] == rvn else rvn,
                          'State': r.peeringState, 'Forwarded traffic': 'Yes' if truthy(r.allowForwardedTraffic) else 'No',
                          'Gateway transit': 'Yes' if truthy(r.allowGatewayTransit) else 'No', 'Use remote GW': 'Yes' if truthy(r.useRemoteGateways) else 'No'})
    json.dump(dict(ip_plan=ip_rows, peerings=peer_rows), open(os.path.join(a.out, 'html_tables.json'), 'w'), indent=1)

    # ---- findings
    f = ['# Automatic findings\n']
    spaces = []
    for r in sn.drop_duplicates('vnetName').itertuples():
        for c in s(r.vnetAddressSpaces).split(';'):
            if c: spaces.append((r.vnetName, ipaddress.ip_network(c, strict=False)))
    ov = [(a1, b1, n1, n2) for i, (a1, n1) in enumerate(spaces) for (b1, n2) in spaces[i + 1:] if a1 != b1 and n1.overlaps(n2)]
    f.append('## Overlapping VNet address spaces\n' + ('\n'.join(f'- {x} ({n1}) overlaps {y} ({n2})' for x, y, n1, n2 in ov) or '- none') + '\n')
    allv = {r.vnetName for r in sn.itertuples()} | set(pe.sourceVNet)
    f.append('## VNets not connected to a hub\n' + ('\n'.join(f'- {v}' + (' (direct peerings only)' if v in peers else '') for v in sorted(allv - set(hubconn))) or '- none') + '\n')
    f.append('## VNets with no subnets\n' + ('\n'.join(f'- {v}' for v in sorted(allv - set(sn.vnetName))) or '- none') + '\n')
    ext = sorted({p['remote'] + ' — ' + p['remote_subscription'] for l in peers.values() for p in l if p['scope'] == 'ext'})
    f.append('## Peerings to subscriptions outside the export\n' + ('\n'.join('- ' + e for e in ext) or '- none') + '\n')
    f.append(f'## Counts\n- VNets: {len(allv)}\n- Hub-connected: {len(hubconn)}\n- Direct peerings: {sum(len(l) for l in peers.values())}\n')

    # ---- resources summary
    if a.resources:
        df = pd.read_csv(a.resources)
        out = ['# Resource inventory summary\n', f'{len(df)} resources in {df.subscriptionName.nunique()} subscriptions.\n',
               '## Resource type counts\n', df.resourceType.value_counts().to_string(), '\n']
        dd = df[~df.resourceType.isin(NOISE)]
        for sname, g in dd.groupby('subscriptionName'):
            out.append(f'\n## {strip(sname)} ({g.subscriptionId.iloc[0]})')
            for t, gg in g.groupby('resourceType'):
                items = '; '.join(f'{r.resourceName}[{r.resourceGroup}|{r.location}' + (f'|{r.skuName}' if s(getattr(r, "skuName", "")) else '') + ']'
                                  for r in gg.itertuples())
                out.append(f'- **{t.replace("microsoft.", "")}** ({len(gg)}): {items}')
        open(os.path.join(a.out, 'inventory_summary.md'), 'w').write('\n'.join(out))
        pips = df[df.resourceType == 'microsoft.network/publicipaddresses']
        f.append('## Public IP resources (addresses are not in the export – collect them separately)\n' +
                 '\n'.join(f'- {r.resourceName} ({strip(r.subscriptionName)} / {r.resourceGroup})' for r in pips.itertuples()) + '\n')
    open(os.path.join(a.out, 'findings.md'), 'w').write('\n'.join(f))
    print('Wrote', ', '.join(sorted(os.listdir(a.out))), 'to', a.out)


if __name__ == '__main__':
    main()
