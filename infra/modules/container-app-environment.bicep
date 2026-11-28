@description('Azure region.')
param location string

@description('Exact Container Apps environment name from prepare-plan.json.')
param environmentResourceName string

@description('Log Analytics workspace name in this resource group.')
param logAnalyticsWorkspaceName string

@description('Log Analytics customer id GUID.')
param workspaceCustomerId string

@description('AppOnboard session tags.')
param tags object

resource logAnalyticsWorkspace 'Microsoft.OperationalInsights/workspaces@2026-03-01' existing = {
  name: logAnalyticsWorkspaceName
}

resource containerAppsEnvironment 'Microsoft.App/managedEnvironments@2026-07-01' = {
  name: environmentResourceName
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: workspaceCustomerId
        sharedKey: logAnalyticsWorkspace.listKeys().primarySharedKey
      }
    }
  }
}

@description('ARM resource id of the Container Apps environment.')
output id string = containerAppsEnvironment.id

@description('Container Apps environment name.')
output name string = containerAppsEnvironment.name
