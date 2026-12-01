---
name: azure-infra-diagram
description: Builds a complete, customer-ready Azure infrastructure diagram (draw.io, PDF, PNG and an interactive HTML page with IP plan, peerings and observations) from design documents, knowledge-transfer transcripts, Azure inventory exports and topology screenshots. Use when asked to document, map or diagram an Azure estate, landing zone, hub-and-spoke or Virtual WAN network.
---

# Azure infrastructure diagram

Turns a pile of source material about an Azure estate into one accurate, as-built architecture diagram.
Everything is driven by a single `model.json`; the scripts handle layout, icons, exports and checks.

## Setup (once)

```bash
pip install pandas openpyxl python-docx pypdf pillow playwright
python -m playwright install chromium        # or set CHROME_PATH to an installed Chrome/Edge
```
Optional: LibreOffice (`soffice`) converts EMF diagrams embedded in Word files to PNG.

Scripts live in this skill's `scripts/` folder. Work in a separate folder (e.g. `work/` and `out/`).

## Workflow

### 1. Gather the inputs
Expect some or all of: high-level design (HLD), low-level design (LLD), knowledge-transfer transcripts,
resource / VNet / subnet / peering exports, Network Watcher topology screenshots, extra spreadsheets
(e.g. public DNS / WAF sites). If there are no inventory exports, give the user the Resource Graph
queries in `references/inventory-queries.md` (queries 2 and 3 at minimum; 4, 5 and 6 add VM placement,
public IP addresses and firewall IPs).

### 2. Extract and read **everything**
```bash
python scripts/extract_docs.py <docs...> --out work/docs
python scripts/summarise_inventory.py --subnets subnets.csv --peerings peerings.csv \
    --resources resources.csv [--nics nics.csv --pips pips.csv] [--hub-vnets hub1,hub2] \
    [--strip-prefix "Company - "] --out work
```
Read every `work/docs/*.txt` file and `work/inventory_summary.md` completely, in pages if long. Look at
embedded diagrams (`*_media/`) and screenshots. Transcripts are long and conversational; the key facts
(circuits, providers, partner names, DNAT rules, DR process, legacy items) are often mentioned once in passing.

### 3. Reconcile the sources ("connect the dots")
Keep running notes of facts, each with where it came from (for your own use only, never on the diagram).
Rules:
- **The live inventory wins** for names, address ranges, SKUs, what exists and how it is connected.
  Design documents often use planned names (e.g. `vnet-prod-shared-id`) that differ from deployed ones.
- **Design docs and transcripts fill gaps** the inventory cannot show: on-premises sites, circuits and
  bandwidth, carrier/colocation, partner purpose, routing intent, DNAT rules, DR runbook, ownership.
- Something described as retired but present in the inventory → show it (it exists) and mention it.
- Something described but absent from the inventory → don't draw it as fact; list it as a question.
- Map VMs to subnets by NIC export when available, otherwise by matching resource-group / NSG names
  (state it as inferred in your reply).
- Read `work/findings.md`: overlaps, unconnected VNets, empty VNets, external peerings → observations.

### 4. Write `model.json`
Start from `work/network_skeleton.json` (regions → subscriptions → VNets with CIDRs, subnets, hub state,
direct peerings with full remote names and regional / cross-region scope) and `references/example-model.json`.
Schema: `references/model-schema.md`. Typical layout:
- **Top row (`external`)**: offices & on-premises, carrier/colocation, partner S2S VPN sites, remote users,
  internet & public edge (DNS/WAF/CDN provider as a table, external clients, SFTP servers).
- **Hubs**: one per region with ExpressRoute, S2S VPN, P2S and firewall tiles; list firewall public IPs as chips.
- **`connections`**: external box → hub tile (er / s2s / p2s / inet).
- **Regions**: primary region wide (3 columns), DR region narrow (1 column). One box per subscription;
  each VNet shows CIDR, role, DNS, subnets with prefixes and what runs in them, then platform services
  (Key Vault, Log Analytics, backup, PaaS) as an icon grid. Add a "failover to DR" summary box if there is a DR process.
- **Bottom**: tenant-wide services (identity, policy, firewall manager, DNS, monitoring, security, backup),
  legend (automatic) and short design notes.
- **`html`**: `ip_plan` and `peerings` from `work/html_tables.json`; `observations` = issues worth raising.

### 5. Build, look, fix, repeat
```bash
python scripts/build_diagram.py model.json --out out
python scripts/export.py out/diagram.svg --overview --to out/overview.png       # whole picture
python scripts/export.py out/diagram.svg --crop X,Y,W,H --to out/crop.png        # zoom into any area
```
Look at the overview and at crops of every area: text overflowing boxes, labels over lines, unbalanced
columns (move subscriptions between columns), empty space. Fix the model and rebuild.

### 6. Verify, then export
```bash
python scripts/verify.py out/diagram.svg --subnets subnets.csv
python scripts/export.py out/diagram.svg --name <Customer>_Azure_Infrastructure
```
`verify.py` fails on words that reveal where information came from (KT, transcript, HLD, LLD …),
lists prefixes that don't match the export, and flags public IPs shown more than once.
Then check by hand: VNet / hub-connection / peering counts match `findings.md`; every subscription is present.

### 7. Deliver
- `<name>.drawio` – editable (diagrams.net / draw.io desktop / VS Code draw.io extension; Visio can import it)
- `<name>.pdf`, `<name>.png` – for documents and email
- `<name>.html` – interactive: zoom/pan diagram, IP plan, peerings, observations tabs (open locally)

In your reply, list what you inferred, conflicts between sources, and items to confirm with the customer.

## Rules for the diagram
- **Never mention sources** on the diagram or in the HTML ("per the LLD", "from the KT session", "inventory says").
- No people's names from transcripts; no secrets, keys or passwords.
- Use exact resource names from the inventory; write full remote VNet names in peering tables.
- Mark peering scope (regional / cross-region / external) and VNet state (hub / direct peering / not connected).
- When the user supplies values (IPs, site tables), use them verbatim, but point out conflicts
  (e.g. the same public IP given for a VM and for a firewall) instead of silently picking one.
- A VM's own public IP is reached directly from the internet, never through the hub firewall; hub
  connection only affects its private and (if a default route is propagated) outbound traffic.

## Handling change requests
Edit `model.json` only (never the generated SVG/draw.io), rebuild, re-run `verify.py`, re-export,
and look at a crop of the changed area before delivering.
