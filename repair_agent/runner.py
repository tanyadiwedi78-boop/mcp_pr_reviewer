import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT_CHARS = 20000
COUNT_PATTERN = re.compile(r"(\d+) (passed|failed|error)")
BREAKAGE_PATTERN = re.compile(r"\b(SyntaxError|ImportError|ModuleNotFoundError)\b")


@dataclass(frozen=True)
class TestResult:
    """The outcome of one pytest run."""

    returncode: int
    passed: int
    failed: int
    errors: int
    summary: str
    output: str

    @property
    def ok(self) -> bool:
        """Return True when nothing failed and nothing errored."""
        return self.returncode == 0 and self.failed == 0 and self.errors == 0

    @property
    def broken(self) -> bool:
        """Return True when the run shows a syntax or import failure."""
        if self.errors > 0:
            return True
        return BREAKAGE_PATTERN.search(self.output) is not None

    @property
    def badness(self) -> int:
        """Return how much is wrong, so two runs can be compared."""
        return self.failed + self.errors


def parse_counts(output: str) -> tuple[int, int, int, str]:
    """Return the passed, failed and error counts plus the last summary line."""
    passed = 0
    failed = 0
    errors = 0
    summary = ""
    for line in output.splitlines():
        stripped = line.strip().strip("=").strip()
        if not stripped:
            continue
        if " in " in stripped and ("passed" in stripped or "failed" in stripped or "error" in stripped):
            summary = stripped
    for count, word in COUNT_PATTERN.findall(output):
        if word == "passed":
            passed += int(count)
        elif word == "failed":
            failed += int(count)
        else:
            errors += int(count)
    return passed, failed, errors, summary


def run_tests(root: Path, target: str, timeout_seconds: int) -> TestResult:
    """Run pytest in the workspace, for one target or for the whole suite."""
    command = [sys.executable, "-m", "pytest", "-q", "--tb=short"]
    if target:
        command.append(target)
    try:
        completed = subprocess.run(
            command,
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            # A same-size rewrite inside the same second would otherwise be served from a stale .pyc.
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
    except subprocess.TimeoutExpired:
        message = f"pytest did not finish within {timeout_seconds} seconds"
        return TestResult(returncode=124, passed=0, failed=0, errors=1,
                          summary="timed out", output=message)
    output = (completed.stdout or "") + (completed.stderr or "")
    trimmed = output[-MAX_OUTPUT_CHARS:]
    passed, failed, errors, summary = parse_counts(trimmed)
    return TestResult(returncode=completed.returncode, passed=passed, failed=failed,
                      errors=errors, summary=summary, output=trimmed)
