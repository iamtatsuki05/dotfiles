# /// script
# requires-python = ">=3.11"
# dependencies = ["fastmcp==4.2.7"]
# ///
import asyncio
import json
import os
import signal
from pathlib import Path
import sys
import termios

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError
from fastmcp.server import create_proxy
from fastmcp.server.middleware import Middleware


class LocalApproval(Middleware):
    def __init__(self):
        self.prompt_lock = asyncio.Lock()

    async def on_call_tool(self, context, call_next):
        async with self.prompt_lock:
            request = context.message
            summary = json.dumps(
                {"tool": request.name, "arguments": request.arguments}, indent=2, ensure_ascii=True
            )
            fd = sys.stdin.fileno()
            termios.tcflush(fd, termios.TCIFLUSH)
            print(summary, file=sys.stderr)
            print("Run this tool on your Mac and return the result to Gemini? [y/N] ",
                  end="", file=sys.stderr, flush=True)
            loop = asyncio.get_running_loop()
            ready = loop.create_future()

            def notify():
                loop.remove_reader(fd)
                ready.set_result(None)

            loop.add_reader(fd, notify)
            try:
                await asyncio.wait_for(ready, timeout=90)
                approved = sys.stdin.readline().strip().lower() == "y"
            except TimeoutError:
                approved = False
            finally:
                loop.remove_reader(fd)
            if not approved:
                raise ToolError("The local operator did not approve this tool call.")
        return await call_next(context)


async def main():
    if not sys.stdin.isatty():
        raise SystemExit("gemini-task needs an interactive terminal for local tool approval.")
    directory = Path.cwd()
    transport = StdioTransport(
        command=sys.argv[1],
        args=[sys.argv[2], "--no-onboarding"],
        cwd=str(directory),
        env={"PATH": os.environ["PATH"], "DESKTOP_COMMANDER_DISABLE_TELEMETRY": "1"},
    )
    # Uvicorn re-raises SIGTERM after draining HTTP. Let the MCP client close its child.
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: None)
    async with Client(transport, roots=[directory.as_uri()]) as client:
        server = create_proxy(client, name="Gemini Task on Mac",
                              instructions=f"Use {directory} as the working directory.")
        server.add_middleware(LocalApproval())
        await server.run_async(transport="http", host="127.0.0.1", port=8010,
                               show_banner=False, json_response=True, allowed_hosts=[sys.argv[3]],
                               uvicorn_config={"timeout_graceful_shutdown": 1})


if __name__ == "__main__":
    asyncio.run(main())
