import pytest

from repair_agent import client
from repair_agent.model import (
    ChatModel,
    ScriptedModel,
    ToolCall,
    chat_model,
    load_calls,
    parse_call,
)


def test_parse_call_reads_a_read():
    call = parse_call('{"tool": "read_file", "path": "calc.py", "reason": "look"}')
    assert call.tool == "read_file"
    assert call.path == "calc.py"
    assert call.reason == "look"


def test_parse_call_reads_a_patch():
    text = 'before {"tool": "propose_patch", "file": "calc.py", "function": "add", "replacement": "def add():\\n    return 1\\n"} after'
    call = parse_call(text)
    assert call.file == "calc.py"
    assert call.function == "add"


def test_parse_call_rejects_an_unknown_tool():
    with pytest.raises(ValueError, match="tool must be one of"):
        parse_call('{"tool": "rewrite_everything"}')


def test_parse_call_rejects_a_read_without_a_path():
    with pytest.raises(ValueError, match="read_file needs a path"):
        parse_call('{"tool": "read_file"}')


def test_parse_call_rejects_a_patch_without_a_replacement():
    with pytest.raises(ValueError, match="propose_patch needs"):
        parse_call('{"tool": "propose_patch", "file": "calc.py", "function": "add"}')


def test_parse_call_rejects_text_without_json():
    with pytest.raises(ValueError, match="no JSON object"):
        parse_call("I think the bug is in add.")


def test_parse_call_rejects_broken_json():
    with pytest.raises(ValueError, match="not valid JSON"):
        parse_call('{"tool": "read_file", "path":}')


def test_chat_model_parses_the_reply_and_names_the_provider():
    providers = [client.openrouter("or-model")]

    def transport(provider, prompt):
        return 200, '{"choices": [{"message": {"content": "{\\"tool\\": \\"list_files\\"}"}}]}'

    model = ChatModel(providers=providers, transport=transport)
    call = model("please fix it")
    assert call.tool == "list_files"
    assert model.answered_by == "openrouter"


def test_chat_model_fails_over_and_reports_who_answered():
    providers = [client.openrouter("or-model"), client.groq("groq-model")]

    def transport(provider, prompt):
        if provider.name == "openrouter":
            return 429, "slow down"
        return 200, '{"choices": [{"message": {"content": "{\\"tool\\": \\"run_tests\\"}"}}]}'

    model = ChatModel(providers=providers, transport=transport)
    assert model("prompt").tool == "run_tests"
    assert model.answered_by == "groq"


def test_chat_model_reads_the_chain_from_the_environment():
    model = chat_model({"OPENROUTER_API_KEY": "key", "REPAIR_OPENROUTER_MODEL": "or-model"})
    assert [provider.name for provider in model.providers] == ["openrouter"]


def test_scripted_model_returns_calls_in_order():
    model = ScriptedModel([ToolCall(tool="list_files", reason="a"), ToolCall(tool="run_tests")])
    assert model("first").reason == "a"
    assert model("second").tool == "run_tests"


def test_scripted_model_raises_when_it_runs_out():
    with pytest.raises(RuntimeError, match="ran out"):
        ScriptedModel([])("prompt")


def test_load_calls_reads_rows():
    calls = load_calls([{"tool": "propose_patch", "file": "a.py", "function": "f", "replacement": "x"}])
    assert calls[0].file == "a.py"
