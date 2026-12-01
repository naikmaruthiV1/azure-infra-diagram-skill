# Azure infrastructure diagram – Agent Skill

An [Agent Skill](https://agentskills.io) that turns design documents, knowledge-transfer transcripts and Azure
inventory exports into a complete, customer-ready Azure infrastructure diagram:

- `*.drawio` – editable diagram (draw.io / diagrams.net, VS Code draw.io extension, importable into Visio)
- `*.pdf` and `*.png` – for documents and email
- `*.html` – interactive page: zoomable diagram plus IP address plan, VNet peerings and observations tabs

It covers on-premises and partner connectivity (ExpressRoute, S2S / P2S VPN), Virtual WAN or hub-and-spoke hubs with
firewalls and public IPs, every subscription, VNet and subnet with address ranges, direct peerings
(regional / cross-region), platform services, DR and tenant-wide services.

## Install

**GitHub Copilot** (agent mode in VS Code / Visual Studio / JetBrains, Copilot CLI, Copilot app)

```bash
# per repository
mkdir -p .github/skills && cp -r skills/azure-infra-diagram .github/skills/
# or for all your projects
mkdir -p ~/.copilot/skills && cp -r skills/azure-infra-diagram ~/.copilot/skills/
```

Or with GitHub CLI 2.90+: `gh skill install naikmaruthiV1/azure-infra-diagram-skill azure-infra-diagram`

**Claude Code**: copy `skills/azure-infra-diagram` to `.claude/skills/` or `~/.claude/skills/`.

**Microsoft 365 Copilot**: zip the `azure-infra-diagram` folder (with `SKILL.md` at the root of the zip) and upload it
as a skill. Script execution depends on the Copilot surface; GitHub Copilot agent mode runs the full workflow.

## Requirements

```bash
pip install -r skills/azure-infra-diagram/requirements.txt
python -m playwright install chromium   # or set CHROME_PATH to an installed Chrome / Edge
```

## Use

Put the customer's documents (HLD, LLD, transcripts) and inventory exports in the workspace and ask, for example:

> Build the Azure infrastructure diagram from these files.

No inventory yet? `skills/azure-infra-diagram/references/inventory-queries.md` has the Azure Resource Graph
queries to export resources, subnets, peerings, NICs, public IPs and firewall IPs.

Try it without customer data:

```bash
cd skills/azure-infra-diagram
python scripts/build_diagram.py references/example-model.json --out ../../out
python scripts/export.py ../../out/diagram.svg --name Contoso_Azure_Infrastructure
```

## Contents

| Path | Purpose |
|---|---|
| `SKILL.md` | Workflow and rules the agent follows |
| `scripts/extract_docs.py` | Text and embedded diagrams from .docx, .pdf, .xlsx, .vsdx |
| `scripts/summarise_inventory.py` | Inventory summary, network skeleton, automatic findings |
| `scripts/build_diagram.py` | `model.json` → SVG, draw.io and HTML |
| `scripts/export.py` | PNG / PDF export and zoomed crops for visual checks |
| `scripts/verify.py` | Address and duplicate-IP checks; blocks source references on the diagram |
| `references/` | Model schema, worked example (fictional Contoso), Resource Graph queries |
| `assets/icons/` | Microsoft Azure architecture icons and a few generic glyphs |
