import json
import os
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol

VALID_KINDS = ("hypothesis", "patch", "stop")


@dataclass(frozen=True)
class Proposal:
    """One thing the model wants the loop to do next."""

    kind: str
    reason: str = ""
    file: str = ""
    function: str = ""
    replacement: str = ""


class Model(Protocol):
    """What the loop needs from any model: a prompt in, one proposal out."""

    def __call__(self, prompt: str) -> Proposal: ...


def load_proposals(rows: list[dict]) -> list[Proposal]:
    """Turn plain dictionaries from a JSON file into proposals."""
    proposals: list[Proposal] = []
    for row in rows:
        proposals.append(
            Proposal(
                kind=str(row.get("kind", "")),
                reason=str(row.get("reason", "")),
                file=str(row.get("file", "")),
                function=str(row.get("function", "")),
                replacement=str(row.get("replacement", "")),
            )
        )
    return proposals


class ScriptedModel:
    """A model that returns prepared proposals in order, for tests and demos."""

    def __init__(self, proposals: list[Proposal]) -> None:
        self.proposals = proposals
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> Proposal:
        """Record the prompt and return the next prepared proposal."""
        self.prompts.append(prompt)
        if not self.proposals:
            raise RuntimeError("the scripted model ran out of proposals")
        return self.proposals.pop(0)


def parse_proposal(text: str) -> Proposal:
    """Read one JSON proposal out of a model reply."""
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError(f"the reply holds no JSON object: {text[:200]!r}")
    try:
        payload = json.loads(text[start:end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"the reply is not valid JSON: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError("the reply must be a JSON object")
    kind = str(payload.get("kind", ""))
    if kind not in VALID_KINDS:
        raise ValueError(f"kind must be one of {VALID_KINDS}, got {kind!r}")
    proposal = Proposal(
        kind=kind,
        reason=str(payload.get("reason", "")),
        file=str(payload.get("file", "")),
        function=str(payload.get("function", "")),
        replacement=str(payload.get("replacement", "")),
    )
    if kind == "patch":
        if not proposal.file or not proposal.function or not proposal.replacement:
            raise ValueError("a patch needs file, function and replacement")
    return proposal


def extract_content(payload: dict[str, Any]) -> str:
    """Return the assistant text from an OpenAI-style or Ollama-style reply."""
    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, str):
            return content
    message = payload.get("message")
    if isinstance(message, dict) and isinstance(message.get("content"), str):
        return message["content"]
    raise ValueError("the reply holds no assistant message")


@dataclass
class HttpChatModel:
    """A model reached over HTTP with the chat-completions wire format."""

    base_url: str
    model_name: str
    api_key: str = ""
    timeout_seconds: int = 120
    post: Callable[..., Any] | None = None

    def __post_init__(self) -> None:
        """Fall back to requests.post when no transport was supplied."""
        if self.post is None:
            # Imported here so a test can inject its own transport without the HTTP stack.
            import requests

            self.post = requests.post

    def __call__(self, prompt: str) -> Proposal:
        """Send the prompt and parse one proposal from the reply."""
        url = self.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
        }
        response = self.post(url, json=body, headers=headers, timeout=self.timeout_seconds)
        if response.status_code != 200:
            raise RuntimeError(f"{self.model_name} returned {response.status_code}: {response.text[:300]}")
        return parse_proposal(extract_content(response.json()))


def local_lfm_model(
    base_url: str | None = None,
    model_name: str | None = None,
    post: Callable[..., Any] | None = None,
) -> HttpChatModel:
    """Return a model for a local llama.cpp or Ollama server, no key needed."""
    address = base_url or os.getenv("REPAIR_LOCAL_BASE_URL") or "http://127.0.0.1:8080/v1"
    name = model_name or os.getenv("REPAIR_LOCAL_MODEL") or "lfm2.5-1.2b"
    return HttpChatModel(base_url=address, model_name=name, post=post)


def cloud_model(
    env: Mapping[str, str] | None = None,
    post: Callable[..., Any] | None = None,
) -> HttpChatModel:
    """Return a free-tier cloud model configured from the environment."""
    source = os.environ if env is None else env
    base_url = source.get("REPAIR_CLOUD_BASE_URL", "")
    model_name = source.get("REPAIR_CLOUD_MODEL", "")
    api_key = source.get("REPAIR_CLOUD_API_KEY", "")
    missing = [name for name, value in (
        ("REPAIR_CLOUD_BASE_URL", base_url),
        ("REPAIR_CLOUD_MODEL", model_name),
        ("REPAIR_CLOUD_API_KEY", api_key),
    ) if not value]
    if missing:
        raise RuntimeError(f"the cloud model needs {', '.join(missing)} in the environment")
    return HttpChatModel(base_url=base_url, model_name=model_name, api_key=api_key, post=post)
