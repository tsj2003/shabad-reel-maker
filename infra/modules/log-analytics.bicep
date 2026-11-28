@description('Azure region.')
param location string

@description('Exact Log Analytics workspace name from prepare-plan.json.')
param workspaceName string

@description('AppOnboard session tags.')
param tags object

resource logAnalyticsWorkspace 'Microsoft.OperationalInsights/workspaces@2026-03-01' = {
  name: workspaceName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
  }
}

@description('ARM resource id of the workspace.')
output id string = logAnalyticsWorkspace.id

@description('Workspace name.')
output name string = logAnalyticsWorkspace.name

@description('Workspace customer id (GUID). Used by the Container Apps environment log sink.')
output customerId string = logAnalyticsWorkspace.properties.customerId
