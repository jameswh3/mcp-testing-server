# MCP Diagnostic Server - Quick Start

## What You Have

A complete, production-ready Python MCP diagnostic server for testing how agents handle:
- **Response delays** (0-300 seconds)
- **Large payloads** (1-10,000 KB)
- **Exact-length payloads** (precise character counts)
- **Async jobs + polling** (submit now, check status later)
- **Combined scenarios** (realistic timeout + payload tests)

**Supported Agents:** Copilot Studio, M365 Agent Toolkit, Foundry, Custom Agents

---

## Local Testing (5 minutes)

### 1. Setup

**Windows:**
```cmd
setup.bat
```

**Linux/macOS:**
```bash
chmod +x setup.sh
./setup.sh
```

### 2. Run Server Locally

```bash
source venv/bin/activate
python src/server.py
```

You'll see:
```
INFO:     Uvicorn running on http://0.0.0.0:8080
```

### 3. Test in Another Terminal

```bash
export API_KEY=test-key-12345
export SERVER_URL=http://localhost:8080
python test_client.py
```

Expected output:
```
============================================================
# MCP DIAGNOSTIC SERVER - TEST SUITE
# Server: http://localhost:8080
============================================================

============================== TEST ==============================
TEST: /health endpoint
============================================================
{
  "status": "healthy",
  "timestamp": "2026-05-09T..."
}
✓ PASSED

... (more tests)

============================================================
# ALL TESTS PASSED ✓
============================================================
```

---

## Deploy to Azure (15 minutes)

### 1. Create Resource Group

```bash
export RESOURCE_GROUP=rg-j3aibs-mcpdiagnostics
export LOCATION=eastus

az group create \
  --name $RESOURCE_GROUP \
  --location $LOCATION
```

### 2. Generate Secure API Key

```bash
export API_KEY=$(openssl rand -hex 32)
echo "Your API Key: $API_KEY"
# Save this somewhere secure!
```

### 3. Deploy Infrastructure

**Windows:**
```cmd
set API_KEY=your-generated-key-here
deploy.bat
```

**Linux/macOS:**
```bash
export API_KEY=your-generated-key-here
chmod +x deploy.sh
./deploy.sh
```

The script will:
- ✅ Create Azure Container Registry
- ✅ Create Azure Container Apps  
- ✅ Create Application Insights
- ✅ Create Key Vault with your API key
- ✅ Build & push Docker image
- ✅ Deploy your server

### 4. Get Your Server URL

After deployment completes, you'll see:
```
Server is accessible at: https://ca-mcpdiag.region.azurecontainerapp.io
API Key: your-generated-key (save this securely)
```

### 5. Test Deployed Server

```bash
export SERVER_URL=https://ca-mcpdiag.region.azurecontainerapp.io
export API_KEY=your-generated-key
python test_client.py
```

---

## Use with Agents

### Copilot Studio

1. Create Custom Connector pointing to `https://your-server.azurecontainerapp.io`
2. Add API key to custom connector headers:
   ```
   Authorization: Bearer YOUR_API_KEY
   ```
3. Add connector to your agent
4. Call tools:
   - `POST /tools/delay_response` with `{"delay_seconds": 5}`
   - `POST /tools/large_payload` with `{"size_kb": 512, "pattern": "json"}`
  - `POST /tools/async_request` then `POST /tools/poll_status`
   - etc.

### M365 Agent Toolkit / Teams

1. Register MCP connection in your `agent.yaml`
2. Agents can directly call tools via the server

### Foundry

1. Add MCP server endpoint to your Foundry project
2. Agents can invoke diagnostic tools for testing
3. Monitor response patterns in Foundry traces

### Custom Agents

Use your agent framework's HTTP client to call:
```
POST /tools/combined_test
Authorization: Bearer YOUR_API_KEY
Content-Type: application/json

{
  "delay_seconds": 10,
  "size_kb": 256,
  "description": "Testing agent timeout handling"
}
```

---

## Available Tools

### `POST /tools/delay_response`
Test timeout handling
```json
{
  "delay_seconds": 5,
  "response_text": "Custom response (optional)"
}
```

### `POST /tools/large_payload`
Test response size limits
```json
{
  "size_kb": 512,
  "pattern": "json"  // or "narrative", "public_domain", "repeated", "tabular"
}
```

### `POST /tools/text_payload`
Test exact-length text payloads
```json
{
  "char_count": 50000,
  "pattern": "narrative",
  "include_content": true,
  "delay_seconds": 0
}
```

### `POST /tools/combined_test`
Realistic scenario (delay + payload)
```json
{
  "delay_seconds": 10,
  "size_kb": 256,
  "description": "My test scenario"
}
```

### `POST /tools/async_request`
Submit a long-running job and get a `job_id` immediately
```json
{
  "delay_seconds": 15,
  "char_count": 50000,
  "pattern": "narrative",
  "include_content": false,
  "description": "Long async payload test"
}
```

### `POST /tools/poll_status`
Poll for job completion status
```json
{
  "job_id": "<job-id-from-async_request>"
}
```

### `GET /tools/diagnostic_status`
Server health and request log
```
Authorization: Bearer YOUR_API_KEY
```

---

## Monitoring

### View Server Logs

```bash
az containerapp logs show \
  --resource-group rg-j3aibs-mcpdiagnostics \
  --name ca-mcpdiag \
  -f
```

### View in Application Insights

```bash
# Get Application Insights resource name
az resource list --resource-group rg-j3aibs-mcpdiagnostics \
  --query "[?type=='Microsoft.Insights/components'].name" -o tsv
```

Then query in Azure Portal > your Application Insights > Logs

---

## Example Test Scenarios

### Test Agent Timeout Threshold
```bash
curl -X POST https://your-server.azurecontainerapp.io/tools/delay_response \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"delay_seconds": 30}'
```

### Test Maximum Response Size
```bash
curl -X POST https://your-server.azurecontainerapp.io/tools/large_payload \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"size_kb": 5000, "pattern": "json"}'
```

### Stress Test with Multiple Concurrent Calls
```bash
# In 5 separate terminals:
for i in {1..5}; do
  curl -X POST https://your-server.azurecontainerapp.io/tools/combined_test \
    -H "Authorization: Bearer YOUR_API_KEY" \
    -H "Content-Type: application/json" \
    -d '{"delay_seconds": 5, "size_kb": 256}' &
done
wait
```

---

## Cleanup

Remove all Azure resources:

```bash
az group delete \
  --resource-group rg-j3aibs-mcpdiagnostics \
  --yes
```

---

## Project Structure

```
mcp-testing-server/
├── src/
│   └── server.py           # Main FastAPI server
├── infrastructure/
│   ├── main.bicep          # Azure deployment template
│   ├── main.parameters.bicep
│   └── README.md
├── Dockerfile              # Container image
├── requirements.txt        # Python dependencies
├── test_client.py          # Test suite
├── setup.sh / setup.bat    # Local setup
├── deploy.sh / deploy.bat  # Azure deployment
├── README.md               # Full documentation
└── Makefile               # Convenient commands
```

---

## Common Issues

### Server won't start locally
```bash
# Check Python version
python --version  # Should be 3.12+

# Check if port 8080 is in use
lsof -i :8080  # macOS/Linux
netstat -ano | findstr :8080  # Windows
```

### Can't deploy to Azure
```bash
# Check Azure CLI
az --version

# Login to Azure
az login

# Check subscription
az account show

# Set correct subscription if needed
az account set --subscription <subscription-id>
```

### Tests fail with 401 Unauthorized
```bash
# Verify API_KEY environment variable
echo $API_KEY

# Make sure API key matches between client and server
# Check .env file for local testing
cat .env | grep API_KEY
```

---

## Next Steps

1. ✅ Run `test_client.py` locally to verify everything works
2. ✅ Deploy to Azure using `deploy.sh` or `deploy.bat`
3. ✅ Test with Copilot Studio, M365 Agent Toolkit, or Foundry
4. ✅ Collect metrics on agent timeout/payload behavior
5. ✅ Adjust agent configurations based on findings

---

## Support

Check the full documentation:
- [README.md](README.md) - Complete API reference
- [infrastructure/README.md](infrastructure/README.md) - Azure deployment details

Good luck testing! 🚀
