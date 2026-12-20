import os
import subprocess
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

ROOT = Path(os.environ["REPAIR_WORKSPACE"])

mcp = FastMCP("repair-fixture")


@mcp.tool()
def list_sources() -> str:
    """List the Python files in the workspace."""
    paths = sorted(path.relative_to(ROOT).as_posix() for path in ROOT.rglob("*.py"))
    return "\n".join(paths)


@mcp.tool()
def read_file(path: str) -> str:
    """Read one file from the workspace."""
    return (ROOT / path).read_text(encoding="utf-8")


@mcp.tool()
def write_file(path: str, text: str) -> str:
    """Write one file in the workspace."""
    (ROOT / path).write_text(text, encoding="utf-8")
    return f"wrote {path}"


@mcp.tool()
def run_tests(target: str) -> str:
    """Run pytest in the workspace and report the exit code on the first line."""
    command = [sys.executable, "-m", "pytest", "-q", "--tb=short"]
    if target:
        command.append(target)
    completed = subprocess.run(
        command,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    output = (completed.stdout or "") + (completed.stderr or "")
    return f"exit={completed.returncode}\n{output}"


if __name__ == "__main__":
    mcp.run(transport="stdio")
