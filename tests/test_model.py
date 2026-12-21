import pytest

from repair_agent.model import (
    ScriptedModel,
    ToolCall,
    cloud_model,
    extract_content,
    load_calls,
    local_lfm_model,
    parse_call,
)


class FakeResponse:
    """Stand-in for an HTTP response."""

    def __init__(self, status_code: int, payload: dict, text: str = "") -> None:
        self.status_code = status_code
        self.payload = payload
        self.text = text

    def json(self) -> dict:
        """Return the decoded body."""
        return self.payload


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


def test_extract_content_reads_the_openai_shape():
    assert extract_content({"choices": [{"message": {"content": "hello"}}]}) == "hello"


def test_extract_content_reads_the_ollama_shape():
    assert extract_content({"message": {"content": "hello"}}) == "hello"


def test_extract_content_rejects_an_empty_reply():
    with pytest.raises(ValueError, match="no assistant message"):
        extract_content({"choices": []})


def test_http_model_sends_the_prompt_and_parses_the_reply():
    calls: list[dict] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "json": json, "headers": headers})
        return FakeResponse(200, {"choices": [{"message": {"content": '{"tool": "list_files", "reason": "look"}'}}]})

    model = local_lfm_model(base_url="http://127.0.0.1:9999/v1", model_name="lfm", post=fake_post)
    call = model("please fix it")
    assert call.tool == "list_files"
    assert calls[0]["url"] == "http://127.0.0.1:9999/v1/chat/completions"
    assert calls[0]["json"]["messages"][0]["content"] == "please fix it"
    assert "Authorization" not in calls[0]["headers"]


def test_http_model_raises_on_a_bad_status():
    def fake_post(url, json=None, headers=None, timeout=None):
        return FakeResponse(429, {}, text="rate limited")

    with pytest.raises(RuntimeError, match="429"):
        local_lfm_model(post=fake_post)("hello")


def test_cloud_model_sends_the_api_key():
    seen: list[dict] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.append(headers)
        return FakeResponse(200, {"choices": [{"message": {"content": '{"tool": "list_files"}'}}]})

    env = {"REPAIR_CLOUD_BASE_URL": "https://example.invalid/v1", "REPAIR_CLOUD_MODEL": "free", "REPAIR_CLOUD_API_KEY": "secret"}
    cloud_model(env=env, post=fake_post)("hello")
    assert seen[0]["Authorization"] == "Bearer secret"


def test_cloud_model_names_what_is_missing():
    with pytest.raises(RuntimeError, match="REPAIR_CLOUD_BASE_URL"):
        cloud_model(env={})


def test_local_model_defaults_to_the_llama_cpp_port(monkeypatch):
    monkeypatch.delenv("REPAIR_LOCAL_BASE_URL", raising=False)
    monkeypatch.delenv("REPAIR_LOCAL_MODEL", raising=False)
    model = local_lfm_model()
    assert model.base_url == "http://127.0.0.1:8080/v1"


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
