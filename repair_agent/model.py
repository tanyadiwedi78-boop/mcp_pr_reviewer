import json
from dataclasses import dataclass
from typing import Callable, List, Mapping, Optional, Protocol, Tuple

from repair_agent import client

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

    def __init__(self, calls: List[ToolCall]) -> None:
        self.calls = calls
        self.prompts: List[str] = []

    def __call__(self, prompt: str) -> ToolCall:
        """Record the prompt and return the next prepared call."""
        self.prompts.append(prompt)
        if not self.calls:
            raise RuntimeError("the scripted model ran out of calls")
        return self.calls.pop(0)


class ReplayModel:
    """A model that answers from a recording first, then asks the live model."""

    def __init__(self, recorded: List[ToolCall], live: Model) -> None:
        self.recorded = recorded
        self.live = live
        self.replayed = 0

    def __call__(self, prompt: str) -> ToolCall:
        """Return the next recorded call, or ask the live model once the recording runs out."""
        if self.recorded:
            self.replayed += 1
            return self.recorded.pop(0)
        return self.live(prompt)


@dataclass
class ChatModel:
    """The model the loop uses: one prompt in, one tool call out, whichever provider answered."""

    providers: List[client.Provider]
    transport: Optional[Callable[[client.Provider, str], Tuple[int, str]]] = None
    answered_by: str = ""

    def __call__(self, prompt: str) -> ToolCall:
        """Ask the provider chain and parse one tool call from the reply."""
        transport = self.transport or client.post_json
        text, name = client.ask(prompt, self.providers, transport)
        self.answered_by = name
        return parse_call(text)


def chat_model(env: Optional[Mapping[str, str]] = None) -> ChatModel:
    """The model backed by the provider chain from the environment."""
    return ChatModel(providers=client.providers_from_env(env))


def load_calls(rows: List[dict]) -> List[ToolCall]:
    """Turn plain dictionaries from a JSON file into tool calls."""
    calls: List[ToolCall] = []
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
