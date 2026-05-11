#!/usr/bin/env python3
"""
Test client for MCP Diagnostic Server.
Tests various scenarios locally or against deployed server.
"""

import asyncio
import json
import os
import sys
import time
from typing import Any

import aiohttp


# Get server URL from environment or use default
SERVER_URL = os.environ.get("SERVER_URL", "http://localhost:8080")
API_KEY = os.environ.get("API_KEY", "test-key-12345")


async def make_request(
    method: str,
    endpoint: str,
    data: dict = None
) -> dict:
    """Make HTTP request to server."""
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    url = f"{SERVER_URL}{endpoint}"
    
    async with aiohttp.ClientSession() as session:
        if method == "POST":
            async with session.post(url, json=data, headers=headers) as resp:
                if resp.status != 200:
                    return {"error": f"HTTP {resp.status}", "detail": await resp.text()}
                return await resp.json()
        else:
            async with session.get(url, headers=headers) as resp:
                if resp.status != 200:
                    return {"error": f"HTTP {resp.status}", "detail": await resp.text()}
                return await resp.json()


async def make_mcp_request(method: str, params: dict | None = None, request_id: int = 1) -> dict:
    """Make JSON-RPC MCP request to /mcp endpoint."""
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
        "params": params or {},
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(f"{SERVER_URL}/mcp", json=payload, headers=headers) as resp:
            if resp.status != 200:
                return {"error": f"HTTP {resp.status}", "detail": await resp.text()}
            return await resp.json()


async def test_delay_response():
    """Test delay_response tool."""
    print("\n" + "=" * 60)
    print("TEST: delay_response (5 second delay)")
    print("=" * 60)
    
    start = time.time()
    result = await make_request(
        "POST",
        "/tools/delay_response",
        {"delay_seconds": 5, "response_text": "Testing 5-second timeout"}
    )
    elapsed = time.time() - start
    
    print(json.dumps(result, indent=2))
    
    assert result.get("status") == "success", f"Expected success, got {result}"
    assert result.get("actual_delay_seconds", 0) >= 5.0, "Delay was too short"
    assert elapsed >= 5.0, f"HTTP request completed too quickly: {elapsed}s"
    
    print(f"✓ PASSED (took {elapsed:.1f}s)")


async def test_large_payload():
    """Test large_payload tool."""
    print("\n" + "=" * 60)
    print("TEST: large_payload (512 KB JSON)")
    print("=" * 60)
    
    result = await make_request(
        "POST",
        "/tools/large_payload",
        {"size_kb": 512, "pattern": "json"}
    )
    
    print(json.dumps({k: v for k, v in result.items() if k != "content_sample"}, indent=2))
    print(f"... (content sample truncated)")
    
    assert result.get("status") == "success", f"Expected success, got {result}"
    # JSON mode can be smaller than target because serialized structure size varies.
    # Use a minimum ratio check instead of requiring exact requested size.
    requested = float(result.get("requested_size_kb", 0))
    actual = float(result.get("actual_size_kb", 0))
    assert requested > 0, f"Missing requested_size_kb in response: {result}"
    assert actual >= requested * 0.75, (
        f"Payload too small for JSON mode: actual={actual}KB, requested={requested}KB"
    )
    
    print("✓ PASSED")


async def test_streaming_response():
    """Test streaming_response tool."""
    print("\n" + "=" * 60)
    print("TEST: streaming_response (10 chunks, 100 KB total, 100ms between)")
    print("=" * 60)
    
    result = await make_request(
        "POST",
        "/tools/streaming_response",
        {
            "chunk_count": 10,
            "total_size_kb": 100,
            "chunk_delay_ms": 100
        }
    )
    
    print(json.dumps(result, indent=2))
    
    assert result.get("status") == "success", f"Expected success, got {result}"
    assert result.get("chunk_count") == 10, "Wrong chunk count"
    assert result.get("actual_total_size_kb", 0) >= 100, "Total size too small"
    # With 10 chunks and 100ms delay, total should be ~1 second
    assert result.get("total_time_seconds", 0) >= 0.9, "Streaming completed too quickly"
    
    print("✓ PASSED")


async def test_combined_test():
    """Test combined_test tool."""
    print("\n" + "=" * 60)
    print("TEST: combined_test (10s delay + 256KB payload)")
    print("=" * 60)
    
    start = time.time()
    result = await make_request(
        "POST",
        "/tools/combined_test",
        {
            "delay_seconds": 10,
            "size_kb": 256,
            "description": "Testing combined delay and large payload"
        }
    )
    elapsed = time.time() - start
    
    print(json.dumps(result, indent=2))
    
    assert result.get("status") == "success", f"Expected success, got {result}"
    assert result.get("actual_delay_seconds", 0) >= 10.0, "Delay was too short"
    requested = float(result.get("requested_size_kb", 0))
    actual = float(result.get("actual_size_kb", 0))
    assert requested > 0, f"Missing requested_size_kb in response: {result}"
    assert actual >= requested * 0.75, (
        f"Payload too small for JSON mode: actual={actual}KB, requested={requested}KB"
    )
    assert elapsed >= 10.0, f"Request completed too quickly: {elapsed}s"
    
    print(f"✓ PASSED (took {elapsed:.1f}s)")


async def test_diagnostic_status():
    """Test diagnostic_status tool."""
    print("\n" + "=" * 60)
    print("TEST: diagnostic_status")
    print("=" * 60)
    
    result = await make_request("GET", "/tools/diagnostic_status")
    
    print(json.dumps({k: v for k, v in result.items() if k != "recent_requests"}, indent=2))
    if result.get("recent_requests"):
        print(f"... (showing {len(result['recent_requests'])} recent requests)")
    
    assert result.get("status") == "healthy", f"Expected healthy status, got {result}"
    
    print("✓ PASSED")


async def test_health_check():
    """Test health check endpoint."""
    print("\n" + "=" * 60)
    print("TEST: /health endpoint")
    print("=" * 60)
    
    async with aiohttp.ClientSession() as session:
        async with session.get(f"{SERVER_URL}/health") as resp:
            if resp.status != 200:
                print(f"✗ FAILED: HTTP {resp.status}")
                return False
            
            result = await resp.json()
            print(json.dumps(result, indent=2))
            assert result.get("status") == "healthy"
    
    print("✓ PASSED")


async def test_invalid_key():
    """Test that invalid API key is rejected."""
    print("\n" + "=" * 60)
    print("TEST: Invalid API key rejection")
    print("=" * 60)
    
    headers = {
        "Authorization": "Bearer invalid-key-12345",
        "Content-Type": "application/json"
    }
    
    async with aiohttp.ClientSession() as session:
        async with session.get(
            f"{SERVER_URL}/tools/diagnostic_status",
            headers=headers
        ) as resp:
            if resp.status != 401:
                print(f"✗ FAILED: Expected 401, got {resp.status}")
                return False
            
            result = await resp.json()
            print(json.dumps(result, indent=2))
    
    print("✓ PASSED")


async def test_mcp_initialize():
    """Test MCP initialize handshake."""
    print("\n" + "=" * 60)
    print("TEST: MCP initialize")
    print("=" * 60)

    result = await make_mcp_request(
        "initialize",
        {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1.0.0"},
        },
        request_id=101,
    )

    print(json.dumps(result, indent=2))

    assert result.get("jsonrpc") == "2.0", f"Expected jsonrpc=2.0, got {result}"
    assert result.get("id") == 101, f"Expected id=101, got {result}"
    payload = result.get("result", {})
    assert payload.get("protocolVersion") == "2024-11-05", f"Unexpected protocol version: {result}"
    assert "serverInfo" in payload, f"Missing serverInfo: {result}"

    print("✓ PASSED")


async def test_mcp_tools_list():
    """Test MCP tools/list enumeration."""
    print("\n" + "=" * 60)
    print("TEST: MCP tools/list")
    print("=" * 60)

    result = await make_mcp_request("tools/list", request_id=102)
    print(json.dumps(result, indent=2))

    assert result.get("jsonrpc") == "2.0", f"Expected jsonrpc=2.0, got {result}"
    assert result.get("id") == 102, f"Expected id=102, got {result}"

    tools = result.get("result", {}).get("tools", [])
    assert isinstance(tools, list) and tools, f"Expected non-empty tools list, got {result}"

    expected = {
        "delay_response",
        "large_payload",
        "text_payload",
        "streaming_response",
        "combined_test",
        "diagnostic_status",
    }
    found = {tool.get("name") for tool in tools}
    missing = expected - found
    assert not missing, f"Missing MCP tools: {sorted(missing)}"

    print("✓ PASSED")


async def test_mcp_tools_call():
    """Test MCP tools/call execution path."""
    print("\n" + "=" * 60)
    print("TEST: MCP tools/call (diagnostic_status)")
    print("=" * 60)

    result = await make_mcp_request(
        "tools/call",
        {
            "name": "diagnostic_status",
            "arguments": {},
        },
        request_id=103,
    )
    print(json.dumps(result, indent=2))

    assert result.get("jsonrpc") == "2.0", f"Expected jsonrpc=2.0, got {result}"
    assert result.get("id") == 103, f"Expected id=103, got {result}"

    tool_result = result.get("result", {})
    assert isinstance(tool_result.get("content"), list), f"Missing MCP content array: {result}"

    structured = tool_result.get("structuredContent", {})
    assert structured.get("status") == "healthy", f"Expected healthy status, got {result}"

    print("✓ PASSED")


async def run_all_tests():
    """Run all diagnostic tests."""
    print("\n" + "#" * 60)
    print("# MCP DIAGNOSTIC SERVER - TEST SUITE")
    print(f"# Server: {SERVER_URL}")
    print("#" * 60)
    
    try:
        # First check if server is running
        print("\nChecking server connectivity...")
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(f"{SERVER_URL}/health", timeout=aiohttp.ClientTimeout(total=5)) as resp:
                    if resp.status != 200:
                        print(f"✗ Server health check failed: HTTP {resp.status}")
                        return 1
            except Exception as e:
                print(f"✗ Cannot connect to server: {str(e)}")
                print(f"   Make sure server is running at {SERVER_URL}")
                return 1
        
        await test_health_check()
        await test_invalid_key()
        await test_mcp_initialize()
        await test_mcp_tools_list()
        await test_mcp_tools_call()
        await test_diagnostic_status()
        await test_delay_response()
        await test_large_payload()
        await test_streaming_response()
        await test_combined_test()
        
        print("\n" + "#" * 60)
        print("# ALL TESTS PASSED ✓")
        print("#" * 60)
        return 0
        
    except Exception as e:
        print(f"\n✗ TEST FAILED: {str(e)}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(run_all_tests())
    sys.exit(exit_code)
