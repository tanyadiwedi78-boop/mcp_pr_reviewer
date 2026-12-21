"""The one place that talks to a model provider, in the shape her extraction client uses.

One HTTP request per call, no SDK, no hidden retries. Providers are tried in order, and a
429, a 5xx, a rejected key or a missing model moves to the next one instead of stopping the
run. The loop only ever calls ask() and never learns which provider answered.

Adding a provider is one builder function here and one line in providers_from_env.
"""
import json
import os
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple
from urllib.request import Request, urlopen

FAILOVER_STATUSES = (401, 403, 404, 429, 500, 502, 503, 504)
MAX_ERROR_CHARS = 300


@dataclass(frozen=True)
class Provider:
    """One provider: where it is, which model, and where its key lives."""

    name: str
    base_url: str
    model: str
    key_env: str = ""
    timeout_seconds: int = 120

    def headers(self, key: str) -> Dict[str, str]:
        """The request headers for this provider."""
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        return headers

    def body(self, prompt: str) -> Dict[str, Any]:
        """The chat-completions body: one user message, temperature zero."""
        return {"model": self.model, "messages": [{"role": "user", "content": prompt}], "temperature": 0}


def openrouter(model: str) -> Provider:
    """OpenRouter, first in the chain."""
    if not model:
        raise RuntimeError("OpenRouter is configured but REPAIR_OPENROUTER_MODEL is empty")
    return Provider(name="openrouter", base_url="https://openrouter.ai/api/v1",
                    model=model, key_env="OPENROUTER_API_KEY")


def groq(model: str) -> Provider:
    """Groq, the first fallback when OpenRouter answers 429."""
    if not model:
        raise RuntimeError("Groq is configured but REPAIR_GROQ_MODEL is empty")
    return Provider(name="groq", base_url="https://api.groq.com/openai/v1",
                    model=model, key_env="GROQ_API_KEY")


def local_lfm(base_url: str, model: str) -> Provider:
    """A local llama.cpp or Ollama server, which needs no key."""
    if not model:
        raise RuntimeError("a local server is configured but REPAIR_LOCAL_MODEL is empty")
    return Provider(name="local", base_url=base_url.rstrip("/"), model=model, key_env="")


def providers_from_env(env: Optional[Mapping[str, str]] = None) -> List[Provider]:
    """The chain to try, in order: OpenRouter, Groq, then a local server if one is set."""
    source = os.environ if env is None else env
    chain: List[Provider] = []
    if source.get("OPENROUTER_API_KEY"):
        chain.append(openrouter(source.get("REPAIR_OPENROUTER_MODEL", "")))
    if source.get("GROQ_API_KEY"):
        chain.append(groq(source.get("REPAIR_GROQ_MODEL", "")))
    if source.get("REPAIR_LOCAL_BASE_URL"):
        chain.append(local_lfm(source["REPAIR_LOCAL_BASE_URL"], source.get("REPAIR_LOCAL_MODEL", "")))
    if not chain:
        raise RuntimeError("no model provider is configured: set OPENROUTER_API_KEY, "
                           "GROQ_API_KEY or REPAIR_LOCAL_BASE_URL")
    return chain


def post_json(provider: Provider, prompt: str, env: Optional[Mapping[str, str]] = None) -> Tuple[int, str]:
    """One request to one provider, returning the status and the body text."""
    source = os.environ if env is None else env
    key = source.get(provider.key_env, "") if provider.key_env else ""
    if provider.key_env and not key:
        raise RuntimeError(provider.name + " needs " + provider.key_env + " in the environment")
    url = provider.base_url.rstrip("/") + "/chat/completions"
    request = Request(url, data=json.dumps(provider.body(prompt)).encode("utf-8"),
                      headers=provider.headers(key), method="POST")
    try:
        with urlopen(request, timeout=provider.timeout_seconds) as response:
            return int(response.status), response.read().decode("utf-8", "replace")
    except Exception as error:  # an HTTP error carries the status and the body
        status = getattr(error, "code", 0)
        if not status:
            raise
        return int(status), error.read().decode("utf-8", "replace")


def reply_text(body: str) -> str:
    """The assistant text out of an OpenAI-style or Ollama-style body."""
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as error:
        raise RuntimeError("the reply is not JSON: " + str(error)) from None
    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        content = (choices[0].get("message") or {}).get("content")
        if isinstance(content, str):
            return content
    message = payload.get("message")
    if isinstance(message, dict) and isinstance(message.get("content"), str):
        return message["content"]
    raise RuntimeError("the reply holds no assistant message")


def ask(prompt: str, providers: List[Provider],
        transport: Callable[[Provider, str], Tuple[int, str]] = post_json) -> Tuple[str, str]:
    """Ask each provider in order and return the reply with the name of the one that answered."""
    problems: List[str] = []
    for provider in providers:
        status, body = transport(provider, prompt)
        if status == 200:
            return reply_text(body), provider.name
        problems.append(provider.name + " returned " + str(status))
        if status in FAILOVER_STATUSES:
            continue
        raise RuntimeError(provider.name + " returned " + str(status) + ": " + body[:MAX_ERROR_CHARS])
    raise RuntimeError("no provider answered: " + "; ".join(problems))
