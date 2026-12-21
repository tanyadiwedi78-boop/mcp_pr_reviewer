from pathlib import Path
from types import SimpleNamespace

from repair_agent import memory


def test_the_key_is_stable_and_per_project(tmp_path):
    one = tmp_path / "one"
    two = tmp_path / "two"
    assert memory.repo_key(one) == memory.repo_key(one)
    assert memory.repo_key(one) != memory.repo_key(two)


def test_a_note_is_saved_and_read_back(tmp_path):
    made = memory.load(tmp_path / "proj", tmp_path / "mem")
    made.note_fix(file="calc.py", function="add", target="tests/test_calc.py::test_add")
    again = memory.load(tmp_path / "proj", tmp_path / "mem")
    assert again.facts["fixes"][0]["function"] == "add"


def test_a_target_is_saved_and_not_repeated(tmp_path):
    made = memory.load(tmp_path / "proj", tmp_path / "mem")
    made.note_target("tests/test_calc.py::test_add")
    made.note_target("tests/test_calc.py::test_add")
    assert memory.load(tmp_path / "proj", tmp_path / "mem").facts["targets"] == ["tests/test_calc.py::test_add"]


def test_the_same_fix_is_not_written_twice(tmp_path):
    made = memory.load(tmp_path / "proj", tmp_path / "mem")
    made.note_fix(file="calc.py", function="add", target="t")
    made.note_fix(file="calc.py", function="add", target="t")
    assert len(made.facts["fixes"]) == 1


def test_an_empty_memory_adds_no_prompt_line(tmp_path):
    made = memory.load(tmp_path / "proj", tmp_path / "mem")
    assert memory.prompt_line(made) == ""


def test_a_fix_becomes_one_prompt_line(tmp_path):
    made = memory.load(tmp_path / "proj", tmp_path / "mem")
    made.note_fix(file="calc.py", function="add", target="t")
    line = memory.prompt_line(made)
    assert "add in calc.py" in line
    assert "\n" not in line


def report(status, attempts):
    """A stand-in for a repair report."""
    return SimpleNamespace(status=status, attempts=attempts)


def attempt(number=1, file="calc.py", function="add"):
    """A stand-in for one patch attempt."""
    return SimpleNamespace(number=number, file=file, function=function)


def test_only_a_fixed_run_is_remembered(tmp_path):
    made = memory.load(tmp_path / "proj", tmp_path / "mem")
    memory.remember(report("stopped", [attempt()]), made, "t")
    memory.remember(report("rejected", [attempt()]), made, "t")
    assert made.facts == {}


def test_a_fixed_run_remembers_the_function_it_fixed(tmp_path):
    made = memory.load(tmp_path / "proj", tmp_path / "mem")
    memory.remember(report("fixed", [attempt()]), made, "t")
    assert made.facts["fixes"] == [{"file": "calc.py", "function": "add", "target": "t"}]


def test_a_fixed_run_with_no_attempt_is_not_remembered(tmp_path):
    made = memory.load(tmp_path / "proj", tmp_path / "mem")
    memory.remember(report("fixed", []), made, "t")
    assert made.facts == {}
