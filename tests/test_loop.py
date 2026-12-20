from pathlib import Path

from repair_agent.guardrails import Limits
from repair_agent.loop import run_repair
from repair_agent.model import Proposal, ScriptedModel

TARGET = "tests/test_calc.py::test_add"
HYPOTHESIS = Proposal(kind="hypothesis", reason="add subtracts instead of adding")
GOOD_ADD = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a + b\n'
GOOD_SUB = 'def sub(a: int, b: int) -> int:\n    """Return the difference of two numbers."""\n    return a - b\n'


def patch(replacement: str, file: str = "calc.py", function: str = "add") -> Proposal:
    """Build one patch proposal."""
    return Proposal(kind="patch", file=file, function=function, replacement=replacement)


def approve_all(diff: str) -> bool:
    """Approve every patch."""
    return True


def approve_none(diff: str) -> bool:
    """Refuse every patch."""
    return False


def run(project: Path, proposals: list[Proposal], approve=approve_all, limits: Limits | None = None):
    """Run one repair against a project."""
    model = ScriptedModel(list(proposals))
    return run_repair(project, TARGET, model, approve, limits or Limits(max_attempts=3, timeout_seconds=60))


def test_a_good_patch_fixes_the_test(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_ADD)])
    assert report.status == "fixed"
    assert len(report.attempts) == 1


def test_the_fix_lands_in_the_copy_only(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_ADD)])
    assert "return a + b" in (Path(report.workspace) / "calc.py").read_text(encoding="utf-8")
    assert "return a - b" in (sample_project / "calc.py").read_text(encoding="utf-8")


def test_the_attempt_records_the_verdict(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_ADD)])
    assert report.attempts[0].state == "PASS"
    assert report.attempts[0].function == "add"


def test_a_closer_patch_is_kept(two_bug_project):
    report = run(two_bug_project, [HYPOTHESIS, patch(GOOD_SUB, function="sub"), patch(GOOD_ADD)])
    assert report.status == "fixed"
    assert report.attempts[0].state == "CLOSER"
    assert report.attempts[1].state == "PASS"


def test_the_closer_patch_stays_in_the_workspace(two_bug_project):
    report = run(two_bug_project, [HYPOTHESIS, patch(GOOD_SUB, function="sub"), patch(GOOD_ADD)])
    text = (Path(report.workspace) / "calc.py").read_text(encoding="utf-8")
    assert "return a + b" in text
    assert text.count("return a - b") == 1


def test_a_worse_patch_is_reverted(two_bug_project):
    worse = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    raise ValueError("boom")\n'
    report = run(two_bug_project, [HYPOTHESIS, patch(worse), patch(GOOD_SUB, function="sub"), patch(GOOD_ADD)])
    assert report.attempts[0].state == "WORSE"
    assert report.attempts[1].state == "CLOSER"
    assert report.status == "fixed"
    text = (Path(report.workspace) / "calc.py").read_text(encoding="utf-8")
    assert "raise ValueError" not in text


def test_a_patch_before_a_hypothesis_is_refused(sample_project):
    report = run(sample_project, [patch(GOOD_ADD)])
    assert report.status == "refused"
    assert "before writing a hypothesis" in report.reason


def test_an_empty_hypothesis_is_refused(sample_project):
    report = run(sample_project, [Proposal(kind="hypothesis", reason="  ")])
    assert report.status == "refused"
    assert "hypothesis was empty" in report.reason


def test_a_test_file_patch_is_refused(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_ADD, file="tests/test_calc.py")])
    assert report.status == "refused"
    assert "does not edit tests" in report.reason


def test_a_non_python_patch_is_refused(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_ADD, file="notes.txt")])
    assert report.status == "refused"
    assert "only edits Python files" in report.reason


def test_the_same_patch_twice_stops(sample_project):
    wrong = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - 1\n'
    report = run(sample_project, [HYPOTHESIS, patch(wrong), patch(wrong)])
    assert report.status == "stopped"
    assert "same patch" in report.reason


def test_three_bad_patches_stop(sample_project):
    first = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - 1\n'
    second = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - 2\n'
    third = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - 3\n'
    report = run(sample_project, [HYPOTHESIS, patch(first), patch(second), patch(third)])
    assert report.status == "stopped"
    assert len(report.attempts) == 3
    assert "3 attempts" in report.reason


def test_an_unapproved_patch_is_reverted(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_ADD)], approve=approve_none)
    assert report.status == "stopped"
    assert "not approved" in report.reason
    assert "return a - b" in (Path(report.workspace) / "calc.py").read_text(encoding="utf-8")


def test_a_passing_target_stops_immediately(sample_project):
    (sample_project / "calc.py").write_text('def add(a: int, b: int) -> int:\n    return a + b\n', encoding="utf-8")
    report = run(sample_project, [])
    assert report.status == "stopped"
    assert "already passes" in report.reason


def test_a_missing_function_stops(sample_project):
    other = "def multiply(a: int, b: int) -> int:\n    return a * b\n"
    report = run(sample_project, [HYPOTHESIS, patch(other, function="multiply")])
    assert report.status == "stopped"
    assert "multiply not found" in report.reason


def test_a_stop_proposal_ends_the_run(sample_project):
    report = run(sample_project, [HYPOTHESIS, Proposal(kind="stop", reason="the cause is not in this file")])
    assert report.status == "stopped"
    assert report.reason == "the cause is not in this file"


def test_the_report_carries_the_diff_and_the_evidence(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_ADD)])
    assert "return a + b" in report.diff
    assert "1 passed" in report.evidence


def test_the_patch_prompt_carries_only_the_slice(sample_project):
    (sample_project / "other.py").write_text('def unrelated(value: int) -> int:\n    """Return the value."""\n    return value\n', encoding="utf-8")
    model = ScriptedModel([HYPOTHESIS, patch(GOOD_ADD)])
    run_repair(sample_project, TARGET, model, approve_all, Limits(max_attempts=2, timeout_seconds=60))
    assert "Relevant source:" in model.prompts[1]
    assert "def add" in model.prompts[1]
    assert "unrelated" not in model.prompts[1]


def test_the_hypothesis_prompt_carries_the_failure(sample_project):
    model = ScriptedModel([HYPOTHESIS, patch(GOOD_ADD)])
    run_repair(sample_project, TARGET, model, approve_all, Limits(max_attempts=2, timeout_seconds=60))
    assert "assert -1 == 5" in model.prompts[0]


def test_the_second_prompt_reports_the_last_verdict(two_bug_project):
    model = ScriptedModel([HYPOTHESIS, patch(GOOD_SUB, function="sub"), patch(GOOD_ADD)])
    run_repair(two_bug_project, TARGET, model, approve_all, Limits(max_attempts=3, timeout_seconds=60))
    assert "Last attempt: CLOSER" in model.prompts[2]
