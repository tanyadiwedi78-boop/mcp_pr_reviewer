import repair_agent.runner as runner

from repair_agent import scorer


def result(passed: int = 0, failed: int = 0, errors: int = 0, output: str = "") -> runner.TestResult:
    """Build a test result with the counts a test needs."""
    return runner.TestResult(returncode=1 if (failed or errors) else 0, passed=passed, failed=failed, errors=errors, summary="", output=output)


def test_everything_passing_is_pass():
    assert scorer.verdict(result(failed=2), result(passed=3)) == scorer.PASS


def test_fewer_failures_is_closer():
    assert scorer.verdict(result(passed=1, failed=3), result(passed=2, failed=1)) == scorer.CLOSER


def test_more_failures_is_worse():
    assert scorer.verdict(result(passed=1, failed=1), result(passed=1, failed=3)) == scorer.WORSE


def test_a_new_import_error_is_worse():
    before = result(passed=1, failed=2)
    after = result(passed=0, failed=0, errors=1, output="ImportError: no module named calc")
    assert scorer.verdict(before, after) == scorer.WORSE


def test_an_import_error_that_was_already_there_is_not_new():
    before = result(errors=1, output="ImportError: no module named calc")
    after = result(passed=1, failed=1, output="ImportError: no module named calc")
    assert scorer.verdict(before, after) == scorer.CLOSER


def test_more_passing_tests_with_the_same_failures_is_closer():
    assert scorer.verdict(result(passed=1, failed=2), result(passed=2, failed=2)) == scorer.CLOSER


def test_no_change_is_worse():
    assert scorer.verdict(result(passed=1, failed=2), result(passed=1, failed=2)) == scorer.WORSE


def test_explain_says_something_for_every_state():
    for state in (scorer.PASS, scorer.CLOSER, scorer.WORSE):
        assert scorer.explain(state)
