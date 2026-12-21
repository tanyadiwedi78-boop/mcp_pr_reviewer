import difflib
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from repair_agent import scorer, trace
from repair_agent.guardrails import Budget, Limits, check_write
from repair_agent.model import ToolCall
from repair_agent.patch import replace_function
from repair_agent.memory import RepoMemory, prompt_line, remember
from repair_agent.prompt import build_prompt
from repair_agent.session import Session
from repair_agent.runner import TestResult, run_tests
from repair_agent.slicer import build_slice
from repair_agent.tools import Toolbox
from repair_agent.workspace import copy_project, read_source, write_source

ModelFn = Callable[[str], ToolCall]
ApprovalFn = Callable[[str], bool]
MAX_TRANSCRIPT_CHARS = 6000

@dataclass
class Attempt:
    """One patch attempt and what the tests said about it."""

    number: int
    file: str
    function: str
    state: str
    summary: str


@dataclass
class RepairReport:
    """What one repair run did and why it stopped."""

    status: str
    reason: str
    target_test: str
    hypothesis: str = ""
    attempts: list[Attempt] = field(default_factory=list)
    steps: int = 0
    evidence: str = ""
    diff: str = ""
    workspace: str = ""
    prompts: list[str] = field(default_factory=list)


def unified_diff(relative: str, before: str, after: str) -> str:
    """Return a readable diff for the approval gate."""
    lines = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"a/{relative}",
        tofile=f"b/{relative}",
    )
    return "".join(lines)


def report(status: str, reason: str, target_test: str, workspace: str, hypothesis: str = "",
           attempts: list[Attempt] | None = None, steps: int = 0, evidence: str = "",
           diff: str = "", prompts: list[str] | None = None) -> RepairReport:
    """Assemble the report a run hands back."""
    return RepairReport(status, reason, target_test, hypothesis, attempts or [], steps,
                        evidence, diff, workspace, prompts or [])


def keep_transcript(transcript: list[str], line: str) -> None:
    """Add one tool result to the history and keep the history short."""
    transcript.append(line[:MAX_TRANSCRIPT_CHARS])
    while len(transcript) > 12:
        transcript.pop(0)


def run_repair(*, source_project: Path, target_test: str, model: ModelFn,
               approve: ApprovalFn, limits: Limits, session: Session | None = None,
               memory: RepoMemory | None = None) -> RepairReport:
    """Repair one failing test, and record the run when a session is given."""
    result = repair(source_project=source_project, target_test=target_test, model=model,
                    approve=approve, limits=limits, session=session, memory=memory)
    trace.finished(session, result.status, result.reason)
    if memory is not None:
        remember(result, memory, target_test)
    return result


def repair(*, source_project: Path, target_test: str, model: ModelFn,
           approve: ApprovalFn, limits: Limits, session: Session | None = None,
           memory: RepoMemory | None = None) -> RepairReport:
    """The run itself: one failing test, a tool-calling model, and a copy to work in."""
    workspace = copy_project(source_project, Path(tempfile.mkdtemp(prefix="repair-")) / "project")
    toolbox = Toolbox(root=workspace, target_test=target_test, timeout_seconds=limits.timeout_seconds)
    budget = Budget(limits=limits)
    prompts: list[str] = []
    attempts: list[Attempt] = []
    transcript: list[str] = []
    where = str(workspace)
    hypothesis = ""
    last_reason = ""
    kept_diff = ""

    baseline_target = run_tests(workspace, target_test, limits.timeout_seconds)
    if baseline_target.ok:
        return report("stopped", "the target test already passes", target_test, where)
    best = run_tests(workspace, "", limits.timeout_seconds)
    failure = baseline_target
    context = build_slice(failure.output, workspace).text

    while budget.steps < limits.max_steps:
        budget.spend_step()
        memory_line = prompt_line(memory) if memory is not None else ""
        prompt = build_prompt(hypothesis, context, failure, transcript, budget.steps,
                              limits.max_steps, memory_line=memory_line)
        prompts.append(prompt)
        try:
            call = model(prompt)
        except RuntimeError as error:
            return report("stopped", "the model failed: " + str(error), target_test,
                          where, hypothesis, attempts, budget.steps, best.summary, kept_diff, prompts)
        trace.model_call(session, budget.steps, call)
        if call.tool != "propose_patch":
            if call.reason.strip():
                last_reason = call.reason.strip()
            outcome = toolbox.run(call)
            keep_transcript(transcript, call.tool + " -> " + str(outcome["text"]))
            trace.tool_result(session, budget.steps, call.tool, str(outcome["text"]))
            continue
        if not hypothesis:
            hypothesis = last_reason
        if not hypothesis:
            return report("refused", "a patch was proposed before a hypothesis was written",
                          target_test, where, prompts=prompts, steps=budget.steps)
        try:
            check_write(call.file)
        except ValueError as error:
            return report("refused", str(error), target_test, where, hypothesis, attempts,
                          budget.steps, best.summary, kept_diff, prompts)
        try:
            budget.spend_attempt()
            budget.remember_patch(f"{call.file}::{call.function}::{call.replacement}")
            before = read_source(workspace, call.file)
            after = replace_function(before, call.function, call.replacement)
        except (ValueError, RuntimeError) as error:
            return report("stopped", str(error), target_test, where, hypothesis, attempts,
                          budget.steps, best.summary, kept_diff, prompts)

        write_source(workspace, call.file, after)
        target_result = run_tests(workspace, target_test, limits.timeout_seconds)
        suite_result = run_tests(workspace, "", limits.timeout_seconds)
        state = scorer.verdict(best, suite_result)
        attempts.append(Attempt(len(attempts) + 1, call.file, call.function, state, suite_result.summary))
        keep_transcript(transcript, "propose_patch -> " + state + ": " + suite_result.summary)
        trace.patch(session, attempts[-1])

        if state == scorer.WORSE:
            write_source(workspace, call.file, before)
            failure = suite_result
            context = build_slice(failure.output, workspace).text
            continue
        best = suite_result
        failure = target_result
        kept_diff = unified_diff(call.file, before, after)
        if state == scorer.CLOSER:
            continue
        if not approve(kept_diff):
            write_source(workspace, call.file, before)
            return report("stopped", "the patch was not approved, so the workspace was put back",
                          target_test, where, hypothesis, attempts, budget.steps,
                          suite_result.summary, kept_diff, prompts)
        return report("fixed", "the target test passes and the full suite passes", target_test,
                      where, hypothesis, attempts, budget.steps, suite_result.summary,
                      kept_diff, prompts)

    return report("stopped", f"the step limit of {limits.max_steps} was reached before the suite passed",
                  target_test, where, hypothesis, attempts, budget.steps, best.summary,
                  kept_diff, prompts)
