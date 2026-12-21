from repair_agent.model import ToolCall
from repair_agent.tools import MAX_READ_CHARS, Toolbox


def toolbox(project, target="tests/test_calc.py::test_add"):
    """The toolbox for one project."""
    return Toolbox(root=project, target_test=target, timeout_seconds=60)


def test_list_files_marks_the_test_files(sample_project):
    text = toolbox(sample_project).list_files()
    assert "calc.py" in text
    assert "tests/test_calc.py  (test file, read only)" in text


def test_read_file_returns_the_source(sample_project):
    assert "return a - b" in toolbox(sample_project).read_file("calc.py")


def test_read_file_cuts_a_large_file(sample_project):
    (sample_project / "big.py").write_text("VALUE = 1\n" * 4000, encoding="utf-8")
    text = toolbox(sample_project).read_file("big.py")
    assert len(text) <= MAX_READ_CHARS + 40
    assert "cut at" in text


def test_run_tests_runs_the_target(sample_project):
    result = toolbox(sample_project).run_tests("")
    assert result.ok is False
    assert result.failed == 1


def test_run_tests_can_run_the_whole_suite(sample_project):
    result = toolbox(sample_project).run_tests("tests/test_calc.py")
    assert result.ok is False


def test_run_dispatches_list_files(sample_project):
    outcome = toolbox(sample_project).run(ToolCall(tool="list_files"))
    assert outcome["ok"] is True
    assert "calc.py" in outcome["text"]


def test_run_dispatches_read_file(sample_project):
    outcome = toolbox(sample_project).run(ToolCall(tool="read_file", path="calc.py"))
    assert "return a - b" in outcome["text"]


def test_run_dispatches_run_tests(sample_project):
    outcome = toolbox(sample_project).run(ToolCall(tool="run_tests"))
    assert outcome["ok"] is False
    assert "1 failed" in outcome["text"]


def test_run_refuses_propose_patch(sample_project):
    try:
        toolbox(sample_project).run(ToolCall(tool="propose_patch"))
    except ValueError as error:
        assert "not a read tool" in str(error)
        return
    raise AssertionError("propose_patch must not run as a read tool")
