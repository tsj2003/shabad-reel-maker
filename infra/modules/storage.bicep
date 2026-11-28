@description('Azure region.')
param location string

@description('Exact storage account name from prepare-plan.json.')
param storageAccountName string

@description('AppOnboard session tags.')
param tags object

resource storageAccount 'Microsoft.Storage/storageAccounts@2026-12-01' = {
  name: storageAccountName
  location: location
  tags: tags
  sku: {
    name: 'Standard_LRS'
  }
  kind: 'StorageV2'
  properties: {
    accessTier: 'Hot'
    supportsHttpsTrafficOnly: true
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    networkAcls: {
      bypass: 'AzureServices'
      defaultAction: 'Allow'
    }
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2026-12-01' = {
  parent: storageAccount
  name: 'default'
  properties: {
    deleteRetentionPolicy: {
      enabled: true
      days: 7
    }
  }
}

resource uploads 'Microsoft.Storage/storageAccounts/blobServices/containers@2026-12-01' = {
  parent: blobService
  name: 'uploads'
  properties: {
    publicAccess: 'None'
  }
}

resource reels 'Microsoft.Storage/storageAccounts/blobServices/containers@2026-12-01' = {
  parent: blobService
  name: 'reels'
  properties: {
    publicAccess: 'None'
  }
}

@description('ARM resource id of the storage account.')
output id string = storageAccount.id

@description('Storage account name. Wired to the app as AZURE_STORAGE_ACCOUNT. Account keys are not outputs.')
output name string = storageAccount.name
