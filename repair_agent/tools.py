from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from repair_agent.runner import TestResult, run_tests
from repair_agent.workspace import python_files, read_source, write_source


class Tools(Protocol):
    """The operations a repair run needs from the project it works in."""

    def sources(self) -> list[str]: ...

    def read(self, relative: str) -> str: ...

    def write(self, relative: str, text: str) -> None: ...

    def run(self, target: str) -> TestResult: ...

    def location(self) -> str: ...


@dataclass
class DirectTools:
    """Tools that act on the workspace copy in this process."""

    workspace: Path
    timeout_seconds: int = 300

    def sources(self) -> list[str]:
        """List the Python files in the workspace."""
        return python_files(self.workspace)

    def read(self, relative: str) -> str:
        """Read one file from the workspace."""
        return read_source(self.workspace, relative)

    def write(self, relative: str, text: str) -> None:
        """Write one file in the workspace, refusing test files."""
        write_source(self.workspace, relative, text)

    def run(self, target: str) -> TestResult:
        """Run pytest in the workspace."""
        return run_tests(self.workspace, target, self.timeout_seconds)

    def location(self) -> str:
        """Return the workspace path as text."""
        return str(self.workspace)
