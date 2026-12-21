from pathlib import Path

from repair_agent.guardrails import Limits
from repair_agent.loop import run_repair
from repair_agent.model import ScriptedModel, ToolCall

TARGET = "tests/test_calc.py::test_add"
HYPOTHESIS = "add subtracts instead of adding, so the assertion is off by twice the second argument."
GOOD_ADD = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a + b\n'
GOOD_SUB = 'def sub(a: int, b: int) -> int:\n    """Return the difference of two numbers."""\n    return a - b\n'


def read(path="calc.py", reason=HYPOTHESIS):
    """A read call that carries the hypothesis."""
    return ToolCall(tool="read_file", path=path, reason=reason)


def patch(replacement, function="add", file="calc.py", reason="this is the cause"):
    """A patch call."""
    return ToolCall(tool="propose_patch", file=file, function=function, replacement=replacement, reason=reason)


def approve_all(diff):
    """Approve every patch."""
    return True


def approve_none(diff):
    """Refuse every patch."""
    return False


def run(project, calls, approve=approve_all, limits=None):
    """Run one repair with a scripted sequence of tool calls."""
    model = ScriptedModel(list(calls))
    return run_repair(source_project=project, target_test=TARGET, model=model,
                      approve=approve, limits=limits or Limits(max_attempts=3, timeout_seconds=60))


def test_a_patch_after_a_read_fixes_the_test(sample_project):
    report = run(sample_project, [read(), patch(GOOD_ADD)])
    assert report.status == "fixed"
    assert report.attempts[0].state == "PASS"
    assert report.steps == 2


def test_the_hypothesis_comes_from_the_last_read(sample_project):
    report = run(sample_project, [read(reason=HYPOTHESIS), patch(GOOD_ADD)])
    assert report.hypothesis == HYPOTHESIS


def test_the_read_result_reaches_the_next_prompt(sample_project):
    model = ScriptedModel([read(), patch(GOOD_ADD)])
    run_repair(source_project=sample_project, target_test=TARGET, model=model,
               approve=approve_all, limits=Limits(max_attempts=2, timeout_seconds=60))
    assert "return a - b" in model.prompts[1]


def test_list_files_reaches_the_next_prompt(sample_project):
    model = ScriptedModel([ToolCall(tool="list_files", reason=HYPOTHESIS), patch(GOOD_ADD)])
    run_repair(source_project=sample_project, target_test=TARGET, model=model,
               approve=approve_all, limits=Limits(max_attempts=2, timeout_seconds=60))
    assert "tests/test_calc.py" in model.prompts[1]


def test_run_tests_can_be_called_by_the_model(sample_project):
    model = ScriptedModel([ToolCall(tool="run_tests", reason=HYPOTHESIS), patch(GOOD_ADD)])
    run_repair(source_project=sample_project, target_test=TARGET, model=model,
               approve=approve_all, limits=Limits(max_attempts=2, timeout_seconds=60))
    assert "1 failed" in model.prompts[1]


def test_a_patch_without_a_hypothesis_is_refused(sample_project):
    report = run(sample_project, [patch(GOOD_ADD)])
    assert report.status == "refused"
    assert "before a hypothesis" in report.reason


def test_a_read_without_a_reason_does_not_count_as_a_hypothesis(sample_project):
    report = run(sample_project, [read(reason="  "), patch(GOOD_ADD)])
    assert report.status == "refused"


def test_a_test_file_patch_is_refused(sample_project):
    report = run(sample_project, [read(), patch(GOOD_ADD, file="tests/test_calc.py")])
    assert report.status == "refused"
    assert "does not edit tests" in report.reason


def test_a_non_python_patch_is_refused(sample_project):
    report = run(sample_project, [read(), patch(GOOD_ADD, file="notes.txt")])
    assert report.status == "refused"
    assert "only edits Python files" in report.reason


def test_the_same_patch_twice_stops(sample_project):
    wrong = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - 1\n'
    report = run(sample_project, [read(), patch(wrong), patch(wrong)])
    assert report.status == "stopped"
    assert "same patch" in report.reason


def test_the_attempt_limit_stops_a_run(sample_project):
    calls = [read()]
    for offset in (1, 2, 3, 4):
        calls.append(patch('def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b - %d\n' % offset))
    report = run(sample_project, calls, limits=Limits(max_attempts=3, timeout_seconds=60))
    assert report.status == "stopped"
    assert len(report.attempts) == 3


def test_the_step_limit_stops_a_run(sample_project):
    calls = [read()] * 3
    report = run(sample_project, calls, limits=Limits(max_attempts=3, max_steps=3, timeout_seconds=60))
    assert report.status == "stopped"
    assert "step limit" in report.reason
    assert report.steps == 3


def test_a_closer_patch_is_kept(two_bug_project):
    report = run(two_bug_project, [read(), patch(GOOD_SUB, function="sub"), patch(GOOD_ADD)])
    assert report.status == "fixed"
    assert report.attempts[0].state == "CLOSER"
    assert report.attempts[1].state == "PASS"
    text = (Path(report.workspace) / "calc.py").read_text(encoding="utf-8")
    assert "return a + b" in text
    assert text.count("return a - b") == 1


def test_a_worse_patch_is_reverted(two_bug_project):
    worse = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    raise ValueError("boom")\n'
    report = run(two_bug_project, [read(), patch(worse), patch(GOOD_SUB, function="sub"), patch(GOOD_ADD)])
    assert report.attempts[0].state == "WORSE"
    text = (Path(report.workspace) / "calc.py").read_text(encoding="utf-8")
    assert "raise ValueError" not in text


def test_an_unapproved_patch_is_reverted(sample_project):
    report = run(sample_project, [read(), patch(GOOD_ADD)], approve=approve_none)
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
    report = run(sample_project, [read(), patch(other, function="multiply")])
    assert report.status == "stopped"
    assert "multiply not found" in report.reason


def test_the_report_carries_the_diff_and_the_evidence(sample_project):
    report = run(sample_project, [read(), patch(GOOD_ADD)])
    assert "return a + b" in report.diff
    assert "1 passed" in report.evidence


def test_the_source_project_is_not_touched(sample_project):
    run(sample_project, [read(), patch(GOOD_ADD)])
    assert "return a - b" in (sample_project / "calc.py").read_text(encoding="utf-8")
