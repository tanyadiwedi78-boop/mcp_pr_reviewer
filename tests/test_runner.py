import subprocess

from repair_agent.runner import parse_counts, run_tests


def test_parse_counts_reads_passed_and_failed():
    passed, failed, summary = parse_counts("2 failed, 1 passed in 0.10s")
    assert passed == 1
    assert failed == 2
    assert summary == "2 failed, 1 passed in 0.10s"


def test_parse_counts_counts_errors_as_failures():
    passed, failed, _ = parse_counts("1 error in 0.02s")
    assert passed == 0
    assert failed == 1


def test_parse_counts_handles_empty_output():
    assert parse_counts("") == (0, 0, "")


def test_run_tests_reports_a_passing_suite(sample_project):
    (sample_project / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8"
    )
    result = run_tests(sample_project, "", 60)
    assert result.ok is True
    assert result.passed == 2


def test_run_tests_reports_a_failing_test(sample_project):
    result = run_tests(sample_project, "tests/test_calc.py::test_add", 60)
    assert result.ok is False
    assert result.failed == 1
    assert "assert" in result.output


def test_run_tests_runs_the_whole_suite_without_a_target(sample_project):
    result = run_tests(sample_project, "", 60)
    assert result.failed == 2


def test_run_tests_reports_a_timeout(sample_project, monkeypatch):
    def fake_run(command, cwd=None, capture_output=None, text=None, timeout=None, env=None):
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr("repair_agent.runner.subprocess.run", fake_run)
    result = run_tests(sample_project, "", 5)
    assert result.returncode == 124
    assert "did not finish" in result.output


def test_a_same_size_rewrite_is_seen_by_the_next_run(sample_project):
    before = (sample_project / "calc.py").read_text(encoding="utf-8")
    run_tests(sample_project, "", 60)
    after = before.replace("return a - b", "return a + b")
    (sample_project / "calc.py").write_text(after, encoding="utf-8")
    assert len(after) == len(before)
    assert run_tests(sample_project, "", 60).ok is True
