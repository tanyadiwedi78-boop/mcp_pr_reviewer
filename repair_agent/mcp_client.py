import asyncio
import os
from dataclasses import dataclass, field
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from repair_agent.runner import TestResult, parse_counts

REQUIRED_TOOLS = ("list_sources", "read_file", "write_file", "run_tests")


def parse_exit_code(text: str) -> int:
    """Read the exit code the server reports on its first line."""
    first = text.splitlines()[0].strip() if text else ""
    if not first.startswith("exit="):
        raise ValueError("the run_tests tool must start its reply with exit=<code>")
    value = first.split("=", 1)[1].strip()
    try:
        return int(value)
    except ValueError as error:
        raise ValueError(f"the run_tests exit code is not a number: {first!r}") from error


@dataclass
class McpToolbox:
    """An MCP client that starts a server over stdio and speaks to it."""

    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] | None = None
    timeout_seconds: int = 120

    def parameters(self) -> StdioServerParameters:
        """Build the stdio server parameters for this server."""
        return StdioServerParameters(command=self.command, args=self.args, env=self.env)

    def list_tools(self) -> list[dict[str, Any]]:
        """Return the tools the server exposes."""
        return asyncio.run(self.list_tools_async())

    async def list_tools_async(self) -> list[dict[str, Any]]:
        """Return the tools the server exposes, inside the running loop."""
        async with stdio_client(self.parameters()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                listed = await session.list_tools()
                return [{"name": tool.name, "description": tool.description or ""} for tool in listed.tools]

    def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        """Call one tool and return its text content."""
        return asyncio.run(self.call_tool_async(name, arguments))

    async def call_tool_async(self, name: str, arguments: dict[str, Any]) -> str:
        """Call one tool inside the running loop."""
        async with stdio_client(self.parameters()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments)
                parts = [block.text for block in result.content if getattr(block, "text", None)]
                return "\n".join(parts)

    def read_resource(self, uri: str) -> str:
        """Read one resource and return its text."""
        return asyncio.run(self.read_resource_async(uri))

    async def read_resource_async(self, uri: str) -> str:
        """Read one resource inside the running loop."""
        async with stdio_client(self.parameters()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.read_resource(uri)
                parts = [block.text for block in result.contents if getattr(block, "text", None)]
                return "\n".join(parts)

    def get_prompt(self, name: str, arguments: dict[str, Any]) -> str:
        """Render one server prompt and return its text."""
        return asyncio.run(self.get_prompt_async(name, arguments))

    async def get_prompt_async(self, name: str, arguments: dict[str, Any]) -> str:
        """Render one server prompt inside the running loop."""
        async with stdio_client(self.parameters()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.get_prompt(name, arguments)
                parts = [message.content.text for message in result.messages if getattr(message.content, "text", None)]
                return "\n".join(parts)


def server_environment(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Return the current environment plus any overrides a server needs."""
    env = dict(os.environ)
    if extra:
        env.update(extra)
    return env


@dataclass
class McpTools:
    """Tools that proxy the repair operations to an MCP server exposing them."""

    toolbox: McpToolbox
    timeout_seconds: int = 300

    def available(self) -> set[str]:
        """Return the tool names the server exposes."""
        return {tool["name"] for tool in self.toolbox.list_tools()}

    def missing(self) -> list[str]:
        """Return the repair tools the server does not expose."""
        names = self.available()
        missing: list[str] = []
        for required in REQUIRED_TOOLS:
            if required not in names:
                missing.append(required)
        return missing

    def check(self) -> None:
        """Refuse to run when the server lacks a repair tool."""
        missing = self.missing()
        if missing:
            raise RuntimeError(f"the MCP server does not expose {', '.join(missing)}")

    def sources(self) -> list[str]:
        """List the Python files through the server."""
        self.check()
        text = self.toolbox.call_tool("list_sources", {})
        return [line.strip() for line in text.splitlines() if line.strip()]

    def read(self, relative: str) -> str:
        """Read one file through the server."""
        self.check()
        return self.toolbox.call_tool("read_file", {"path": relative})

    def write(self, relative: str, text: str) -> None:
        """Write one file through the server."""
        self.check()
        self.toolbox.call_tool("write_file", {"path": relative, "text": text})

    def run(self, target: str) -> TestResult:
        """Run pytest through the server and read back the exit code it reports."""
        self.check()
        text = self.toolbox.call_tool("run_tests", {"target": target})
        code = parse_exit_code(text)
        passed, failed, summary = parse_counts(text)
        return TestResult(returncode=code, passed=passed, failed=failed, summary=summary, output=text)

    def location(self) -> str:
        """Return a label for the server behind these tools."""
        return f"mcp:{self.toolbox.command}"

