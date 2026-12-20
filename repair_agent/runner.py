import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT_CHARS = 20000
COUNT_PATTERN = re.compile(r"(\d+) (passed|failed|error)")


@dataclass(frozen=True)
class TestResult:
    """The outcome of one pytest run inside the workspace."""

    returncode: int
    passed: int
    failed: int
    summary: str
    output: str

    @property
    def ok(self) -> bool:
        """Return True when nothing failed."""
        return self.returncode == 0 and self.failed == 0


def parse_counts(output: str) -> tuple[int, int, str]:
    """Return the passed count, the failed count and the last summary line."""
    passed = 0
    failed = 0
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
        else:
            failed += int(count)
    return passed, failed, summary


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
        return TestResult(
            returncode=124,
            passed=0,
            failed=1,
            summary="timed out",
            output=f"pytest did not finish within {timeout_seconds} seconds",
        )
    output = (completed.stdout or "") + (completed.stderr or "")
    trimmed = output[-MAX_OUTPUT_CHARS:]
    passed, failed, summary = parse_counts(trimmed)
    return TestResult(
        returncode=completed.returncode,
        passed=passed,
        failed=failed,
        summary=summary,
        output=trimmed,
    )
