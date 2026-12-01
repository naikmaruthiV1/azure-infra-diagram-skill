# Inventory queries (Azure Resource Graph)

Run these in **Azure Portal → Resource Graph Explorer** (select every subscription in scope), then **Download as CSV**.
Or with Azure CLI: `az graph query -q "<query>" --first 1000 -o json` (add `--management-groups <id>` or `--subscriptions`).
Column names match what `scripts/summarise_inventory.py` expects. These are starting points; if a column
comes back empty in your tenant, check the property path in the resource JSON and adjust.

Subscription-name join used below:

```kusto
| join kind=leftouter (resourcecontainers | where type =~ 'microsoft.resources/subscriptions'
    | project subscriptionId, subscriptionName = name) on subscriptionId
```

## 1. Resources (resources.csv)
```kusto
resources
| join kind=leftouter (resourcecontainers | where type =~ 'microsoft.resources/subscriptions' | project subscriptionId, subscriptionName = name) on subscriptionId
| project subscriptionName, subscriptionId, resourceGroup, resourceName = name, resourceType = type, location, kind,
          skuName = tostring(sku.name), skuTier = tostring(sku.tier), managedBy, tags = tostring(tags), resourceId = id
```

## 2. VNets and subnets (subnets.csv)
```kusto
resources
| where type =~ 'microsoft.network/virtualnetworks'
| extend vnetAddressSpaces = strcat_array(properties.addressSpace.addressPrefixes, ';'),
         dnsServers = strcat_array(properties.dhcpOptions.dnsServers, ';')
| mv-expand subnet = properties.subnets
| extend subnetName = tostring(subnet.name),
         subnetAddressPrefix = tostring(subnet.properties.addressPrefix),
         subnetAddressPrefixes = strcat_array(subnet.properties.addressPrefixes, ';'),
         networkSecurityGroupId = tostring(subnet.properties.networkSecurityGroup.id),
         routeTableId = tostring(subnet.properties.routeTable.id),
         natGatewayId = tostring(subnet.properties.natGateway.id)
| join kind=leftouter (resourcecontainers | where type =~ 'microsoft.resources/subscriptions' | project subscriptionId, subscriptionName = name) on subscriptionId
| project subscriptionName, subscriptionId, resourceGroup, location, vnetName = name, vnetAddressSpaces, dnsServers,
          subnetName, subnetAddressPrefix, subnetAddressPrefixes, networkSecurityGroupId, routeTableId, natGatewayId, vnetResourceId = id
```

## 3. VNet peerings incl. vWAN hub connections (peerings.csv)
```kusto
resources
| where type =~ 'microsoft.network/virtualnetworks'
| mv-expand peering = properties.virtualNetworkPeerings
| where isnotempty(peering)
| extend peeringName = tostring(peering.name),
         peeringState = tostring(peering.properties.peeringState),
         remoteVNetId = tostring(peering.properties.remoteVirtualNetwork.id),
         allowVirtualNetworkAccess = tobool(peering.properties.allowVirtualNetworkAccess),
         allowForwardedTraffic = tobool(peering.properties.allowForwardedTraffic),
         allowGatewayTransit = tobool(peering.properties.allowGatewayTransit),
         useRemoteGateways = tobool(peering.properties.useRemoteGateways)
| join kind=leftouter (resourcecontainers | where type =~ 'microsoft.resources/subscriptions' | project subscriptionId, subscriptionName = name) on subscriptionId
| project subscriptionName, subscriptionId, resourceGroup, location, sourceVNet = name, peeringName, peeringState,
          remoteVNetId, allowVirtualNetworkAccess, allowForwardedTraffic, allowGatewayTransit, useRemoteGateways
```
vWAN hub connections appear as peerings named `RemoteVnetToHubPeering_*` to a Microsoft-managed `HV_*` VNet.
For a classic hub-and-spoke, pass the hub VNet names with `--hub-vnets`.

## 4. NICs – puts VMs into subnets (nics.csv)
```kusto
resources
| where type =~ 'microsoft.network/networkinterfaces'
| mv-expand ipc = properties.ipConfigurations
| project nic = name, vm = tostring(split(tostring(properties.virtualMachine.id), '/')[8]),
          subnetId = tostring(ipc.properties.subnet.id), privateIp = tostring(ipc.properties.privateIPAddress),
          publicIpId = tostring(ipc.properties.publicIPAddress.id)
```

## 5. Public IP addresses (pips.csv)
```kusto
resources
| where type =~ 'microsoft.network/publicipaddresses'
| project name, ipAddress = tostring(properties.ipAddress), attachedTo = tostring(properties.ipConfiguration.id),
          resourceGroup, subscriptionId, location, sku = tostring(sku.name)
```

## 6. Azure Firewall public IPs (secured vWAN hubs don't expose them as separate resources)
```kusto
resources
| where type =~ 'microsoft.network/azurefirewalls'
| mv-expand a = properties.hubIPAddresses.publicIPs.addresses
| project firewall = name, location, publicIp = tostring(a.address)
```

## 7. VPN sites, ExpressRoute circuits and gateways
```kusto
resources
| where type in~ ('microsoft.network/vpnsites', 'microsoft.network/expressroutecircuits', 'microsoft.network/vpngateways',
                  'microsoft.network/expressroutegateways', 'microsoft.network/p2svpngateways', 'microsoft.network/virtualhubs')
| project type, name, location, resourceGroup,
          addressPrefixes = strcat_array(properties.addressSpace.addressPrefixes, ';'),
          provider = tostring(properties.serviceProviderProperties.serviceProviderName),
          peeringLocation = tostring(properties.serviceProviderProperties.peeringLocation),
          bandwidthMbps = tostring(properties.serviceProviderProperties.bandwidthInMbps),
          hubAddress = tostring(properties.addressPrefix)
```
