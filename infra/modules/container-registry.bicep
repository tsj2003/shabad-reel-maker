@description('Azure region.')
param location string

@description('Exact Container Registry name from prepare-plan.json.')
param registryName string

@description('AppOnboard session tags.')
param tags object

resource registry 'Microsoft.ContainerRegistry/registries@2026-11-01' = {
  name: registryName
  location: location
  tags: tags
  sku: {
    name: 'Basic'
  }
  properties: {
    adminUserEnabled: false
    publicNetworkAccess: 'Enabled'
    anonymousPullEnabled: false
  }
}

@description('ARM resource id of the registry.')
output id string = registry.id

@description('Registry name.')
output name string = registry.name

@description('Registry login server. The Container App uses this only after the placeholder image is replaced.')
output loginServer string = registry.properties.loginServer
