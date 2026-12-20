import pytest

from repair_agent.model import (
    Proposal,
    ScriptedModel,
    cloud_model,
    extract_content,
    load_proposals,
    local_lfm_model,
    parse_proposal,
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


def test_parse_proposal_reads_a_hypothesis():
    proposal = parse_proposal('{"kind": "hypothesis", "reason": "add subtracts"}')
    assert proposal.kind == "hypothesis"
    assert proposal.reason == "add subtracts"


def test_parse_proposal_reads_a_patch():
    text = 'text before {"kind": "patch", "file": "calc.py", "function": "add", "replacement": "def add():\\n    return 1\\n"} after'
    proposal = parse_proposal(text)
    assert proposal.file == "calc.py"
    assert proposal.function == "add"


def test_parse_proposal_rejects_a_missing_kind():
    with pytest.raises(ValueError, match="kind must be one of"):
        parse_proposal('{"reason": "no kind"}')


def test_parse_proposal_rejects_an_unknown_kind():
    with pytest.raises(ValueError, match="kind must be one of"):
        parse_proposal('{"kind": "rewrite_everything"}')


def test_parse_proposal_rejects_a_patch_without_a_replacement():
    with pytest.raises(ValueError, match="needs file, function and replacement"):
        parse_proposal('{"kind": "patch", "file": "calc.py", "function": "add"}')


def test_parse_proposal_rejects_text_without_json():
    with pytest.raises(ValueError, match="no JSON object"):
        parse_proposal("I think the bug is in add.")


def test_parse_proposal_rejects_broken_json():
    with pytest.raises(ValueError, match="not valid JSON"):
        parse_proposal('{"kind": "patch", "file":}')


def test_extract_content_reads_the_openai_shape():
    payload = {"choices": [{"message": {"content": "hello"}}]}
    assert extract_content(payload) == "hello"


def test_extract_content_reads_the_ollama_shape():
    assert extract_content({"message": {"content": "hello"}}) == "hello"


def test_extract_content_rejects_an_empty_reply():
    with pytest.raises(ValueError, match="no assistant message"):
        extract_content({"choices": []})


def test_http_model_sends_the_prompt_and_parses_the_reply():
    calls: list[dict] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        return FakeResponse(200, {"choices": [{"message": {"content": '{"kind": "stop", "reason": "done"}'}}]})

    model = local_lfm_model(base_url="http://127.0.0.1:9999/v1", model_name="lfm", post=fake_post)
    proposal = model("please fix it")
    assert proposal.kind == "stop"
    assert calls[0]["url"] == "http://127.0.0.1:9999/v1/chat/completions"
    assert calls[0]["json"]["model"] == "lfm"
    assert calls[0]["json"]["messages"][0]["content"] == "please fix it"
    assert calls[0]["timeout"] == 120


def test_http_model_raises_on_a_bad_status():
    def fake_post(url, json=None, headers=None, timeout=None):
        return FakeResponse(429, {}, text="rate limited")

    model = local_lfm_model(post=fake_post)
    with pytest.raises(RuntimeError, match="429"):
        model("hello")


def test_http_model_sends_no_authorization_for_a_local_model():
    seen: list[dict] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.append(headers)
        return FakeResponse(200, {"choices": [{"message": {"content": '{"kind": "stop"}'}}]})

    local_lfm_model(post=fake_post)("hello")
    assert "Authorization" not in seen[0]


def test_cloud_model_sends_the_api_key():
    seen: list[dict] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.append(headers)
        return FakeResponse(200, {"choices": [{"message": {"content": '{"kind": "stop"}'}}]})

    env = {
        "REPAIR_CLOUD_BASE_URL": "https://example.invalid/v1",
        "REPAIR_CLOUD_MODEL": "free-model",
        "REPAIR_CLOUD_API_KEY": "secret",
    }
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
    assert model.model_name == "lfm2.5-1.2b"


def test_scripted_model_returns_proposals_in_order():
    model = ScriptedModel([Proposal(kind="hypothesis", reason="a"), Proposal(kind="stop")])
    assert model("first").reason == "a"
    assert model("second").kind == "stop"


def test_scripted_model_raises_when_it_runs_out():
    with pytest.raises(RuntimeError, match="ran out"):
        ScriptedModel([])("prompt")


def test_load_proposals_reads_rows():
    proposals = load_proposals([{"kind": "patch", "file": "a.py", "function": "f", "replacement": "x"}])
    assert proposals[0].file == "a.py"
