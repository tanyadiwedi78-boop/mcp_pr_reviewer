import json

from repair_agent.cli import main

TARGET = "tests/test_calc.py::test_add"
GOOD_ADD = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a + b\n'


def write_script(path, rows) -> str:
    """Write a proposals file and return its path."""
    path.write_text(json.dumps(rows), encoding="utf-8")
    return str(path)


def test_cli_returns_zero_on_a_fixed_run(sample_project, tmp_path, capsys):
    script = write_script(
        tmp_path / "script.json",
        [
            {"tool": "read_file", "path": "calc.py", "reason": "add subtracts instead of adding"},
            {"tool": "propose_patch", "file": "calc.py", "function": "add", "replacement": GOOD_ADD,
             "reason": "add subtracts instead of adding"},
        ],
    )
    code = main(["--project", str(sample_project), "--test", TARGET, "--script", script, "--yes"])
    out = capsys.readouterr().out
    assert code == 0
    assert "status: fixed" in out
    assert "attempt 1: PASS" in out


def test_cli_returns_one_when_nothing_was_fixed(sample_project, tmp_path):
    (sample_project / "calc.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    script = write_script(tmp_path / "script.json", [{"tool": "list_files", "reason": "look"}])
    assert main(["--project", str(sample_project), "--test", TARGET, "--script", script, "--yes"]) == 1


def test_cli_returns_two_for_a_missing_script(sample_project, tmp_path, capsys):
    code = main(["--project", str(sample_project), "--test", TARGET, "--script", str(tmp_path / "missing.json")])
    assert code == 2
    assert "configuration error" in capsys.readouterr().out
