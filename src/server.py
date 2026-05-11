#!/usr/bin/env python3
"""
MCP Diagnostic Server - Test agent response handling for timeouts and large payloads.
Runs as HTTP server using FastAPI for compatibility with all agent types.
"""

import asyncio
import json
import logging
import os
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import Body, FastAPI, Header, HTTPException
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

# In-memory async job store
JOB_TTL_SECONDS = 600  # Jobs expire 10 minutes after completion
job_store: dict[str, dict[str, Any]] = {}

MCP_PROTOCOL_VERSION = "2024-11-05"

FALLBACK_READABLE_CORPUS = (
    "War and Peace public-domain corpus fallback. "
    "If the external text asset is unavailable, the server uses this shorter readable fallback. "
    "Deployments should normally load the full Project Gutenberg text from data/war_and_peace.txt."
)


def _load_long_readable_corpus() -> str:
    """Load the public-domain corpus from disk and trim Gutenberg boilerplate."""
    corpus_path = Path(__file__).resolve().parents[1] / "data" / "war_and_peace.txt"

    try:
        raw_text = corpus_path.read_text(encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not read corpus file %s: %s", corpus_path, exc)
        return FALLBACK_READABLE_CORPUS

    start_marker = "*** START OF THE PROJECT GUTENBERG EBOOK WAR AND PEACE ***"
    end_marker = "*** END OF THE PROJECT GUTENBERG EBOOK WAR AND PEACE ***"

    start_index = raw_text.find(start_marker)
    if start_index != -1:
        raw_text = raw_text[start_index + len(start_marker):]

    end_index = raw_text.find(end_marker)
    if end_index != -1:
        raw_text = raw_text[:end_index]

    cleaned = raw_text.strip()
    return cleaned or FALLBACK_READABLE_CORPUS


LONG_READABLE_CORPUS = _load_long_readable_corpus()


def _get_default_chapter_excerpt() -> str:
    """Return the first 3 readable paragraphs from Chapter I."""
    text = LONG_READABLE_CORPUS

    # Locate the narrative Chapter I heading (skip table-of-contents headings).
    chapter_1 = -1
    search_start = 0
    while True:
        candidate = text.find("CHAPTER I", search_start)
        if candidate == -1:
            break

        next_chapter_2 = text.find("CHAPTER II", candidate + len("CHAPTER I"))
        if next_chapter_2 == -1 or (next_chapter_2 - candidate) > 1000:
            chapter_1 = candidate
            break

        search_start = candidate + len("CHAPTER I")

    chapter_2 = text.find("CHAPTER II", chapter_1 + len("CHAPTER I")) if chapter_1 != -1 else -1

    chapter_text = ""
    if chapter_1 != -1 and chapter_2 != -1 and chapter_2 > chapter_1:
        chapter_text = text[chapter_1:chapter_2].strip()
    elif chapter_1 != -1:
        chapter_text = text[chapter_1:].strip()
    else:
        chapter_text = text

    paragraphs = [p.strip() for p in chapter_text.split("\n\n") if p.strip()]
    readable_paragraphs = [p for p in paragraphs if len(p) > 60 and any(c.isalpha() for c in p)]

    if len(readable_paragraphs) >= 3:
        return "\n\n".join(readable_paragraphs[:3])

    if readable_paragraphs:
        return "\n\n".join(readable_paragraphs)

    # Fallback: return a short stable readable slice.
    fallback_len = min(2500, len(text))
    return text[:fallback_len].strip()


DEFAULT_DELAY_RESPONSE_TEXT = _get_default_chapter_excerpt()


# Request/Response models
class DelayResponseRequest(BaseModel):
    delay_seconds: float
    response_text: Optional[str] = None


class LargePayloadRequest(BaseModel):
    size_kb: float
    pattern: str = "narrative"  # narrative, public_domain, json, repeated, tabular (random aliases to narrative)
    include_content: bool = False
    delay_seconds: float = 0.0


class CombinedTestRequest(BaseModel):
    delay_seconds: float
    size_kb: float
    description: Optional[str] = None


class TextPayloadRequest(BaseModel):
    char_count: int
    pattern: str = "narrative"  # narrative, public_domain, json, repeated, tabular (random aliases to narrative)
    include_content: bool = True
    delay_seconds: float = 0.0


class AsyncRequestRequest(BaseModel):
    delay_seconds: float
    char_count: Optional[int] = None
    pattern: str = "narrative"
    include_content: bool = False
    description: Optional[str] = None


class PollStatusRequest(BaseModel):
    job_id: str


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

    # Safety policy: never emit gibberish text. Treat random as narrative.
    if pattern == "random":
        pattern = "narrative"
    
    if pattern in {"narrative", "public_domain"}:
        # Use one long readable corpus and only wrap after the full text is exhausted.
        if target_bytes <= len(LONG_READABLE_CORPUS):
            content = LONG_READABLE_CORPUS[:target_bytes]
        else:
            repetitions = target_bytes // len(LONG_READABLE_CORPUS) + 1
            content = (LONG_READABLE_CORPUS + "\n\n") * repetitions
            content = content[:target_bytes]
    elif pattern == "json":
        # Generate structured JSON content with meaningful, readable language.
        source = LONG_READABLE_CORPUS
        item_count = max(1, target_bytes // 320)
        snippet_len = 180
        data = {
            "report": "Long-form readable corpus packaged as JSON records",
            "items": [
                {
                    "id": i,
                    "text": source[(i * snippet_len) % len(source):((i * snippet_len) % len(source)) + snippet_len],
                    "timestamp": datetime.utcnow().isoformat(),
                }
                for i in range(item_count)
            ],
        }
        content = json.dumps(data)
    elif pattern == "repeated":
        # Simple repeated text
        base_text = "The quick brown fox jumps over the lazy dog. "
        repetitions = target_bytes // len(base_text.encode()) + 1
        content = (base_text * repetitions)[:target_bytes]
    elif pattern == "tabular":
        # CSV-like table for structured reasoning and extraction tasks.
        header = "date,region,service,requests,error_rate,p95_ms,cpu_pct,notes\n"
        rows = []
        regions = ["eastus", "westus", "centralus", "uksouth"]
        services = ["checkout", "catalog", "payments", "inventory"]
        notes = [
            "normal traffic",
            "cache warming",
            "incident mitigation active",
            "database failover rehearsal",
            "feature-flag rollout",
        ]
        i = 0
        while len((header + "".join(rows)).encode("utf-8")) < target_bytes + 200:
            day = 1 + (i % 28)
            region = regions[i % len(regions)]
            service = services[i % len(services)]
            requests = 18000 + (i * 137) % 9000
            error_rate = round(0.2 + ((i * 7) % 45) / 10, 2)
            p95_ms = 220 + (i * 19) % 1600
            cpu_pct = 35 + (i * 3) % 55
            note = notes[i % len(notes)]
            rows.append(
                f"2026-05-{day:02d},{region},{service},{requests},{error_rate},{p95_ms},{cpu_pct},{note}\n"
            )
            i += 1

        content = (header + "".join(rows))[:target_bytes]
    else:
        # Fallback to narrative to avoid nonsensical output.
        return _generate_content(size_kb, "narrative")
    
    return content[:target_bytes]


async def _run_async_job(
    job_id: str,
    delay_seconds: float,
    char_count: Optional[int],
    pattern: str,
    include_content: bool,
) -> None:
    """Background task: runs the async job and writes the result into job_store."""
    try:
        start_time = time.time()
        await asyncio.sleep(delay_seconds)
        actual_delay = time.time() - start_time

        result: dict[str, Any] = {
            "status": "success",
            "job_id": job_id,
            "actual_delay_seconds": round(actual_delay, 3),
            "completed_at": datetime.utcnow().isoformat(),
        }

        if char_count is not None:
            estimated_kb = max(1.0, char_count / 1024)
            generated = _generate_content(estimated_kb, pattern)
            content = generated[:char_count]
            if len(content) < char_count:
                content += "x" * (char_count - len(content))
            result["requested_char_count"] = char_count
            result["actual_char_count"] = len(content)
            result["actual_byte_count"] = len(content.encode("utf-8"))
            result["pattern"] = pattern
            result["content_sample"] = content[:100] + "..." if len(content) > 100 else content
            if include_content:
                result["content"] = content

        job_store[job_id]["status"] = "completed"
        job_store[job_id]["result"] = result
        job_store[job_id]["completed_at"] = result["completed_at"]
    except Exception as exc:
        job_store[job_id]["status"] = "failed"
        job_store[job_id]["error"] = str(exc)
        job_store[job_id]["completed_at"] = datetime.utcnow().isoformat()


def _log_request(tool_name: str, inputs: dict, result: dict) -> None:
    """Log request metadata for diagnostics."""
    log_entry = {
        "tool": tool_name,
        "inputs": inputs,
        "result_status": result.get("status"),
        "timestamp": datetime.utcnow().isoformat(),
    }
    request_log.append(log_entry)
    logger.info("Tool: %s | Status: %s", tool_name, result.get("status"))


def _jsonrpc_success(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    """Create a JSON-RPC success response envelope."""
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": result,
    }


def _jsonrpc_error(request_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    """Create a JSON-RPC error response envelope."""
    error: dict[str, Any] = {
        "code": code,
        "message": message,
    }
    if data is not None:
        error["data"] = data

    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": error,
    }


def _mcp_tools() -> list[dict[str, Any]]:
    """Return MCP tool metadata for tools/list."""
    return [
        {
            "name": "delay_response",
            "description": "Return a response after a specified delay.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "delay_seconds": {"type": "number", "minimum": 0, "maximum": 300},
                    "response_text": {"type": "string"},
                },
                "required": ["delay_seconds"],
                "additionalProperties": False,
            },
        },
        {
            "name": "large_payload",
            "description": "Generate and return a large response payload.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "size_kb": {"type": "number", "minimum": 1, "maximum": 10000},
                    "pattern": {
                        "type": "string",
                        "enum": ["random", "narrative", "public_domain", "json", "repeated", "tabular"],
                    },
                    "include_content": {"type": "boolean"},
                    "delay_seconds": {"type": "number", "minimum": 0, "maximum": 300},
                },
                "required": ["size_kb"],
                "additionalProperties": False,
            },
        },
        {
            "name": "text_payload",
            "description": "Return text payload with exact requested character count.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "char_count": {"type": "integer", "minimum": 1},
                    "pattern": {
                        "type": "string",
                        "enum": ["random", "narrative", "public_domain", "json", "repeated", "tabular"],
                    },
                    "include_content": {"type": "boolean"},
                    "delay_seconds": {"type": "number", "minimum": 0, "maximum": 300},
                },
                "required": ["char_count"],
                "additionalProperties": False,
            },
        },
        {
            "name": "combined_test",
            "description": "Test with both delay and large payload.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "delay_seconds": {"type": "number", "minimum": 0, "maximum": 300},
                    "size_kb": {"type": "number", "minimum": 1, "maximum": 10000},
                    "description": {"type": "string"},
                },
                "required": ["delay_seconds", "size_kb"],
                "additionalProperties": False,
            },
        },
        {
            "name": "diagnostic_status",
            "description": "Get server health and recent request statistics.",
            "inputSchema": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
        {
            "name": "async_request",
            "description": "Submit a long-running job (delay + optional payload) and receive a job_id immediately. Use poll_status to check completion.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "delay_seconds": {"type": "number", "minimum": 0, "maximum": 300},
                    "char_count": {"type": "integer", "minimum": 1},
                    "pattern": {
                        "type": "string",
                        "enum": ["narrative", "public_domain", "json", "repeated", "tabular"],
                    },
                    "include_content": {"type": "boolean"},
                    "description": {"type": "string"},
                },
                "required": ["delay_seconds"],
                "additionalProperties": False,
            },
        },
        {
            "name": "poll_status",
            "description": "Check the status of an async job submitted via async_request. Returns pending (with elapsed/remaining time) or completed (with full result).",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string"},
                },
                "required": ["job_id"],
                "additionalProperties": False,
            },
        },
    ]


def _mcp_content(result: dict[str, Any], is_error: bool = False) -> dict[str, Any]:
    """Wrap tool output in MCP tool result format."""
    text = json.dumps(result, ensure_ascii=False)
    return {
        "content": [{"type": "text", "text": text}],
        "structuredContent": result,
        "isError": is_error,
    }


async def _run_tool(tool_name: str, arguments: dict[str, Any], authorization: Optional[str]) -> dict[str, Any]:
    """Execute an MCP tool call by delegating to existing tool handlers."""
    if tool_name == "delay_response":
        request = DelayResponseRequest(**arguments)
        return await delay_response(request, authorization)
    if tool_name == "large_payload":
        request = LargePayloadRequest(**arguments)
        return await large_payload(request, authorization)
    if tool_name == "text_payload":
        request = TextPayloadRequest(**arguments)
        return await text_payload(request, authorization)
    if tool_name == "combined_test":
        request = CombinedTestRequest(**arguments)
        return await combined_test(request, authorization)
    if tool_name == "diagnostic_status":
        return await diagnostic_status(authorization)
    if tool_name == "async_request":
        request = AsyncRequestRequest(**arguments)
        return await async_request(request, authorization)
    if tool_name == "poll_status":
        request = PollStatusRequest(**arguments)
        return await poll_status(request, authorization)

    raise ValueError(f"Unknown tool: {tool_name}")


async def _handle_mcp_message(payload: dict[str, Any], authorization: Optional[str]) -> Optional[dict[str, Any]]:
    """Handle a single JSON-RPC MCP message."""
    if payload.get("jsonrpc") != "2.0":
        return _jsonrpc_error(payload.get("id"), -32600, "Invalid Request", "jsonrpc must be '2.0'")

    request_id = payload.get("id")
    method = payload.get("method")
    params = payload.get("params") or {}

    if not method or not isinstance(method, str):
        return _jsonrpc_error(request_id, -32600, "Invalid Request", "method is required")

    # Notification (no id) should not return a response envelope.
    is_notification = request_id is None

    try:
        if method == "initialize":
            requested_version = params.get("protocolVersion")
            protocol_version = requested_version if isinstance(requested_version, str) else MCP_PROTOCOL_VERSION
            result = {
                "protocolVersion": protocol_version,
                "capabilities": {
                    "tools": {"listChanged": False},
                },
                "serverInfo": {
                    "name": "mcp-diagnostic-server",
                    "version": "1.0.0",
                },
            }
            return None if is_notification else _jsonrpc_success(request_id, result)

        if method == "notifications/initialized":
            return None

        if method == "tools/list":
            if not _validate_api_key(authorization):
                return None if is_notification else _jsonrpc_error(request_id, -32001, "Unauthorized")

            result = {"tools": _mcp_tools()}
            return None if is_notification else _jsonrpc_success(request_id, result)

        if method == "tools/call":
            if not _validate_api_key(authorization):
                return None if is_notification else _jsonrpc_error(request_id, -32001, "Unauthorized")

            tool_name = params.get("name")
            arguments = params.get("arguments") or {}

            if not isinstance(tool_name, str) or not tool_name:
                return None if is_notification else _jsonrpc_error(request_id, -32602, "Invalid params", "name is required")
            if not isinstance(arguments, dict):
                return None if is_notification else _jsonrpc_error(request_id, -32602, "Invalid params", "arguments must be an object")

            try:
                tool_result = await _run_tool(tool_name, arguments, authorization)
                result = _mcp_content(tool_result, is_error=False)
            except HTTPException as exc:
                result = _mcp_content({"status": "error", "detail": exc.detail, "code": exc.status_code}, is_error=True)
            except Exception as exc:
                result = _mcp_content({"status": "error", "detail": str(exc)}, is_error=True)

            return None if is_notification else _jsonrpc_success(request_id, result)

        return None if is_notification else _jsonrpc_error(request_id, -32601, "Method not found", method)
    except Exception as exc:
        return None if is_notification else _jsonrpc_error(request_id, -32603, "Internal error", str(exc))


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/mcp")
async def mcp_endpoint(payload: Any = Body(...), authorization: Optional[str] = Header(None)):
    """MCP JSON-RPC endpoint (single and batch requests)."""
    if isinstance(payload, list):
        if not payload:
            return _jsonrpc_error(None, -32600, "Invalid Request", "Batch requests cannot be empty")

        responses: list[dict[str, Any]] = []
        for message in payload:
            if not isinstance(message, dict):
                responses.append(_jsonrpc_error(None, -32600, "Invalid Request"))
                continue

            response = await _handle_mcp_message(message, authorization)
            if response is not None:
                responses.append(response)

        return responses

    if not isinstance(payload, dict):
        return _jsonrpc_error(None, -32600, "Invalid Request")

    response = await _handle_mcp_message(payload, authorization)
    # For notifications, return an empty object to keep HTTP transport simple.
    return response if response is not None else {}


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
    
    response_text = request.response_text or DEFAULT_DELAY_RESPONSE_TEXT
    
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
    
    if request.delay_seconds > 0:
        await asyncio.sleep(request.delay_seconds)

    start_time = time.time()
    content = _generate_content(request.size_kb, request.pattern)
    generation_time = time.time() - start_time
    
    result = {
        "status": "success",
        "tool": "large_payload",
        "requested_size_kb": request.size_kb,
        "actual_size_kb": round(len(content) / 1024, 2),
        "actual_char_count": len(content),
        "actual_byte_count": len(content.encode("utf-8")),
        "generation_time_ms": round(generation_time * 1000, 2),
        "delay_seconds": request.delay_seconds,
        "pattern": request.pattern,
        "content_sample": content[:100] + "..." if len(content) > 100 else content,
        "timestamp": datetime.utcnow().isoformat(),
    }

    if request.include_content:
        result["content"] = content
    
    _log_request("large_payload", request.dict(), result)
    return result


@app.post("/tools/text_payload")
async def text_payload(
    request: TextPayloadRequest,
    authorization: Optional[str] = Header(None)
):
    """Return text payload with exact requested character count and optional delay."""
    if not _validate_api_key(authorization):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")

    if request.char_count < 1:
        raise HTTPException(status_code=400, detail="char_count must be >= 1")

    if request.delay_seconds > 0:
        await asyncio.sleep(request.delay_seconds)

    # Generate at least requested size, then trim to exact char count.
    estimated_kb = max(1.0, request.char_count / 1024)
    generated = _generate_content(estimated_kb, request.pattern)
    content = generated[:request.char_count]

    # Ensure exact length even if generated content is unexpectedly short.
    if len(content) < request.char_count:
        pad = request.char_count - len(content)
        content += "x" * pad

    result = {
        "status": "success",
        "tool": "text_payload",
        "requested_char_count": request.char_count,
        "actual_char_count": len(content),
        "actual_byte_count": len(content.encode("utf-8")),
        "delay_seconds": request.delay_seconds,
        "pattern": request.pattern,
        "content_sample": content[:100] + "..." if len(content) > 100 else content,
        "timestamp": datetime.utcnow().isoformat(),
    }

    if request.include_content:
        result["content"] = content

    _log_request("text_payload", request.dict(), result)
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


@app.post("/tools/async_request")
async def async_request(
    request: AsyncRequestRequest,
    authorization: Optional[str] = Header(None),
):
    """Submit an async job and return a job_id immediately without waiting."""
    if not _validate_api_key(authorization):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")

    job_id = str(uuid.uuid4())
    submitted_at = datetime.utcnow()
    estimated_completion_ts = submitted_at.timestamp() + request.delay_seconds
    expires_ts = estimated_completion_ts + JOB_TTL_SECONDS

    job_store[job_id] = {
        "job_id": job_id,
        "status": "pending",
        "submitted_at": submitted_at.isoformat(),
        "estimated_completion": datetime.utcfromtimestamp(estimated_completion_ts).isoformat(),
        "expires_at": datetime.utcfromtimestamp(expires_ts).isoformat(),
        "delay_seconds": request.delay_seconds,
        "char_count": request.char_count,
        "pattern": request.pattern,
        "include_content": request.include_content,
        "description": request.description,
        "result": None,
        "error": None,
        "completed_at": None,
    }

    asyncio.create_task(
        _run_async_job(job_id, request.delay_seconds, request.char_count, request.pattern, request.include_content)
    )

    result = {
        "status": "accepted",
        "tool": "async_request",
        "job_id": job_id,
        "submitted_at": submitted_at.isoformat(),
        "estimated_completion": datetime.utcfromtimestamp(estimated_completion_ts).isoformat(),
        "delay_seconds": request.delay_seconds,
        "description": request.description or "Async job submitted",
        "poll_endpoint": "/tools/poll_status",
        "poll_body": {"job_id": job_id},
    }

    _log_request("async_request", request.dict(), result)
    return result


@app.post("/tools/poll_status")
async def poll_status(
    request: PollStatusRequest,
    authorization: Optional[str] = Header(None),
):
    """Poll the status of a previously submitted async job."""
    if not _validate_api_key(authorization):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")

    job = job_store.get(request.job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job not found: {request.job_id}")

    now = datetime.utcnow()

    # Expire stalled pending jobs whose TTL has passed
    if job["status"] == "pending":
        expires_at = datetime.fromisoformat(job["expires_at"])
        if now > expires_at:
            job["status"] = "expired"
            job["completed_at"] = now.isoformat()

    response: dict[str, Any] = {
        "tool": "poll_status",
        "job_id": request.job_id,
        "status": job["status"],
        "submitted_at": job["submitted_at"],
        "estimated_completion": job["estimated_completion"],
        "delay_seconds": job["delay_seconds"],
        "timestamp": now.isoformat(),
    }

    if job["status"] == "pending":
        elapsed = (now - datetime.fromisoformat(job["submitted_at"])).total_seconds()
        remaining = max(0.0, job["delay_seconds"] - elapsed)
        response["elapsed_seconds"] = round(elapsed, 1)
        response["estimated_remaining_seconds"] = round(remaining, 1)

    if job["status"] == "completed":
        response["completed_at"] = job["completed_at"]
        response["result"] = job["result"]

    if job["status"] in ("failed", "expired"):
        response["completed_at"] = job.get("completed_at")
        if job.get("error"):
            response["error"] = job["error"]

    _log_request("poll_status", {"job_id": request.job_id}, response)
    return response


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
                "text_payload": "POST /tools/text_payload",
                "combined_test": "POST /tools/combined_test",
                "async_request": "POST /tools/async_request",
                "poll_status": "POST /tools/poll_status",
                "diagnostic_status": "GET /tools/diagnostic_status"
            },
            "mcp": "POST /mcp"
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
                    "pattern": "narrative|public_domain|json|repeated|tabular (random aliases to narrative)",
                    "include_content": "optional, default false",
                    "delay_seconds": "optional, default 0"
                }
            },
            {
                "name": "text_payload",
                "description": "Generate exact character-length text response",
                "method": "POST",
                "endpoint": "/tools/text_payload",
                "parameters": {
                    "char_count": "1-10000000",
                    "pattern": "narrative|public_domain|json|repeated|tabular (random aliases to narrative)",
                    "include_content": "optional, default true",
                    "delay_seconds": "optional, default 0"
                }
            },
            {
                "name": "async_request",
                "description": "Submit async job, returns job_id immediately",
                "method": "POST",
                "endpoint": "/tools/async_request",
                "parameters": {
                    "delay_seconds": "0-300",
                    "char_count": "optional, exact character count for payload",
                    "pattern": "optional, narrative|json|tabular|repeated",
                    "include_content": "optional, default false",
                    "description": "optional"
                }
            },
            {
                "name": "poll_status",
                "description": "Check status of an async job",
                "method": "POST",
                "endpoint": "/tools/poll_status",
                "parameters": {
                    "job_id": "UUID returned by async_request"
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
    logger.info("API Key: %s...", API_KEY[:10])
    logger.info("Port: %s", PORT)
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

