import json

import pytest

from repair_agent import client

OPENROUTER_KEY = {"OPENROUTER_API_KEY": "or-key", "REPAIR_OPENROUTER_MODEL": "or-model"}
GROQ_KEY = {"GROQ_API_KEY": "groq-key", "REPAIR_GROQ_MODEL": "groq-model"}


def body(text):
    """A provider reply holding one assistant message."""
    return json.dumps({"choices": [{"message": {"content": text}}]})


def transport_from(statuses):
    """A transport that answers the given statuses in order and records the providers."""
    seen = []

    def transport(provider, prompt):
        seen.append(provider.name)
        status = statuses[len(seen) - 1]
        if status != 200:
            return status, "error body"
        return 200, body('{"tool": "list_files"}')

    transport.seen = seen
    return transport


def test_openrouter_comes_first_then_groq():
    chain = client.providers_from_env({**OPENROUTER_KEY, **GROQ_KEY})
    assert [provider.name for provider in chain] == ["openrouter", "groq"]


def test_a_local_server_is_last_in_the_chain():
    chain = client.providers_from_env({**OPENROUTER_KEY, "REPAIR_LOCAL_BASE_URL": "http://127.0.0.1:8080/v1",
                                       "REPAIR_LOCAL_MODEL": "lfm"})
    assert [provider.name for provider in chain] == ["openrouter", "local"]


def test_no_provider_configured_names_what_to_set():
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        client.providers_from_env({})


def test_a_configured_provider_needs_a_model():
    with pytest.raises(RuntimeError, match="REPAIR_OPENROUTER_MODEL"):
        client.providers_from_env({"OPENROUTER_API_KEY": "or-key"})


def test_a_429_moves_to_the_next_provider():
    chain = client.providers_from_env({**OPENROUTER_KEY, **GROQ_KEY})
    transport = transport_from([429, 200])
    text, name = client.ask("prompt", chain, transport)
    assert name == "groq"
    assert transport.seen == ["openrouter", "groq"]


def test_a_rejected_key_moves_on_instead_of_stopping():
    chain = client.providers_from_env({**OPENROUTER_KEY, **GROQ_KEY})
    transport = transport_from([401, 200])
    _, name = client.ask("prompt", chain, transport)
    assert name == "groq"


def test_a_bad_request_stops_at_the_provider_that_refused():
    chain = client.providers_from_env({**OPENROUTER_KEY, **GROQ_KEY})
    transport = transport_from([400, 200])
    with pytest.raises(RuntimeError, match="openrouter returned 400"):
        client.ask("prompt", chain, transport)


def test_every_provider_failing_names_them_all():
    chain = client.providers_from_env({**OPENROUTER_KEY, **GROQ_KEY})
    with pytest.raises(RuntimeError, match="openrouter returned 429; groq returned 429"):
        client.ask("prompt", chain, transport_from([429, 429]))


def test_the_first_provider_answering_wins():
    chain = client.providers_from_env({**OPENROUTER_KEY, **GROQ_KEY})
    transport = transport_from([200])
    _, name = client.ask("prompt", chain, transport)
    assert name == "openrouter"
    assert transport.seen == ["openrouter"]


def test_the_body_is_one_user_message_at_temperature_zero():
    provider = client.openrouter("or-model")
    sent = provider.body("fix this")
    assert sent["messages"] == [{"role": "user", "content": "fix this"}]
    assert sent["temperature"] == 0
    assert sent["model"] == "or-model"


def test_headers_carry_the_key_only_when_there_is_one():
    assert client.openrouter("m").headers("secret")["Authorization"] == "Bearer secret"
    assert "Authorization" not in client.local_lfm("http://127.0.0.1:8080/v1", "lfm").headers("")


def test_reply_text_reads_the_openai_shape():
    assert client.reply_text(body("hello")) == "hello"


def test_reply_text_reads_the_ollama_shape():
    assert client.reply_text('{"message": {"content": "hello"}}') == "hello"


def test_reply_text_rejects_a_body_with_no_message():
    with pytest.raises(RuntimeError, match="no assistant message"):
        client.reply_text('{"choices": []}')


def test_reply_text_rejects_a_body_that_is_not_json():
    with pytest.raises(RuntimeError, match="not JSON"):
        client.reply_text("<html>oops</html>")


def test_post_json_needs_the_key_in_the_environment():
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        client.post_json(client.openrouter("m"), "prompt", env={})
