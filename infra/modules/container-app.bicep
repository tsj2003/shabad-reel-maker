@description('Azure region.')
param location string

@description('Exact Container App name from prepare-plan.json.')
param containerAppName string

@description('Container Apps environment resource id.')
param environmentId string

@description('Image to run. Defaults to the public placeholder so Phase 1 does not pull from ACR.')
param containerImage string = 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'

@description('ACR login server. Used only when containerImage is not the placeholder.')
param acrLoginServer string

@description('Storage account name exposed to the app. No account key is passed.')
param storageAccountName string

@description('AppOnboard session tags.')
param tags object

param appPort int = 8000

var placeholderImage = 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'
var isPlaceholder = containerImage == placeholderImage
var effectivePort = isPlaceholder ? 80 : appPort
// The placeholder image serves GET / on port 80. The app serves GET /healthz.
var probePath = isPlaceholder ? '/' : '/healthz'

resource containerApp 'Microsoft.App/containerApps@2026-07-01' = {
  name: containerAppName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    managedEnvironmentId: environmentId
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: effectivePort
        transport: 'auto'
        allowInsecure: false
        traffic: [
          {
            latestRevision: true
            weight: 100
          }
        ]
      }
      registries: isPlaceholder ? [] : [
        {
          server: acrLoginServer
          identity: 'system'
        }
      ]
      secrets: []
    }
    template: {
      containers: [
        {
          name: 'shabad-reel-maker'
          image: containerImage
          resources: {
            cpu: '2'
            memory: '4Gi'
          }
          env: [
            {
              name: 'PORT'
              value: string(effectivePort)
            }
            {
              name: 'DATA_DIR'
              value: '/var/app/data'
            }
            {
              name: 'MAX_UPLOAD_MB'
              value: '200'
            }
            {
              name: 'FONT_PATH'
              value: '/usr/share/fonts/truetype/noto/NotoSansGurmukhi-Regular.ttf'
            }
            {
              name: 'AZURE_STORAGE_ACCOUNT'
              value: storageAccountName
            }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: probePath
                port: effectivePort
                scheme: 'HTTP'
              }
              initialDelaySeconds: 10
              periodSeconds: 30
              timeoutSeconds: 5
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: {
                path: probePath
                port: effectivePort
                scheme: 'HTTP'
              }
              initialDelaySeconds: 5
              periodSeconds: 10
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 2
      }
    }
  }
}

@description('Container App name.')
output name string = containerApp.name

@description('System-assigned managed identity principal id.')
output principalId string = containerApp.identity.principalId

@description('Public ingress hostname.')
output fqdn string = containerApp.properties.configuration.ingress.fqdn
