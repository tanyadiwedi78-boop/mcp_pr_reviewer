import json
import os
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol

TOOL_NAMES = ("list_files", "read_file", "run_tests", "propose_patch")


@dataclass(frozen=True)
class ToolCall:
    """One tool the model asked for, with the reason it gave for asking."""

    tool: str
    reason: str = ""
    path: str = ""
    target: str = ""
    file: str = ""
    function: str = ""
    replacement: str = ""


class Model(Protocol):
    """What the loop needs from any model: a prompt in, one tool call out."""

    def __call__(self, prompt: str) -> ToolCall: ...


class ScriptedModel:
    """A model that returns prepared tool calls in order."""

    def __init__(self, calls: list[ToolCall]) -> None:
        self.calls = calls
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> ToolCall:
        """Record the prompt and return the next prepared call."""
        self.prompts.append(prompt)
        if not self.calls:
            raise RuntimeError("the scripted model ran out of calls")
        return self.calls.pop(0)


def load_calls(rows: list[dict]) -> list[ToolCall]:
    """Turn plain dictionaries from a JSON file into tool calls."""
    calls: list[ToolCall] = []
    for row in rows:
        calls.append(
            ToolCall(
                tool=str(row.get("tool", "")),
                reason=str(row.get("reason", "")),
                path=str(row.get("path", "")),
                target=str(row.get("target", "")),
                file=str(row.get("file", "")),
                function=str(row.get("function", "")),
                replacement=str(row.get("replacement", "")),
            )
        )
    return calls


def parse_call(text: str) -> ToolCall:
    """Read one JSON tool call out of a model reply."""
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError(f"the reply holds no JSON object: {text[:200]!r}")
    try:
        payload = json.loads(text[start:end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"the reply is not valid JSON: {error}") from error
    tool = str(payload.get("tool", ""))
    if tool not in TOOL_NAMES:
        raise ValueError(f"tool must be one of {TOOL_NAMES}, got {tool!r}")
    call = ToolCall(
        tool=tool,
        reason=str(payload.get("reason", "")),
        path=str(payload.get("path", "")),
        target=str(payload.get("target", "")),
        file=str(payload.get("file", "")),
        function=str(payload.get("function", "")),
        replacement=str(payload.get("replacement", "")),
    )
    if tool == "read_file" and not call.path:
        raise ValueError("read_file needs a path")
    if tool == "propose_patch" and not (call.file and call.function and call.replacement):
        raise ValueError("propose_patch needs file, function and replacement")
    return call


def extract_content(payload: dict[str, Any]) -> str:
    """Return the assistant text from an OpenAI-style or Ollama-style reply."""
    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        content = (choices[0].get("message") or {}).get("content")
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
            # Imported here so a test can inject its own transport.
            import requests

            self.post = requests.post

    def __call__(self, prompt: str) -> ToolCall:
        """Send the prompt and parse one tool call from the reply."""
        url = self.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = {"model": self.model_name, "messages": [{"role": "user", "content": prompt}], "temperature": 0}
        response = self.post(url, json=body, headers=headers, timeout=self.timeout_seconds)
        if response.status_code != 200:
            raise RuntimeError(f"{self.model_name} returned {response.status_code}: {response.text[:300]}")
        return parse_call(extract_content(response.json()))


def local_lfm_model(base_url: str | None = None, model_name: str | None = None, post: Callable[..., Any] | None = None) -> HttpChatModel:
    """Return a model for a local llama.cpp or Ollama server, no key needed."""
    address = base_url or os.getenv("REPAIR_LOCAL_BASE_URL") or "http://127.0.0.1:8080/v1"
    name = model_name or os.getenv("REPAIR_LOCAL_MODEL") or "lfm2.5-1.2b"
    return HttpChatModel(base_url=address, model_name=name, post=post)


def cloud_model(env: Mapping[str, str] | None = None, post: Callable[..., Any] | None = None) -> HttpChatModel:
    """Return a free-tier cloud model configured from the environment."""
    source = os.environ if env is None else env
    base_url = source.get("REPAIR_CLOUD_BASE_URL", "")
    model_name = source.get("REPAIR_CLOUD_MODEL", "")
    api_key = source.get("REPAIR_CLOUD_API_KEY", "")
    if not (base_url and model_name and api_key):
        raise RuntimeError("the cloud model needs REPAIR_CLOUD_BASE_URL, REPAIR_CLOUD_MODEL and REPAIR_CLOUD_API_KEY")
    return HttpChatModel(base_url=base_url, model_name=model_name, api_key=api_key, post=post)
