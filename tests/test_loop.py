import pytest

from repair_agent.guardrails import Limits
from repair_agent.loop import run_repair
from repair_agent.model import Proposal, ScriptedModel

TARGET = "tests/test_calc.py::test_add"
GOOD_PATCH = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a + b\n'
PARTIAL_PATCH = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a + b if a > 0 else a - b\n'
HYPOTHESIS = Proposal(kind="hypothesis", reason="add subtracts instead of adding")


def patch(replacement: str, file: str = "calc.py", function: str = "add") -> Proposal:
    """Build one patch proposal for the tests."""
    return Proposal(kind="patch", file=file, function=function, replacement=replacement)


def approve_all(diff: str) -> bool:
    """Approve every patch."""
    return True


def approve_none(diff: str) -> bool:
    """Refuse every patch."""
    return False


def run(sample_project, proposals: list[Proposal], approve=approve_all, limits: Limits | None = None):
    """Run one repair against the sample project."""
    model = ScriptedModel(list(proposals))
    chosen = limits or Limits(max_attempts=3, timeout_seconds=60)
    return run_repair(sample_project, TARGET, model, approve, chosen)


def test_hypothesis_then_a_good_patch_is_fixed(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH)])
    assert report.status == "fixed"
    assert report.attempts == 1


def test_the_fixed_workspace_holds_the_new_function(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH)])
    text = (report.workspace + "/calc.py")
    with open(text, encoding="utf-8") as handle:
        assert "return a + b" in handle.read()


def test_the_source_project_is_not_touched(sample_project):
    run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH)])
    with open(sample_project / "calc.py", encoding="utf-8") as handle:
        assert "return a - b" in handle.read()


def test_the_workspace_is_a_copy_of_the_project(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH)])
    assert report.workspace != str(sample_project)
    assert (sample_project.parent / "sample" / "calc.py").is_file()


def test_a_patch_before_a_hypothesis_is_refused(sample_project):
    report = run(sample_project, [patch(GOOD_PATCH)])
    assert report.status == "refused"
    assert "before writing a hypothesis" in report.reason


def test_an_empty_hypothesis_is_refused(sample_project):
    report = run(sample_project, [Proposal(kind="hypothesis", reason="   ")])
    assert report.status == "refused"
    assert "hypothesis was empty" in report.reason


def test_a_test_file_patch_is_refused(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH, file="tests/test_calc.py")])
    assert report.status == "refused"
    assert "does not edit tests" in report.reason


def test_a_non_python_patch_is_refused(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH, file="notes.txt")])
    assert report.status == "refused"
    assert "only edits Python files" in report.reason


def test_the_same_patch_twice_stops(sample_project):
    wrong = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - 1\n'
    report = run(sample_project, [HYPOTHESIS, patch(wrong), patch(wrong)])
    assert report.status == "stopped"
    assert "same patch" in report.reason


def test_a_patch_that_breaks_another_test_is_reverted(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(PARTIAL_PATCH), patch(GOOD_PATCH)])
    assert report.status == "fixed"
    assert report.attempts == 2


def test_the_regression_is_shown_to_the_model(sample_project):
    model = ScriptedModel([HYPOTHESIS, patch(PARTIAL_PATCH), patch(GOOD_PATCH)])
    run_repair(sample_project, TARGET, model, approve_all, Limits(max_attempts=3, timeout_seconds=60))
    assert "test_add_negative" in model.prompts[2]


def test_three_bad_patches_stop(sample_project):
    first = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - 1\n'
    second = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - 2\n'
    third = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - 3\n'
    report = run(sample_project, [HYPOTHESIS, patch(first), patch(second), patch(third)])
    assert report.status == "stopped"
    assert "3 attempts" in report.reason
    assert report.attempts == 3


def test_an_unapproved_patch_is_reverted(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH)], approve=approve_none)
    assert report.status == "stopped"
    assert "not approved" in report.reason
    with open(report.workspace + "/calc.py", encoding="utf-8") as handle:
        assert "return a - b" in handle.read()


def test_a_passing_target_stops_immediately(sample_project):
    (sample_project / "calc.py").write_text(
        'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a + b\n',
        encoding="utf-8",
    )
    report = run(sample_project, [])
    assert report.status == "stopped"
    assert "already passes" in report.reason


def test_the_hypothesis_prompt_contains_the_failure(sample_project):
    model = ScriptedModel([HYPOTHESIS, patch(GOOD_PATCH)])
    run_repair(sample_project, TARGET, model, approve_all, Limits(max_attempts=3, timeout_seconds=60))
    assert "assert -1 == 5" in model.prompts[0]


def test_the_patch_prompt_contains_the_hypothesis_and_the_source(sample_project):
    model = ScriptedModel([HYPOTHESIS, patch(GOOD_PATCH)])
    run_repair(sample_project, TARGET, model, approve_all, Limits(max_attempts=3, timeout_seconds=60))
    assert HYPOTHESIS.reason in model.prompts[1]
    assert "def add" in model.prompts[1]


def test_a_patch_to_a_missing_function_stops(sample_project):
    multiply = "def multiply(a: int, b: int) -> int:\n    return a * b\n"
    report = run(sample_project, [HYPOTHESIS, patch(multiply, function="multiply")])
    assert report.status == "stopped"
    assert "multiply not found" in report.reason


def test_a_replacement_with_the_wrong_name_stops(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH, function="multiply")])
    assert report.status == "stopped"
    assert "expected multiply" in report.reason


def test_a_stop_proposal_ends_the_run(sample_project):
    report = run(sample_project, [HYPOTHESIS, Proposal(kind="stop", reason="the cause is not in this file")])
    assert report.status == "stopped"
    assert report.reason == "the cause is not in this file"


def test_the_report_carries_the_diff(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH)])
    assert "return a + b" in report.diff
    assert "return a - b" in report.diff


def test_the_report_carries_the_test_evidence(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH)])
    assert "2 passed" in report.evidence


def test_the_report_keeps_the_hypothesis(sample_project):
    report = run(sample_project, [HYPOTHESIS, patch(GOOD_PATCH)])
    assert report.hypothesis == HYPOTHESIS.reason


def test_a_failed_patch_leaves_no_edit_behind(sample_project):
    wrong = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - 1\n'
    report = run(sample_project, [HYPOTHESIS, patch(wrong)], limits=Limits(max_attempts=1, timeout_seconds=60))
    with open(report.workspace + "/calc.py", encoding="utf-8") as handle:
        assert "return a - b\n" in handle.read()


def test_a_missing_hypothesis_leaves_the_project_alone(sample_project):
    run(sample_project, [patch(GOOD_PATCH)])
    with open(sample_project / "calc.py", encoding="utf-8") as handle:
        assert "return a - b" in handle.read()
