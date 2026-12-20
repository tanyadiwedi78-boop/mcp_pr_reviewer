import pytest

from repair_agent.guardrails import Budget, Limits


def test_spend_step_counts_until_the_ceiling():
    budget = Budget(limits=Limits(max_steps=1))
    budget.spend_step()
    with pytest.raises(RuntimeError, match="step limit"):
        budget.spend_step()


def test_spend_attempt_counts_until_the_ceiling():
    budget = Budget(limits=Limits(max_attempts=2))
    budget.spend_attempt()
    budget.spend_attempt()
    with pytest.raises(RuntimeError, match="attempt limit"):
        budget.spend_attempt()


def test_remember_patch_refuses_the_same_patch_twice():
    budget = Budget(limits=Limits())
    budget.remember_patch("calc.py::add::x")
    with pytest.raises(RuntimeError, match="same patch"):
        budget.remember_patch("calc.py::add::x")


def test_remember_patch_accepts_different_patches():
    budget = Budget(limits=Limits())
    budget.remember_patch("calc.py::add::x")
    budget.remember_patch("calc.py::add::y")
    assert budget.seen_patches == ["calc.py::add::x", "calc.py::add::y"]
