import subprocess

from repair_agent.runner import parse_counts, run_tests


def test_parse_counts_reads_passed_failed_and_errors():
    passed, failed, errors, summary = parse_counts("1 failed, 1 error, 2 passed in 0.10s")
    assert (passed, failed, errors) == (2, 1, 1)
    assert summary == "1 failed, 1 error, 2 passed in 0.10s"


def test_parse_counts_handles_empty_output():
    assert parse_counts("") == (0, 0, 0, "")


def test_run_tests_reports_a_passing_suite(sample_project):
    (sample_project / "calc.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    result = run_tests(sample_project, "", 60)
    assert result.ok is True
    assert result.passed == 1


def test_run_tests_reports_a_failing_test(sample_project):
    result = run_tests(sample_project, "tests/test_calc.py::test_add", 60)
    assert result.ok is False
    assert result.failed == 1
    assert result.badness == 1


def test_run_tests_marks_a_breakage(sample_project):
    (sample_project / "calc.py").write_text("import missing_module\n", encoding="utf-8")
    result = run_tests(sample_project, "", 60)
    assert result.ok is False
    assert result.broken is True


def test_run_tests_reports_a_timeout(sample_project, monkeypatch):
    def fake_run(command, cwd=None, capture_output=None, text=None, timeout=None, env=None):
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr("repair_agent.runner.subprocess.run", fake_run)
    result = run_tests(sample_project, "", 5)
    assert result.returncode == 124
    assert result.errors == 1


def test_a_same_size_rewrite_is_seen_by_the_next_run(sample_project):
    before = (sample_project / "calc.py").read_text(encoding="utf-8")
    run_tests(sample_project, "", 60)
    after = before.replace("return a - b", "return a + b")
    (sample_project / "calc.py").write_text(after, encoding="utf-8")
    assert len(after) == len(before)
    assert run_tests(sample_project, "", 60).ok is True
