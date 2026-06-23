from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from traceback import format_exc

from dotenv import dotenv_values
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


ROOT = Path(__file__).resolve().parents[1]


def _env() -> dict[str, str]:
    env = os.environ.copy()
    env.update({k: v for k, v in dotenv_values(ROOT / ".env").items() if v})
    env["EMAIL_AGENT_MCP_TRANSPORT"] = "stdio"
    return env


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Test the Email Agent MCP server.")
    parser.add_argument("--source", choices=["mock", "gmail"], default="mock")
    parser.add_argument("--query", default="invoice")
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()

    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "src.email_agent.mcp_server"],
        cwd=ROOT,
        env=_env(),
    )

    stderr_path = ROOT / "mcp_stdio_error.log"
    try:
        with stderr_path.open("w", encoding="utf-8") as errlog:
            async with stdio_client(server, errlog=errlog) as (
                read_stream,
                write_stream,
            ):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()

                    tools = await session.list_tools()
                    print("MCP tools:")
                    for tool in tools.tools:
                        print(f"- {tool.name}: {tool.description}")

                    result = await session.call_tool(
                        "check_email",
                        {
                            "query": args.query,
                            "source": args.source,
                            "limit": args.limit,
                        },
                    )

                    print("\ncheck_email result:")
                    for item in result.content:
                        text = getattr(item, "text", None)
                        if text:
                            print(text)
    except Exception:
        print("\nMCP stdio test failed.")
        print("Client traceback:")
        print(format_exc())
        if stderr_path.exists():
            server_error = stderr_path.read_text(encoding="utf-8").strip()
            print("Server stderr:")
            print(server_error or "(empty)")
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(_main())
