@echo off
REM Azure deployment script for MCP Diagnostic Server (Windows)

setlocal enabledelayedexpansion

set RESOURCE_GROUP=rg-j3aibs-mcpdiagnostics
set LOCATION=eastus
set ENVIRONMENT_NAME=mcpdiag

echo =========================================
echo MCP Diagnostic Server - Azure Deploy
echo =========================================
echo.
echo Resource Group: %RESOURCE_GROUP%
echo Location: %LOCATION%
echo.

REM Generate API Key if not provided
if "!API_KEY!"=="" (
    echo Generating secure API key...
    for /f %%i in ('powershell -Command "[Convert]::ToHexString([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(32))"') do set API_KEY=%%i
    echo API Key: !API_KEY!
    echo.
    pause
)

REM Check if resource group exists
echo Checking resource group...
az group exists --resource-group "%RESOURCE_GROUP%" >nul 2>&1
if errorlevel 1 (
    echo Creating resource group...
    az group create ^
        --name "%RESOURCE_GROUP%" ^
        --location "%LOCATION%"
)

REM Deploy infrastructure
echo Deploying infrastructure...
for /f %%i in ('az deployment group create ^
    --resource-group "%RESOURCE_GROUP%" ^
    --template-file infrastructure/main.bicep ^
    --parameters ^
        environmentName="%ENVIRONMENT_NAME%" ^
        apiKey="!API_KEY!" ^
        location="%LOCATION%" ^
    --query "properties.outputs.containerRegistryUrl.value" ^
    -o tsv') do set REGISTRY=%%i

echo Infrastructure deployed successfully!
echo.
echo Container Registry: !REGISTRY!

REM Build and push Docker image
echo.
echo Building Docker image...
docker build -t !REGISTRY!/mcp-diagnostic-server:latest .

echo Logging into registry...
az acr login --name !REGISTRY:*.=!

echo Pushing image...
docker push !REGISTRY!/mcp-diagnostic-server:latest

REM Get container app URL
echo.
echo Getting container app URL...
for /f %%i in ('az deployment group show ^
    --resource-group "%RESOURCE_GROUP%" ^
    --name "mcp-resources" ^
    --query "properties.outputs.containerAppUrl.value" ^
    -o tsv') do set CONTAINER_APP=%%i

echo Server URL: !CONTAINER_APP!

echo.
echo =========================================
echo Deployment complete!
echo =========================================
echo.
echo Server is accessible at: !CONTAINER_APP!
echo API Key: !API_KEY! (save this securely^)
echo.
echo Test with:
echo curl -X POST !CONTAINER_APP!/tools/diagnostic_status ^
echo   -H "Authorization: Bearer !API_KEY!"
echo.
