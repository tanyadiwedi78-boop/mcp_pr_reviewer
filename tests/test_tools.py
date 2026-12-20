import pytest

from repair_agent.tools import DirectTools


def test_direct_tools_lists_sources(sample_project):
    tools = DirectTools(workspace=sample_project, timeout_seconds=60)
    assert "calc.py" in tools.sources()


def test_direct_tools_reads_a_file(sample_project):
    tools = DirectTools(workspace=sample_project, timeout_seconds=60)
    assert "return a - b" in tools.read("calc.py")


def test_direct_tools_writes_a_file(sample_project):
    tools = DirectTools(workspace=sample_project, timeout_seconds=60)
    tools.write("calc.py", "def add(a: int, b: int) -> int:\n    return a + b\n")
    assert "return a + b" in tools.read("calc.py")


def test_direct_tools_refuses_a_test_file(sample_project):
    tools = DirectTools(workspace=sample_project, timeout_seconds=60)
    with pytest.raises(ValueError, match="does not edit tests"):
        tools.write("tests/test_calc.py", "def test_add():\n    assert True\n")


def test_direct_tools_runs_the_suite(sample_project):
    tools = DirectTools(workspace=sample_project, timeout_seconds=60)
    result = tools.run("")
    assert result.ok is False
    assert result.failed == 2


def test_direct_tools_location_is_the_workspace(sample_project):
    tools = DirectTools(workspace=sample_project, timeout_seconds=60)
    assert tools.location() == str(sample_project)
