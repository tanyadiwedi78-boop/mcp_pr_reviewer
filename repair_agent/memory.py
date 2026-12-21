"""What the harness proved on this repository, and nothing the model claimed."""
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

MEMORY_DIR = Path(".repair") / "memory"


def repo_key(project: Path) -> str:
    """A short stable key for one project directory."""
    digest = hashlib.sha256(str(project.resolve()).encode("utf-8")).hexdigest()
    return digest[:12]


@dataclass
class RepoMemory:
    """Facts a run proved here: what command ran the tests, what was fixed, what took attempts."""

    path: Path
    facts: Dict[str, Any] = field(default_factory=dict)

    def note_fix(self, file: str, function: str, target: str) -> None:
        """Record a function that a passing run fixed."""
        fixes: List[Dict[str, str]] = self.facts.setdefault("fixes", [])
        entry = {"file": file, "function": function, "target": target}
        if entry not in fixes:
            fixes.append(entry)
        self.save()

    def note_target(self, target: str) -> None:
        """Record a target test that was repaired here."""
        targets: List[str] = self.facts.setdefault("targets", [])
        if target not in targets:
            targets.append(target)
        self.save()

    def save(self) -> None:
        """Write the facts to disk."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.facts, indent=2) + "\n", encoding="utf-8")


def load(project: Path, directory: Path = MEMORY_DIR) -> RepoMemory:
    """Read this repository's memory, or start an empty one."""
    path = directory / (repo_key(project) + ".json")
    if path.is_file():
        return RepoMemory(path=path, facts=json.loads(path.read_text(encoding="utf-8")))
    return RepoMemory(path=path)


def prompt_line(memory: RepoMemory) -> str:
    """One line for the prompt, or nothing when the memory is empty."""
    fixes = memory.facts.get("fixes") or []
    if not fixes:
        return ""
    recent = fixes[-3:]
    parts = [entry["function"] + " in " + entry["file"] for entry in recent]
    return "Fixed here before: " + ", ".join(parts)


def remember(report: Any, memory: RepoMemory, target: str) -> None:
    """Record a run, but only what the harness proved: a fixed report with a patch."""
    if report.status != "fixed":
        return
    if not report.attempts:
        return
    last = report.attempts[-1]
    memory.note_fix(file=last.file, function=last.function, target=target)
    memory.note_target(target)
