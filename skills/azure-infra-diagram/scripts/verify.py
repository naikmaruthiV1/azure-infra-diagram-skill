#!/usr/bin/env python3
"""Check a built diagram against the inventory and the delivery rules.

Usage:
    python verify.py OUTDIR/diagram.svg [--subnets subnets.csv] [--banned "KT,transcript,HLD,LLD"]

Reports:
  * address prefixes on the diagram that are not in the subnet export (typos or design-only values)
  * VNet / subnet prefixes in the export that the diagram does not show
  * banned words (by default: references to where information came from)
  * public IPv4 addresses that appear more than once (e.g. one IP shown on a VM and on a firewall)
Exit code 1 if banned words are found.
"""
import argparse, html, ipaddress, re, sys
from collections import Counter

DEFAULT_BANNED = ['KT', 'transcript', 'HLD', 'LLD', 'knowledge transfer', 'inventory export', 'CSV', 'meeting recording',
                  'according to', 'as per the']


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('svg'); ap.add_argument('--subnets'); ap.add_argument('--banned')
    a = ap.parse_args()
    svg = open(a.svg, encoding='utf-8').read()
    text = html.unescape(' \n'.join(re.findall(r'>([^<]+)</text>', svg)))
    bad = 0
    banned = [b.strip() for b in a.banned.split(',')] if a.banned else DEFAULT_BANNED
    for w in banned:
        hits = re.findall(r'[^\n]{0,40}\b' + re.escape(w) + r'\b[^\n]{0,40}', text, re.I)
        if hits:
            bad = 1; print(f'BANNED "{w}":'); [print('   ', h.strip()) for h in hits[:5]]
    cidrs = set(re.findall(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}/\d{1,2}\b', text))
    if a.subnets:
        import pandas as pd
        s = pd.read_csv(a.subnets)
        known = set(s.vnetAddressSpaces.dropna().str.split(';').explode()) | set(s.subnetAddressPrefix.dropna())
        if 'subnetAddressPrefixes' in s: known |= set(s.subnetAddressPrefixes.dropna().str.split(';').explode())
        print('Prefixes on diagram but not in export:', sorted(cidrs - known) or 'none')
        print('Prefixes in export not written in full on diagram:', sorted(known - cidrs) or 'none')
    ips = [ip for ip in re.findall(r'(?<![\d./])(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?![\d/])', text)
           if not ipaddress.ip_address(ip).is_private]
    dup = [ip for ip, n in Counter(ips).items() if n > 1]
    print('Public IPs shown more than once:', dup or 'none')
    print('OK' if not bad else 'FAILED: remove banned words')
    sys.exit(bad)


if __name__ == '__main__':
    main()
