targetScope = 'subscription'

@description('Logical environment name. Matches prepare-plan.json naming.resourcePrefix.')
@minLength(1)
@maxLength(64)
param environmentName string

@description('Azure region for the resource group and all resources.')
@minLength(1)
param location string

@description('AppOnboard session id.')
param sessionId string

@description('Display name of the deployer.')
param deployedBy string

@description('ISO 8601 timestamp applied as the created-at tag. Do not use utcNow().')
param createdAt string

@description('Object id of the signed-in deployer. Deploy passes this from az ad signed-in-user show. This plan has no Key Vault, so no Key Vault role is assigned.')
#disable-next-line no-unused-params
param deployerObjectId string

@description('Container image. Phase 1 uses the public placeholder. Phase 2 overrides this with the ACR image.')
param containerImage string = 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'

var tags = {
  'app-onboard-skill': 'true'
  'app-onboard-session-id': sessionId
  'created-at': createdAt
  environment: environmentName
  'deployed-by': deployedBy
}

resource rg 'Microsoft.Resources/resourceGroups@2026-06-01' = {
  name: 'rg-shabad-reel-maker-dev-8912'
  location: location
  tags: tags
}

module logAnalytics 'modules/log-analytics.bicep' = {
  name: 'log-analytics'
  scope: rg
  params: {
    location: location
    workspaceName: 'log-shabad-reel-maker-dev-8912'
    tags: tags
  }
}

module containerRegistry 'modules/container-registry.bicep' = {
  name: 'container-registry'
  scope: rg
  params: {
    location: location
    registryName: 'crshabadreelmakerdev8912'
    tags: tags
  }
}

module storage 'modules/storage.bicep' = {
  name: 'storage'
  scope: rg
  params: {
    location: location
    storageAccountName: 'stshabadreelmakerdev8912'
    tags: tags
  }
}

module containerAppEnvironment 'modules/container-app-environment.bicep' = {
  name: 'container-app-environment'
  scope: rg
  params: {
    location: location
    environmentResourceName: 'cae-shabad-reel-maker-dev-8912'
    logAnalyticsWorkspaceName: logAnalytics.outputs.name
    workspaceCustomerId: logAnalytics.outputs.customerId
    tags: tags
  }
}

module containerApp 'modules/container-app.bicep' = {
  name: 'container-app'
  scope: rg
  params: {
    location: location
    containerAppName: 'ca-shabad-reel-maker-dev-8912'
    environmentId: containerAppEnvironment.outputs.id
    containerImage: containerImage
    acrLoginServer: containerRegistry.outputs.loginServer
    storageAccountName: storage.outputs.name
    tags: tags
  }
}

module roleAssignments 'modules/role-assignments.bicep' = {
  name: 'role-assignments'
  scope: rg
  params: {
    containerAppPrincipalId: containerApp.outputs.principalId
    registryName: containerRegistry.outputs.name
    storageAccountName: storage.outputs.name
  }
}
