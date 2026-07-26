"""
test.py — Data Flow Test Script (Without LLM Summarizer)
=========================================================
Tests the complete end-to-end data pipeline of Email2Whatsapp:
  1. Direct Function Call Test: Tests fetch_unread_emails() & send_whatsapp_message() directly.
  2. MCP Stdio Protocol Test: Launches mcp_server.py as a subprocess, discovers tools,
     fetches emails via MCP protocol, processes payload without LLM, and sends via WhatsApp tool over stdio.
"""

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent

# Direct import from server module for function-level testing
from mcp_server import fetch_unread_emails, send_whatsapp_message


def extract_text_from_mcp_result(result) -> str:
    """Helper to extract text content from an MCP CallToolResult object."""
    parts = []
    for block in result.content:
        if isinstance(block, TextContent):
            parts.append(block.text)
        else:
            parts.append(json.dumps(block.model_dump(), default=str))
    return "\n".join(parts)


def test_direct_flow() -> None:
    """Tests direct python function invocation data flow."""
    print("\n" + "=" * 65)
    print(" 🧪 TEST 1: Direct Python Function Data Flow")
    print("=" * 65)

    print("\n1️⃣  [Fetch Stage] Calling fetch_unread_emails(limit=2)...")
    email_data = fetch_unread_emails(limit=2)
    print(f"📥  Raw Email Output Received:\n{email_data.strip()}")

    print("\n2️⃣  [Transformation Stage] Programmatic (Non-LLM) Payload Formatting...")
    # Programmatically slice/format email content without requiring an LLM
    formatted_msg = (
        "📬 [TEST - Direct Function Flow]\n"
        "Raw email batch fetched successfully:\n"
        f"{email_data[:200]}...\n"
        "(End of programmatic summary preview)"
    )
    print(f"🔄  Payload to deliver:\n{formatted_msg}")

    print("\n3️⃣  [Send Stage] Calling send_whatsapp_message()...")
    result = send_whatsapp_message(message=formatted_msg)
    print(f"📤  Delivery Status: {result}")
    print("✅  Direct Function Flow Completed Successfully!")


async def test_mcp_stdio_flow() -> None:
    """Tests MCP stdio transport data flow via ClientSession subprocess."""
    print("\n" + "=" * 65)
    print(" 🧪 TEST 2: Stdio MCP Protocol Data Flow (Subprocess)")
    print("=" * 65)

    server_script = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "mcp_server.py"
    )

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[server_script],
        env=None,
    )

    print("🚀  Connecting to MCP Server over Stdio transport...")
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            print("✅  MCP Session initialized successfully.")

            # List available tools on server
            tools_resp = await session.list_tools()
            tool_names = [t.name for t in tools_resp.tools]
            print(f"🔧  Discovered MCP Tools: {tool_names}")

            # Step 1: Call fetch_unread_emails tool via MCP
            print("\n1️⃣  [MCP Call] Invoking 'fetch_unread_emails' via MCP Stdio...")
            fetch_res = await session.call_tool("fetch_unread_emails", arguments={"limit": 2})
            email_text = extract_text_from_mcp_result(fetch_res)
            print(f"📥  Received from MCP Server:\n{email_text.strip()}")

            # Step 2: Programmatic formatting (Non-LLM)
            print("\n2️⃣  [Transformation Stage] Programmatic payload formatting (No LLM)...")
            payload = (
                "📬 [TEST - MCP Protocol Flow]\n"
                f"{email_text[:250]}...\n"
                "(Programmatic preview without LLM)"
            )
            print(f"🔄  Payload to send via WhatsApp tool:\n{payload}")

            # Step 3: Call send_whatsapp_message tool via MCP
            print("\n3️⃣  [MCP Call] Invoking 'send_whatsapp_message' via MCP Stdio...")
            send_res = await session.call_tool(
                "send_whatsapp_message",
                arguments={"message": payload}
            )
            result_text = extract_text_from_mcp_result(send_res)
            print(f"📤  Received from MCP Server:\n{result_text}")
            print("✅  MCP Stdio Protocol Data Flow Completed Successfully!")


def main() -> None:
    test_direct_flow()
    asyncio.run(test_mcp_stdio_flow())


if __name__ == "__main__":
    main()
