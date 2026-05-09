#!/usr/bin/env python3
"""
MCP Diagnostic Server - Test agent response handling for timeouts and large payloads.
Runs as HTTP server using FastAPI for compatibility with all agent types.
"""

import asyncio
import json
import logging
import os
import random
import string
import time
from datetime import datetime
from typing import Any, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
import uvicorn

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
API_KEY = os.environ.get("API_KEY", "test-key-12345")
PORT = int(os.environ.get("PORT", 8080))

# Store request metadata for diagnostics
request_log: list[dict[str, Any]] = []


# Request/Response models
class DelayResponseRequest(BaseModel):
    delay_seconds: float
    response_text: Optional[str] = None


class LargePayloadRequest(BaseModel):
    size_kb: float
    pattern: str = "random"  # random, json, repeated


class StreamingResponseRequest(BaseModel):
    chunk_count: int
    total_size_kb: float
    chunk_delay_ms: int = 0


class CombinedTestRequest(BaseModel):
    delay_seconds: float
    size_kb: float
    description: Optional[str] = None


class ResponseMetadata(BaseModel):
    status: str
    timestamp: str
    request_id: Optional[str] = None


# Initialize FastAPI app
app = FastAPI(
    title="MCP Diagnostic Server",
    description="Test agent response handling, timeouts, and large payloads",
    version="1.0.0"
)


def _validate_api_key(authorization: Optional[str] = Header(None)) -> bool:
    """Validate API key from Authorization header."""
    if not authorization:
        return False
    
    # Support "Bearer <key>" format
    parts = authorization.split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1] == API_KEY
    
    # Also support raw key
    return authorization == API_KEY


def _generate_content(size_kb: float, pattern: str = "random") -> str:
    """Generate content of specified size in kilobytes."""
    target_bytes = int(size_kb * 1024)
    
    if pattern == "json":
        # Generate structured JSON content
        data = {
            "items": [
                {
                    "id": i,
                    "text": "".join(random.choices(string.ascii_letters, k=100)),
                    "timestamp": datetime.utcnow().isoformat(),
                }
                for i in range(max(1, target_bytes // 200))
            ]
        }
        content = json.dumps(data)
    elif pattern == "repeated":
        # Simple repeated text
        base_text = "The quick brown fox jumps over the lazy dog. "
        repetitions = target_bytes // len(base_text.encode()) + 1
        content = (base_text * repetitions)[:target_bytes]
    else:  # random
        content = "".join(random.choices(string.ascii_letters + string.digits, k=target_bytes))
    
    return content[:target_bytes]


def _log_request(tool_name: str, inputs: dict, result: dict) -> None:
    """Log request metadata for diagnostics."""
    log_entry = {
        "tool": tool_name,
        "inputs": inputs,
        "result_status": result.get("status"),
        "timestamp": datetime.utcnow().isoformat(),
    }
    request_log.append(log_entry)
    logger.info(f"Tool: {tool_name} | Status: {result.get('status')}")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/tools/delay_response")
async def delay_response(
    request: DelayResponseRequest,
    authorization: Optional[str] = Header(None)
):
    """Return a response after a specified delay."""
    if not _validate_api_key(authorization):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    
    start_time = time.time()
    await asyncio.sleep(request.delay_seconds)
    actual_delay = time.time() - start_time
    
    response_text = request.response_text or f"Response after {request.delay_seconds}s delay"
    
    result = {
        "status": "success",
        "tool": "delay_response",
        "requested_delay_seconds": request.delay_seconds,
        "actual_delay_seconds": round(actual_delay, 3),
        "content": response_text,
        "content_length": len(response_text),
        "timestamp": datetime.utcnow().isoformat(),
    }
    
    _log_request("delay_response", request.dict(), result)
    return result


@app.post("/tools/large_payload")
async def large_payload(
    request: LargePayloadRequest,
    authorization: Optional[str] = Header(None)
):
    """Generate and return a large response payload."""
    if not _validate_api_key(authorization):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    
    start_time = time.time()
    content = _generate_content(request.size_kb, request.pattern)
    generation_time = time.time() - start_time
    
    result = {
        "status": "success",
        "tool": "large_payload",
        "requested_size_kb": request.size_kb,
        "actual_size_kb": round(len(content) / 1024, 2),
        "generation_time_ms": round(generation_time * 1000, 2),
        "pattern": request.pattern,
        "content_sample": content[:100] + "..." if len(content) > 100 else content,
        "timestamp": datetime.utcnow().isoformat(),
    }
    
    _log_request("large_payload", request.dict(), result)
    return result


@app.post("/tools/streaming_response")
async def streaming_response(
    request: StreamingResponseRequest,
    authorization: Optional[str] = Header(None)
):
    """Send response in chunks with optional delays between them."""
    if not _validate_api_key(authorization):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    
    start_time = time.time()
    chunk_size = request.total_size_kb / request.chunk_count
    chunks = []
    
    for i in range(request.chunk_count):
        chunk = _generate_content(chunk_size, "random")
        chunks.append(chunk)
        if i < request.chunk_count - 1 and request.chunk_delay_ms > 0:
            await asyncio.sleep(request.chunk_delay_ms / 1000)
    
    total_time = time.time() - start_time
    full_content = "".join(chunks)
    
    result = {
        "status": "success",
        "tool": "streaming_response",
        "chunk_count": request.chunk_count,
        "chunk_delay_ms": request.chunk_delay_ms,
        "requested_total_size_kb": request.total_size_kb,
        "actual_total_size_kb": round(len(full_content) / 1024, 2),
        "total_time_seconds": round(total_time, 3),
        "timestamp": datetime.utcnow().isoformat(),
    }
    
    _log_request("streaming_response", request.dict(), result)
    return result


@app.post("/tools/combined_test")
async def combined_test(
    request: CombinedTestRequest,
    authorization: Optional[str] = Header(None)
):
    """Test with both delay and large payload."""
    if not _validate_api_key(authorization):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    
    start_time = time.time()
    
    # Initial delay
    await asyncio.sleep(request.delay_seconds)
    delay_done = time.time() - start_time
    
    # Generate payload
    content = _generate_content(request.size_kb, "json")
    total_time = time.time() - start_time
    
    result = {
        "status": "success",
        "tool": "combined_test",
        "test_description": request.description or "Combined delay and payload test",
        "requested_delay_seconds": request.delay_seconds,
        "actual_delay_seconds": round(delay_done, 3),
        "requested_size_kb": request.size_kb,
        "actual_size_kb": round(len(content) / 1024, 2),
        "total_time_seconds": round(total_time, 3),
        "timestamp": datetime.utcnow().isoformat(),
    }
    
    _log_request("combined_test", request.dict(), result)
    return result


@app.get("/tools/diagnostic_status")
async def diagnostic_status(authorization: Optional[str] = Header(None)):
    """Get server health and request statistics."""
    if not _validate_api_key(authorization):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    
    result = {
        "status": "healthy",
        "tool": "diagnostic_status",
        "server_version": "1.0.0",
        "total_requests": len(request_log),
        "recent_requests": request_log[-10:],
        "timestamp": datetime.utcnow().isoformat(),
    }
    
    return result


@app.get("/")
async def root():
    """Root endpoint with server information."""
    return {
        "name": "MCP Diagnostic Server",
        "version": "1.0.0",
        "status": "running",
        "endpoints": {
            "health": "/health",
            "tools": {
                "delay_response": "POST /tools/delay_response",
                "large_payload": "POST /tools/large_payload",
                "streaming_response": "POST /tools/streaming_response",
                "combined_test": "POST /tools/combined_test",
                "diagnostic_status": "GET /tools/diagnostic_status"
            }
        },
        "authentication": "Bearer token in Authorization header"
    }


@app.get("/docs")
async def api_docs():
    """API documentation."""
    return {
        "title": "MCP Diagnostic Server API",
        "description": "Test agent response handling with configurable delays and payloads",
        "version": "1.0.0",
        "tools": [
            {
                "name": "delay_response",
                "description": "Return after specified delay",
                "method": "POST",
                "endpoint": "/tools/delay_response",
                "parameters": {
                    "delay_seconds": "0-300",
                    "response_text": "optional"
                }
            },
            {
                "name": "large_payload",
                "description": "Generate large response",
                "method": "POST",
                "endpoint": "/tools/large_payload",
                "parameters": {
                    "size_kb": "1-10000",
                    "pattern": "random|json|repeated"
                }
            },
            {
                "name": "streaming_response",
                "description": "Response in chunks",
                "method": "POST",
                "endpoint": "/tools/streaming_response",
                "parameters": {
                    "chunk_count": "1-100",
                    "total_size_kb": "1-10000",
                    "chunk_delay_ms": "optional"
                }
            },
            {
                "name": "combined_test",
                "description": "Delay + payload test",
                "method": "POST",
                "endpoint": "/tools/combined_test",
                "parameters": {
                    "delay_seconds": "0-300",
                    "size_kb": "1-10000",
                    "description": "optional"
                }
            },
            {
                "name": "diagnostic_status",
                "description": "Server health & stats",
                "method": "GET",
                "endpoint": "/tools/diagnostic_status"
            }
        ]
    }


async def main():
    """Start the server."""
    logger.info("=" * 60)
    logger.info("MCP Diagnostic Server Starting")
    logger.info(f"API Key: {API_KEY[:10]}...")
    logger.info(f"Port: {PORT}")
    logger.info("=" * 60)
    
    config = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=PORT,
        log_level="info"
    )
    server = uvicorn.Server(config)
    await server.serve()


if __name__ == "__main__":
    asyncio.run(main())

