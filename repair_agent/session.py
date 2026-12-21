"""One file per run, written as it happens, so a run can be resumed or replayed."""
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

SESSION_DIR = Path(".repair")


def now() -> str:
    """The current time, in one sortable string."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_path(directory: Path) -> Path:
    """A fresh session file under the given directory."""
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    return directory / (stamp + ".jsonl")


@dataclass
class Session:
    """The events of one run, kept in memory and appended to disk as they happen."""

    path: Path
    events: List[Dict[str, Any]] = field(default_factory=list)

    def record(self, kind: str, **fields: Any) -> Dict[str, Any]:
        """Add one event and write it out before anything else happens."""
        event = {"at": now(), "kind": kind}
        event.update(fields)
        self.events.append(event)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event

    def of_kind(self, kind: str) -> List[Dict[str, Any]]:
        """Every event of one kind, in the order they happened."""
        return [event for event in self.events if event.get("kind") == kind]


def start(directory: Path, project: str, target: str) -> Session:
    """Begin a session for one project and one target test."""
    session = Session(path=new_path(directory))
    session.record("run_started", project=project, target=target)
    return session


def load(path: Path) -> Session:
    """Read a session file back into memory."""
    if not path.is_file():
        raise SystemExit("No session at " + str(path))
    session = Session(path=path)
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            session.events.append(json.loads(line))
    return session


def latest(directory: Path) -> Session:
    """The newest session file in a directory."""
    if not directory.is_dir():
        raise SystemExit("No session directory at " + str(directory))
    files = sorted(directory.glob("*.jsonl"))
    if not files:
        raise SystemExit("No sessions in " + str(directory))
    return load(files[-1])


def recorded_calls(session: Session) -> List[Dict[str, Any]]:
    """The tool calls the model made, in order, ready to be replayed."""
    calls: List[Dict[str, Any]] = []
    for event in session.of_kind("model_call"):
        calls.append(dict(event.get("call") or {}))
    return calls


def replay_text(session: Session) -> str:
    """A plain transcript of the run, one line per event."""
    lines: List[str] = []
    for event in session.events:
        kind = str(event.get("kind") or "")
        if kind == "model_call":
            call = event.get("call") or {}
            lines.append("step " + str(event.get("step")) + ": " + str(call.get("tool")))
        elif kind == "tool_result":
            lines.append("  -> " + str(event.get("summary"))[:120])
        elif kind == "patch":
            lines.append("  patch " + str(event.get("file")) + "." + str(event.get("function"))
                         + " " + str(event.get("state")))
        elif kind == "finished":
            lines.append("finished: " + str(event.get("status")) + ", " + str(event.get("reason")))
    return "\n".join(lines)
