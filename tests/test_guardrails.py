import pytest

from repair_agent.guardrails import Budget, Limits, check_write


def test_spend_step_stops_at_the_ceiling():
    budget = Budget(limits=Limits(max_steps=1))
    budget.spend_step()
    with pytest.raises(RuntimeError, match="step limit"):
        budget.spend_step()


def test_spend_attempt_stops_at_the_ceiling():
    budget = Budget(limits=Limits(max_attempts=2))
    budget.spend_attempt()
    budget.spend_attempt()
    with pytest.raises(RuntimeError, match="attempt limit"):
        budget.spend_attempt()


def test_the_same_patch_is_refused_twice():
    budget = Budget(limits=Limits())
    budget.remember_patch("calc.py::add::x")
    with pytest.raises(RuntimeError, match="same patch"):
        budget.remember_patch("calc.py::add::x")


def test_check_write_accepts_a_module():
    check_write("calc.py")


def test_check_write_refuses_a_test_file():
    with pytest.raises(ValueError, match="does not edit tests"):
        check_write("tests/test_calc.py")


def test_check_write_refuses_a_non_python_file():
    with pytest.raises(ValueError, match="only edits Python files"):
        check_write("notes.txt")
