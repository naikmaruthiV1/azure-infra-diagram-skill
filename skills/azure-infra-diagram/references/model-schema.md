# model.json schema

`scripts/build_diagram.py` turns one JSON file into the diagram. Start from `references/example-model.json`
and the generated `work/network_skeleton.json`. Every section except `title` and `regions` is optional.

```text
{
  "title", "subtitle", "stamp", "file_name",          # header text; file_name = output base name
  "column_width": 946,                                 # width of one subscription column (px)
  "external": { "title", "boxes": [ BOX ] },           # top row: offices, partners, users, internet
  "hubs": [ HUB ],                                     # one per region that has a hub (max 2 laid out side by side)
  "vwan": { "title", "text", "link_label" },           # box between two hubs + hub-to-hub arrow
  "connections": [ CONN ],                             # arrows from external boxes to hub tiles
  "regions": [ REGION ],                               # main body
  "global": { "title", "columns": 3, "tiles": [ ITEM ] },
  "notes": [ "text", ... ],                            # design notes panel
  "html": { "observations": [[title, text]], "ip_plan": [ {...} ], "peerings": [ {...} ] }
}
```

**BOX** `{ "key", "title", "icon", "color", "weight": 1, "columns": 1, "items": [ ITEM ] }`
– `weight` sets relative width in the top row; `columns` lays items out in a grid.

**ITEM** (in boxes and `global.tiles`) is one of:
- tile: `{ "icon", "title", "text" }`
- table: `{ "type": "table", "icon", "title", "text", "color", "columns": [{"title", "width", "mono"}], "rows": [[cell, ...]] }` – `\n` in a cell makes a new line
- row of tiles side by side: `{ "type": "row", "tiles": [ tile, tile ] }`

**HUB** `{ "key", "region", "title", "subtitle", "color", "width", "region_label", "tiles": [ HUBTILE ] }`
– `region` = key of the region it sits above; `region_label` = text on the arrow down to the region (use `""` for an unlabelled arrow, omit for none).

**HUBTILE** `{ "key", "icon", "title", "text", "color", "ips": ["x.x.x.x"], "ip_label", "weight" }` – `ips` draws public-IP chips (firewalls).

**CONN** `{ "from": BOX.key, "to": [HUB.key, HUBTILE.key], "kind": "er|s2s|p2s|inet|other", "label" }` – routing and levels are automatic.

**REGION** `{ "key", "title", "subtitle", "color", "columns": [ [ SUB, SUB ], [ SUB ] ] }` – each inner list is a column, stacked top to bottom. Balance column heights by moving subscriptions between columns.

**SUB** `{ "name", "id", "caption", "icon": "sub", "vnets": [ VNET ], "services": [[icon, title, text], ...] }`

**VNET** `{ "name", "cidr", "role", "dns", "state": "hub|peer|none", "badge", "subnets": [[name, prefix, text, icon]], "peerings": [ PEER ] }`
– `state` sets the border: blue = hub-connected, orange dashed = direct peering only, grey dashed = not connected. Use `\n` and `•` in subnet text for lists.

**PEER** `{ "name", "remote", "remote_subscription", "remote_rg", "scope": "reg|xr|ext", "scope_label", "state", "forwarded": true }`

**Colours**: any hex value or one of `er, s2s, p2s, inet, hub, peer, uks, ukw, r1, r2, r3, r4, policy`.

**Icons**: file names in `assets/icons` without `.svg`. Run
`python -c "import sys; sys.path.insert(0,'scripts'); import diagram_lib; print(diagram_lib.available_icons())"`.
Main ones: vnet subnet fw fwpol fwmgr vwan vhub er vgw lng bastion pip pe dns tm fd waf nat nsg ipg rt vpnclient agw lb
vm vmss des func app apim sb appcfg logic kv sentinel defender law appi auto rsv monitor policy update sa sync share
sql sqlsrv sqlvm sqlmi pool cosmos mongo adf syn purview databricks acr aks avd entra connect pim aadds users mg sub
globe dc search building cloud partner fortigate web redis eventhub eventgrid postgres mysql cdn ddos privdnsres aoai.
