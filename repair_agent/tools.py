from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict

from repair_agent.model import ToolCall
from repair_agent.runner import TestResult, run_tests
from repair_agent.workspace import is_test_file, python_files, read_source

MAX_READ_CHARS = 20000
MAX_OUTPUT_CHARS = 4000


@dataclass
class Toolbox:
    """The workspace the tools act on, and the target test when the model names none."""

    root: Path
    target_test: str
    timeout_seconds: int = 300

    def list_files(self) -> str:
        """Every Python file in the workspace, with the test files marked."""
        lines: list[str] = []
        for relative in python_files(self.root):
            marker = "  (test file, read only)" if is_test_file(relative) else ""
            lines.append(relative + marker)
        return "\n".join(lines)

    def read_file(self, path: str) -> str:
        """One file, cut at a readable size."""
        text = read_source(self.root, path)
        if len(text) > MAX_READ_CHARS:
            return text[:MAX_READ_CHARS] + "\n[cut at " + str(MAX_READ_CHARS) + " characters]"
        return text

    def run_tests(self, target: str) -> TestResult:
        """Run the target test, or the whole suite when the model asks for everything."""
        return run_tests(self.root, target or self.target_test, self.timeout_seconds)

    def run(self, call: ToolCall) -> Dict[str, Any]:
        """Run one read tool and return what the model is told it said."""
        if call.tool == "list_files":
            return {"ok": True, "text": self.list_files()}
        if call.tool == "read_file":
            return {"ok": True, "text": self.read_file(call.path)}
        if call.tool == "run_tests":
            result = self.run_tests(call.target)
            text = result.summary + "\n\n" + result.output[-MAX_OUTPUT_CHARS:]
            return {"ok": result.ok, "text": text, "result": result}
        raise ValueError(call.tool + " is not a read tool")
