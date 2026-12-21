"""Answer questions about a finished run from its session file. No model, no re-run."""
from typing import Callable, List

from repair_agent.session import Session

PROMPT = "Ask about this run, or press enter to stop."


def attempts(session: Session) -> str:
    """Every patch attempt with its verdict."""
    rows = session.of_kind("patch")
    if not rows:
        return "No patch was tried."
    lines: List[str] = []
    for row in rows:
        lines.append("attempt " + str(row.get("number")) + ": " + str(row.get("state"))
                     + ", " + str(row.get("function")) + " in " + str(row.get("file")))
    return "\n".join(lines)


def hypothesis(session: Session) -> str:
    """The hypothesis the run worked from, as recorded."""
    for event in session.of_kind("model_call"):
        reason = str((event.get("call") or {}).get("reason") or "").strip()
        if reason:
            return "The first reason the model gave was: " + reason
    return "No reason was recorded."


def steps(session: Session) -> str:
    """How many model steps the run used."""
    return "The run used " + str(len(session.of_kind("model_call"))) + " model steps."


def ending(session: Session) -> str:
    """How the run ended, in its own words."""
    rows = session.of_kind("finished")
    if not rows:
        return "This run did not record an ending; it may have been interrupted."
    last = rows[-1]
    return "It ended " + str(last.get("status")) + ": " + str(last.get("reason"))


def tools(session: Session) -> str:
    """The tools the model called, in order."""
    names = [str((event.get("call") or {}).get("tool")) for event in session.of_kind("model_call")]
    if not names:
        return "No tools were called."
    return "Tools, in order: " + ", ".join(names)


def answer(session: Session, question: str) -> str:
    """Answer one question by looking the run up, never by running it again."""
    text = " ".join(question.lower().split())
    if not text:
        return ending(session)
    if "hypothes" in text or "cause" in text or "why did you think" in text:
        return hypothesis(session)
    if "attempt" in text or "patch" in text or "tried" in text or "try" in text:
        return attempts(session)
    if "tool" in text:
        return tools(session)
    if "step" in text or "how many" in text:
        return steps(session)
    if "end" in text or "stop" in text or "status" in text or "why" in text:
        return ending(session)
    return ending(session) + "\n" + attempts(session)


def chat(session: Session, reader: Callable[[str], str] = input,
         writer: Callable[[str], None] = print) -> None:
    """A small loop over one saved run, answering from its trace."""
    writer(PROMPT)
    while True:
        try:
            line = reader("> ")
        except EOFError:
            return
        if not line.strip():
            return
        writer(answer(session, line))
