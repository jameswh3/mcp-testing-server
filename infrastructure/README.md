# Azure Infrastructure Deployment

This directory contains Bicep templates for deploying the MCP Diagnostic Server to Azure.

## Resources Created

- **Azure Container Registry** - For storing Docker images
- **Azure Container Apps** - Serverless container hosting
- **Azure Key Vault** - Secure API key storage
- **Application Insights** - Monitoring and logging
- **Log Analytics Workspace** - Centralized logging

## Deployment Steps

### 1. Prepare

```bash
# Set your resource group
export RESOURCE_GROUP=rg-j3aibs-mcpdiagnostics
export LOCATION=eastus
export ENVIRONMENT_NAME=mcpdiag
```

### 2. Generate API Key

```bash
# Create a secure random API key
export API_KEY=$(openssl rand -hex 32)
echo "API Key: $API_KEY"
# Save this securely - you'll need it to call the server
```

### 3. Deploy Infrastructure

```bash
# Deploy using Azure CLI
az deployment group create \
  --resource-group $RESOURCE_GROUP \
  --template-file main.bicep \
  --parameters \
    environmentName=$ENVIRONMENT_NAME \
    apiKey=$API_KEY \
    location=$LOCATION
```

### 4. Build and Push Docker Image

```bash
# Get ACR login server
export REGISTRY=$(az acr list --resource-group $RESOURCE_GROUP --query '[0].loginServer' -o tsv)

# Login to ACR
az acr login --name ${REGISTRY%%.azurecr.io}

# Build image
docker build -t ${REGISTRY}/mcp-diagnostic-server:latest .

# Push to registry
docker push ${REGISTRY}/mcp-diagnostic-server:latest
```

### 5. Deploy Container App

```bash
# Get container image URL
export IMAGE_URL=${REGISTRY}/mcp-diagnostic-server:latest

# Update deployment with image
az deployment group create \
  --resource-group $RESOURCE_GROUP \
  --template-file main.bicep \
  --parameters \
    environmentName=$ENVIRONMENT_NAME \
    apiKey=$API_KEY \
    location=$LOCATION \
    containerImage=$IMAGE_URL
```

### 6. Get Container App URL

```bash
# Retrieve the public endpoint
az containerapp show \
  --resource-group $RESOURCE_GROUP \
  --name ca-${ENVIRONMENT_NAME} \
  --query properties.configuration.ingress.fqdn \
  -o tsv
```

## Using the Deployed Server

### Call a Tool

```bash
# Set your server URL and API key
export SERVER_URL=https://ca-mcpdiag.region.azurecontainerapp.io
export API_KEY=your-generated-api-key

# Example: Test 5-second delay
curl -X POST $SERVER_URL/tools/delay_response \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"delay_seconds": 5}'
```

## Monitoring

### View Logs

```bash
# Stream Container App logs
az containerapp logs show \
  --resource-group $RESOURCE_GROUP \
  --name ca-${ENVIRONMENT_NAME} \
  -f
```

### Application Insights Queries

```kusto
// View all tool calls
traces
| where timestamp > ago(1d)
| where message contains "Tool call"
| project timestamp, message

// Response times by tool
traces
| where timestamp > ago(1d)
| where message contains "Tool call"
| summarize avg(duration) by tostring(message)

// Error rate
traces
| where timestamp > ago(1d)
| summarize Total=count(), Errors=countif(severity == "Error") by bin(timestamp, 1h)
```

## Cleanup

```bash
# Delete the resource group (removes all resources)
az group delete --resource-group $RESOURCE_GROUP --yes
```

## Troubleshooting

### Container App won't start

```bash
# Check container logs
az containerapp logs show \
  --resource-group $RESOURCE_GROUP \
  --name ca-${ENVIRONMENT_NAME} \
  -f

# Verify API Key is set
az keyvault secret show \
  --vault-name kvmcpdiag* \
  --name api-key
```

### Can't connect to server

```bash
# Verify ingress is enabled and public
az containerapp show \
  --resource-group $RESOURCE_GROUP \
  --name ca-${ENVIRONMENT_NAME} \
  --query properties.configuration.ingress
```

## Architecture

```
GitHub/Local
    |
    v
Docker Build
    |
    v
ACR (Container Registry)
    |
    v
Container Apps (Running Server)
    |
    +---> Key Vault (API Key)
    +---> App Insights (Logging)
    +---> Log Analytics (Monitoring)
```
