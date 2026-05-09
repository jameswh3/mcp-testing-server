#!/bin/bash
# Azure deployment script for MCP Diagnostic Server

set -e

RESOURCE_GROUP="rg-j3aibs-mcpdiagnostics"
LOCATION="eastus"
ENVIRONMENT_NAME="mcpdiag"

echo "========================================="
echo "MCP Diagnostic Server - Azure Deploy"
echo "========================================="
echo ""
echo "Resource Group: $RESOURCE_GROUP"
echo "Location: $LOCATION"
echo ""

# Generate API Key if not provided
if [ -z "$API_KEY" ]; then
    echo "Generating secure API key..."
    API_KEY=$(openssl rand -hex 32)
    echo "API Key: $API_KEY"
    echo ""
    read -p "Press enter to continue..."
fi

# Check if resource group exists
echo "Checking resource group..."
if ! az group exists --resource-group "$RESOURCE_GROUP" | grep -q "true"; then
    echo "Creating resource group..."
    az group create \
        --name "$RESOURCE_GROUP" \
        --location "$LOCATION"
fi

# Deploy infrastructure
echo "Deploying infrastructure..."
DEPLOYMENT=$(az deployment group create \
    --resource-group "$RESOURCE_GROUP" \
    --template-file infrastructure/main.bicep \
    --parameters \
        environmentName="$ENVIRONMENT_NAME" \
        apiKey="$API_KEY" \
        location="$LOCATION" \
    --output json)

echo "Infrastructure deployed successfully!"
echo ""

# Extract outputs
REGISTRY=$(echo "$DEPLOYMENT" | jq -r '.properties.outputs.containerRegistryUrl.value')
echo "Container Registry: $REGISTRY"

# Build and push Docker image
echo ""
echo "Building Docker image..."
docker build -t "$REGISTRY/mcp-diagnostic-server:latest" .

echo "Logging into registry..."
az acr login --name "${REGISTRY%%.azurecr.io}"

echo "Pushing image..."
docker push "$REGISTRY/mcp-diagnostic-server:latest"

# Get container app URL
echo ""
echo "Getting container app URL..."
CONTAINER_APP=$(echo "$DEPLOYMENT" | jq -r '.properties.outputs.containerAppUrl.value')
echo "Server URL: $CONTAINER_APP"

echo ""
echo "========================================="
echo "Deployment complete!"
echo "========================================="
echo ""
echo "Server is accessible at: $CONTAINER_APP"
echo "API Key: $API_KEY (save this securely)"
echo ""
echo "Test with:"
echo "curl -X POST $CONTAINER_APP/tools/diagnostic_status \\"
echo "  -H \"Authorization: Bearer $API_KEY\""
echo ""
