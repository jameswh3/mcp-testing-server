# MCP Diagnostic Server

A self-contained Model Context Protocol (MCP) server for testing agent response handling, timeouts, and payload sizes.

## Overview

This server provides diagnostic tools to test how different AI agents (Copilot Studio, M365 Agent Toolkit, Foundry, custom agents) handle:

- **Response delays** - Test timeout thresholds
- **Large payloads** - Test response size limits
- **Streaming responses** - Test incremental data handling
- **Combined scenarios** - Real-world stress tests

## Features

- 🔑 API Key authentication (Bearer token)
- 📊 Request logging and diagnostics
- 🚀 Containerized for Azure deployment
- 🧪 5 diagnostic tools
- ⏱️ Configurable delays (0-300 seconds)
- 📦 Configurable payload sizes (1-10000 KB)

## Tools Available

### 1. `delay_response`
Return a response after a specified delay.

**Parameters:**
- `delay_seconds` (number, 0-300): How long to wait before responding
- `response_text` (string, optional): Custom response content

### 2. `large_payload`
Generate and return a large response payload.

**Parameters:**
- `size_kb` (number, 1-10000): Size in kilobytes
- `pattern` (enum): `random`, `json`, or `repeated`

### 3. `streaming_response`
Send response in chunks with optional delays between chunks.

**Parameters:**
- `chunk_count` (integer, 1-100): Number of chunks
- `total_size_kb` (number, 1-10000): Total response size
- `chunk_delay_ms` (integer, optional): Delay between chunks

### 4. `combined_test`
Test with both delay and large payload (realistic scenario).

**Parameters:**
- `delay_seconds` (number): Initial delay
- `size_kb` (number): Response size
- `description` (string, optional): Test description

### 5. `diagnostic_status`
Get server health and recent request statistics.

**Parameters:** None

## Local Development

### Prerequisites
- Python 3.12+
- pip

### Setup

```bash
# Clone and navigate to project
cd mcp-testing-server

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Set API key
export API_KEY=your-test-key
# or on Windows:
set API_KEY=your-test-key

# Run server
python src/server.py
```

## Docker & Azure Deployment

### Build Docker Image

```bash
docker build -t mcp-diagnostic-server .
```

### Deploy to Azure Container Apps

See [infrastructure/README.md](infrastructure/README.md) for detailed deployment steps.

## API Key Authentication

All requests must include a valid API key in the Authorization header:

```
Authorization: Bearer YOUR_API_KEY
```

The server validates the key against the `API_KEY` environment variable.

## Testing with Agents

### Copilot Studio
- Create a custom connector pointing to your server URL
- Add API key to custom connector headers
- Test tool calls from your agent

### M365 Agent Toolkit
- Configure MCP connection in your Teams agent
- Provide server URL and API key
- Agent can call tools directly

### Foundry
- Register MCP server in Foundry configuration
- Agents will have access to diagnostic tools
- Monitor response patterns in Foundry traces

### Custom Agents
- Use your agent framework's MCP client
- Point to server URL
- Include API key in headers

## Example Requests

### Test a 5-second delay:
```json
{
  "tool": "delay_response",
  "arguments": {
    "delay_seconds": 5,
    "response_text": "Testing 5 second timeout"
  }
}
```

### Test a 1MB payload:
```json
{
  "tool": "large_payload",
  "arguments": {
    "size_kb": 1024,
    "pattern": "json"
  }
}
```

### Realistic combined test:
```json
{
  "tool": "combined_test",
  "arguments": {
    "delay_seconds": 10,
    "size_kb": 512,
    "description": "10-second delay with 512KB JSON response"
  }
}
```

## Architecture

```
Agent (Copilot, M365, Foundry, Custom)
           |
           v
   HTTPS + API Key
           |
           v
[MCP Diagnostic Server]
    - Tool routing
    - Delay simulation
    - Payload generation
    - Request logging
           |
           v
   Response with diagnostics metadata
```

## Deployment

### Resource Group
`rg-j3aibs-mcpdiagnostics`

### Services
- Azure Container Apps - Server hosting
- Azure Container Registry - Image storage
- Azure Key Vault - API key storage
- Application Insights - Logging & monitoring

## Monitoring

- Server logs to Application Insights
- Request statistics available via `diagnostic_status` tool
- Recent request log stored in memory (last 10 requests)

## Next Steps

1. ✅ Deploy to Azure Container Apps
2. ✅ Generate API key in Key Vault
3. ✅ Test with Copilot Studio
4. ✅ Test with M365 Agent Toolkit
5. ✅ Test with Foundry agents
6. ✅ Collect metrics and adjust timeout thresholds

## License

Internal use only.
