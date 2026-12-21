"""The few places a run writes itself down, so the loop stays readable."""
from typing import Any, Optional

from repair_agent.model import ToolCall
from repair_agent.session import Session


def model_call(session: Optional[Session], step: int, call: ToolCall) -> None:
    """Record one tool call the model asked for."""
    if session is None:
        return
    session.record("model_call", step=step, call={
        "tool": call.tool, "reason": call.reason, "path": call.path, "target": call.target,
        "file": call.file, "function": call.function, "replacement": call.replacement,
    })


def tool_result(session: Optional[Session], step: int, tool: str, summary: str) -> None:
    """Record what a read tool returned, in one line."""
    if session is None:
        return
    session.record("tool_result", step=step, tool=tool, summary=summary[:400])


def patch(session: Optional[Session], attempt: Any) -> None:
    """Record one patch attempt and its verdict."""
    if session is None:
        return
    session.record("patch", number=attempt.number, file=attempt.file,
                   function=attempt.function, state=attempt.state, summary=attempt.summary)


def finished(session: Optional[Session], status: str, reason: str) -> None:
    """Record how the run ended."""
    if session is None:
        return
    session.record("finished", status=status, reason=reason)
