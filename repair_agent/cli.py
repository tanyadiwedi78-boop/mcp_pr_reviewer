import argparse
import json
from pathlib import Path

from repair_agent import chat, memory, session
from repair_agent.guardrails import Limits
from repair_agent.loop import RepairReport, run_repair
from repair_agent.model import Model, ReplayModel, ScriptedModel, ToolCall, chat_model, load_calls


def ask_approval(diff: str) -> bool:
    """Show the patch and ask before it is kept."""
    print(diff)
    return input("apply this patch? [y/N] ").strip().lower() in {"y", "yes"}


def approve_always(diff: str) -> bool:
    """Approve every patch, for a non-interactive demo."""
    print(diff)
    return True


def build_model(provider: str, script: str | None) -> Model:
    """Return the model the run will use."""
    if provider == "scripted":
        if not script:
            raise RuntimeError("the scripted provider needs --script")
        path = Path(script)
        if not path.is_file():
            raise RuntimeError(f"script not found: {path}")
        return ScriptedModel(load_calls(json.loads(path.read_text(encoding="utf-8"))))
    if provider == "chain":
        return chat_model()
    raise RuntimeError(f"unknown provider: {provider}")


def refuse(prompt: str) -> ToolCall:
    """Refuse to invent a step the recording does not have."""
    raise RuntimeError("the recording ran out of calls; pass --provider chain or --script to go on")


def replay_model(path: Path, provider: str, script: str | None) -> Model:
    """A model that replays a saved run, then hands over to a live one."""
    saved = session.load(path)
    recorded = session.recorded_calls(saved)
    if not recorded:
        raise RuntimeError(f"that session recorded no model calls: {path}")
    try:
        live = build_model(provider, script)
    except RuntimeError:
        live = refuse
    return ReplayModel(load_calls(recorded), live)


def session_path(where: str) -> Path:
    """A session file, or the newest one in a directory."""
    path = Path(where)
    if path.is_dir():
        return session.latest(path).path
    return path


def print_report(report: RepairReport, session_file: Path | None = None) -> None:
    """Print the run in plain lines."""
    print(f"status: {report.status}")
    print(f"reason: {report.reason}")
    print(f"steps: {report.steps}")
    for attempt in report.attempts:
        line = f"attempt {attempt.number}: {attempt.state}"
        line += f", {attempt.function} in {attempt.file}"
        print(line + ", " + attempt.summary)
    if report.hypothesis:
        print(f"hypothesis: {report.hypothesis}")
    if report.evidence:
        print(f"tests: {report.evidence}")
    if report.workspace:
        print(f"workspace: {report.workspace}")
    if session_file is not None:
        print(f"session: {session_file}")


def main(argv: list[str] | None = None) -> int:
    """Run one repair, replay one, or ask about a saved one."""
    parser = argparse.ArgumentParser(description="Repair one failing test in a copy of a project.")
    parser.add_argument("--project", help="project directory to copy and repair")
    parser.add_argument("--test", help="target test, for example tests/test_calc.py::test_add")
    parser.add_argument("--provider", default="scripted", choices=("scripted", "chain"))
    parser.add_argument("--script", help="JSON file with the tool calls the scripted model returns")
    parser.add_argument("--yes", action="store_true", help="approve the patch without asking")
    parser.add_argument("--session-dir", default=str(session.SESSION_DIR), help="where runs are written")
    parser.add_argument("--memory-dir", default=str(memory.MEMORY_DIR), help="where repo memory is kept")
    parser.add_argument("--resume", metavar="PATH", help="replay a saved session before asking the model")
    parser.add_argument("--chat", metavar="PATH", nargs="?", const="latest",
                        help="ask about a saved run instead of running anything")
    args = parser.parse_args(argv)

    if args.chat:
        where = args.session_dir if args.chat == "latest" else args.chat
        try:
            saved = session.load(session_path(where))
        except SystemExit as stop:
            print(str(stop))
            return 2
        chat.chat(saved)
        return 0

    if not args.project or not args.test:
        parser.error("--project and --test are needed for a run")

    try:
        if args.resume:
            model = replay_model(Path(args.resume), args.provider, args.script)
        else:
            model = build_model(args.provider, args.script)
    except RuntimeError as error:
        print(f"configuration error: {error}")
        return 2

    approve = approve_always if args.yes else ask_approval
    run_session = session.start(Path(args.session_dir), args.project, args.test)
    repo_memory = memory.load(Path(args.project), Path(args.memory_dir))
    report = run_repair(source_project=Path(args.project), target_test=args.test,
                        model=model, approve=approve, limits=Limits(),
                        session=run_session, memory=repo_memory)
    print_report(report, run_session.path)
    if getattr(model, "replayed", 0):
        print(f"replayed: {model.replayed} calls from {args.resume}")
    if getattr(model, "answered_by", ""):
        print(f"answered by: {model.answered_by}")
    return 0 if report.status == "fixed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
