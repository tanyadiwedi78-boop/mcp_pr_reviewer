import argparse
import json
from pathlib import Path

from repair_agent.guardrails import Limits
from repair_agent.loop import RepairReport, run_repair
from repair_agent.model import Model, ScriptedModel, chat_model, load_calls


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


def print_report(report: RepairReport) -> None:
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


def main(argv: list[str] | None = None) -> int:
    """Run one repair from the command line."""
    parser = argparse.ArgumentParser(description="Repair one failing test in a copy of a project.")
    parser.add_argument("--project", required=True, help="project directory to copy and repair")
    parser.add_argument("--test", required=True, help="target test, for example tests/test_calc.py::test_add")
    parser.add_argument("--provider", default="scripted", choices=("scripted", "chain"))
    parser.add_argument("--script", help="JSON file with the tool calls the scripted model returns")
    parser.add_argument("--yes", action="store_true", help="approve the patch without asking")
    args = parser.parse_args(argv)

    try:
        model = build_model(args.provider, args.script)
    except RuntimeError as error:
        print(f"configuration error: {error}")
        return 2
    approve = approve_always if args.yes else ask_approval
    report = run_repair(source_project=Path(args.project), target_test=args.test,
                        model=model, approve=approve, limits=Limits())
    print_report(report)
    if getattr(model, "answered_by", ""):
        print(f"answered by: {model.answered_by}")
    return 0 if report.status == "fixed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
