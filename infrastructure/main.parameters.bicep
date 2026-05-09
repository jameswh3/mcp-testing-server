param location string = 'eastus'
param environmentName string = 'mcpdiag'
param apiKey string

module resources 'main.bicep' = {
  name: 'mcp-resources'
  params: {
    location: location
    environmentName: environmentName
    containerImage: 'mcrcontainerimage.azurecr.io/mcp-diagnostic-server:latest'
    apiKey: apiKey
  }
}

output containerAppUrl string = resources.outputs.containerAppUrl
output containerRegistryUrl string = resources.outputs.containerRegistryUrl
output keyVaultId string = resources.outputs.keyVaultId
output appInsightsId string = resources.outputs.appInsightsId
