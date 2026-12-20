import sys
from pathlib import Path

import pytest

from repair_agent.guardrails import Limits
from repair_agent.loop import run_repair
from repair_agent.mcp_client import REQUIRED_TOOLS, McpToolbox, McpTools, parse_exit_code, server_environment
from repair_agent.model import Proposal, ScriptedModel

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures" / "repair_server.py"
REPO = HERE.parent
TARGET = "tests/test_calc.py::test_add"
GOOD_PATCH = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a + b\n'


def fixture_toolbox(workspace: Path) -> McpToolbox:
    """Point an MCP client at the fixture repair server for one workspace."""
    env = server_environment({"REPAIR_WORKSPACE": str(workspace)})
    return McpToolbox(command=sys.executable, args=[str(FIXTURE)], env=env, timeout_seconds=120)


def her_toolbox() -> McpToolbox:
    """Point an MCP client at her own mcp_server.py."""
    env = server_environment({"GITHUB_TOKEN": "fake", "NOTION_TOKEN": "fake", "NOTION_PAGE_ID": "fake"})
    return McpToolbox(command=sys.executable, args=[str(REPO / "mcp_server.py")], env=env, timeout_seconds=120)


def test_fixture_server_lists_the_repair_tools(sample_project):
    toolbox = fixture_toolbox(sample_project)
    names = {tool["name"] for tool in toolbox.list_tools()}
    assert names == set(REQUIRED_TOOLS)


def test_mcp_tools_reads_a_file_through_the_server(sample_project):
    tools = McpTools(toolbox=fixture_toolbox(sample_project), timeout_seconds=60)
    assert "return a - b" in tools.read("calc.py")


def test_mcp_tools_lists_sources_through_the_server(sample_project):
    tools = McpTools(toolbox=fixture_toolbox(sample_project), timeout_seconds=60)
    assert "calc.py" in tools.sources()


def test_mcp_tools_writes_a_file_through_the_server(sample_project):
    tools = McpTools(toolbox=fixture_toolbox(sample_project), timeout_seconds=60)
    tools.write("calc.py", "def add(a: int, b: int) -> int:\n    return a + b\n")
    assert "return a + b" in (sample_project / "calc.py").read_text(encoding="utf-8")


def test_mcp_tools_runs_the_target_test_through_the_server(sample_project):
    tools = McpTools(toolbox=fixture_toolbox(sample_project), timeout_seconds=60)
    result = tools.run(TARGET)
    assert result.ok is False
    assert result.failed == 1


def test_mcp_tools_reports_the_tools_her_server_lacks():
    tools = McpTools(toolbox=her_toolbox(), timeout_seconds=60)
    assert tools.missing() == list(REQUIRED_TOOLS)


def test_mcp_tools_refuses_to_run_when_a_tool_is_missing():
    tools = McpTools(toolbox=her_toolbox(), timeout_seconds=60)
    with pytest.raises(RuntimeError, match="does not expose"):
        tools.sources()


def test_her_server_lists_its_two_tools():
    names = {tool["name"] for tool in her_toolbox().list_tools()}
    assert names == {"get_github_pr_diff", "save_to_notion"}


def test_her_server_reads_the_guidelines_resource():
    text = her_toolbox().read_resource("guidelines://python-standards")
    assert "Never hardcode API keys" in text


def test_parse_exit_code_reads_the_first_line():
    assert parse_exit_code("exit=1\n1 failed in 0.01s") == 1


def test_parse_exit_code_rejects_a_reply_without_one():
    with pytest.raises(ValueError, match="exit=<code>"):
        parse_exit_code("1 failed in 0.01s")


def test_the_loop_runs_over_mcp(sample_project):
    model = ScriptedModel(
        [
            Proposal(kind="hypothesis", reason="add subtracts instead of adding"),
            Proposal(kind="patch", file="calc.py", function="add", replacement=GOOD_PATCH),
        ]
    )

    def tools_for(workspace: Path) -> McpTools:
        return McpTools(toolbox=fixture_toolbox(workspace), timeout_seconds=60)

    report = run_repair(sample_project, TARGET, model, lambda diff: True, Limits(max_attempts=2, timeout_seconds=60), tools_for)
    assert report.status == "fixed"
    assert report.workspace.startswith("mcp:")
