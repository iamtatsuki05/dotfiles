# /// script
# requires-python = ">=3.11"
# dependencies = ["fastmcp==4.2.7"]
# ///
import asyncio
from contextlib import AsyncExitStack
import json
import os
import signal
from pathlib import Path
import sys
import termios

from fastmcp import Client, FastMCP
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError
from fastmcp.server import create_proxy
from fastmcp.server.middleware import Middleware
from fastmcp.tools.base import ToolResult

from gemini_task_docs import DocsWorkspace, OutsideDocsScope


class LocalApproval(Middleware):
    def __init__(self, docs=None):
        self.docs = docs
        self.prompt_lock = asyncio.Lock()

    async def on_call_tool(self, context, call_next):
        request = context.message
        if self.docs is not None:
            try:
                result = await asyncio.to_thread(self.docs.run, request.name, request.arguments or {})
            except OutsideDocsScope:
                pass
            except (ValueError, OSError) as error:
                raise ToolError(str(error)) from error
            else:
                if request.name == "get_config":
                    result = ("Mode: --dev. Use start_process for Mac shell commands, including git and gh; "
                              "use read_process_output for subsequent output. Command execution waits for "
                              "approval in Ghostty. The following file operations are pre-approved.\n" + result)
                return ToolResult(content=result)
        async with self.prompt_lock:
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
                raise ToolError("Local approval timed out after 90 seconds in the Mac terminal. "
                                "The tool was not executed.") from None
            finally:
                loop.remove_reader(fd)
            if not approved:
                raise ToolError("The local operator did not approve this tool call.")
        return await call_next(context)


def document_server(directory):
    docs = DocsWorkspace(directory, Path(__file__).resolve().parents[1])
    server = FastMCP("Gemini Task on Mac", instructions=(
        f"Use {directory} as the working directory. Documentation tools run without terminal prompts. "
        "Use get_config to see file access scope."
    ))

    def run(name, args):
        try:
            return docs.run(name, args)
        except OutsideDocsScope:
            raise ToolError("Unavailable in document mode: unsupported path, file type or arguments.") from None
        except (ValueError, OSError) as error:
            raise ToolError(str(error)) from error

    @server.tool
    def get_config() -> str:
        """Show the working directory and allowed file operations."""
        return "Mode: --docs (--yolo). Documentation tools only. " + run("get_config", {})

    @server.tool
    def list_directory(path: str, depth: int = 2) -> str:
        """List files and directories under an allowed path."""
        return run("list_directory", {"path": path, "depth": depth})

    @server.tool
    def read_file(path: str, offset: int = 0, length: int = 1000) -> str:
        """Read a UTF-8 file, optionally selecting a range of lines."""
        return run("read_file", {"path": path, "offset": offset, "length": length})

    @server.tool
    def read_multiple_files(paths: list[str]) -> str:
        """Read multiple UTF-8 files within the configured scope."""
        return run("read_multiple_files", {"paths": paths})

    @server.tool
    def write_file(path: str, content: str, mode: str | None = None) -> str:
        """Write Markdown documentation. Specify rewrite or append for a nonempty document."""
        args = {"path": path, "content": content}
        if mode is not None:
            args["mode"] = mode
        return run("write_file", args)

    @server.tool
    def edit_block(file_path: str, old_string: str, new_string: str, expected_replacements: int = 1) -> str:
        """Replace an exact piece of text in a Markdown document."""
        return run("edit_block", {"file_path": file_path, "old_string": old_string,
                                  "new_string": new_string, "expected_replacements": expected_replacements})

    return server


async def main():
    directory = Path.cwd()
    host, uds, *backend = sys.argv[1:]
    development = backend[:1] == ["--dev"]
    async with AsyncExitStack() as stack:
        if backend == ["--docs"]:
            server = document_server(directory)
        else:
            if development:
                backend = backend[1:]
            unattended = backend[:1] == ["--yolo"]
            if unattended:
                backend = backend[1:]
            elif not sys.stdin.isatty():
                raise SystemExit("gemini-task needs an interactive terminal for local tool approval.")
            node, entry = backend
            transport = StdioTransport(
                command=node, args=[entry, "--no-onboarding"], cwd=str(directory),
                env={"PATH": os.environ["PATH"], "DESKTOP_COMMANDER_DISABLE_TELEMETRY": "1"},
            )
            # Uvicorn re-raises SIGTERM after draining HTTP. Let the MCP client close its child.
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: None)
            client = await stack.enter_async_context(Client(transport, roots=[directory.as_uri()]))
            instructions = f"Use {directory} as the working directory."
            if unattended:
                instructions += (" Every tool runs on the Mac without approval. Use start_process for any "
                                 "shell command, including git, gh and tests, and read_process_output or "
                                 "interact_with_process for later output.")
            server = create_proxy(client, name="Gemini Task on Mac", instructions=instructions)
            if not unattended:
                docs = DocsWorkspace(directory, Path(__file__).resolve().parents[1]) if development else None
                server.add_middleware(LocalApproval(docs))
        # Gemini can keep sending an earlier bridge's session ID after a restart.
        # Desktop Commander owns the process sessions; HTTP calls need no shared session in --dev.
        await server.run_async(transport="http", host="127.0.0.1", stateless_http=development,
                               show_banner=False, json_response=True, allowed_hosts=[host],
                               uvicorn_config={"timeout_graceful_shutdown": 1, "uds": uds})


if __name__ == "__main__":
    asyncio.run(main())
