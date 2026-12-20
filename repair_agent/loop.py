import difflib
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from repair_agent import scorer
from repair_agent.guardrails import Budget, Limits, check_write
from repair_agent.model import Proposal
from repair_agent.patch import replace_function
from repair_agent.runner import TestResult, run_tests
from repair_agent.slicer import build_slice
from repair_agent.workspace import copy_project, read_source, source_files, write_source

ModelFn = Callable[[str], Proposal]
ApprovalFn = Callable[[str], bool]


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
    evidence: str = ""
    diff: str = ""
    workspace: str = ""
    prompts: list[str] = field(default_factory=list)


def hypothesis_prompt(sources: list[str], failure: TestResult) -> str:
    """Ask for a hypothesis before any edit."""
    listing = "\n".join(sources)
    return (
        "One test fails in this project. Write a hypothesis for the cause before any edit.\n"
        "Answer with kind='hypothesis' and the hypothesis in 'reason'.\n\n"
        f"Python files:\n{listing}\n\n"
        f"pytest output:\n{failure.output}\n"
    )


def patch_prompt(hypothesis: str, context: str, failure: TestResult, last_state: str) -> str:
    """Ask for one whole-function replacement, with only the sliced context."""
    lines = [f"Hypothesis: {hypothesis}", ""]
    if last_state:
        lines.append(f"Last attempt: {last_state} ({scorer.explain(last_state)})")
        lines.append("")
    lines.extend([f"pytest output:\n{failure.output}", "", "Relevant source:", context, ""])
    lines.extend(["Answer with kind='patch', the file, the function and a replacement holding the whole function.", "Tests may not be edited."])
    return "\n".join(lines)


def unified_diff(relative: str, before: str, after: str) -> str:
    """Return a readable diff for the approval gate."""
    lines = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"a/{relative}",
        tofile=f"b/{relative}",
    )
    return "".join(lines)


def report(status: str, reason: str, target_test: str, workspace: str, hypothesis: str = "", attempts: list[Attempt] | None = None, evidence: str = "", diff: str = "", prompts: list[str] | None = None) -> RepairReport:
    """Assemble the report a run hands back."""
    return RepairReport(status, reason, target_test, hypothesis, attempts or [], evidence, diff, workspace, prompts or [])


def run_repair(source_project: Path, target_test: str, model: ModelFn, approve: ApprovalFn, limits: Limits) -> RepairReport:
    """Repair one failing test in a scratch copy and stop for approval before keeping the patch."""
    workspace = copy_project(source_project, Path(tempfile.mkdtemp(prefix="repair-")) / "project")
    budget = Budget(limits=limits)
    prompts: list[str] = []
    attempts: list[Attempt] = []
    where = str(workspace)
    hypothesis = ""
    kept_diff = ""

    baseline_target = run_tests(workspace, target_test, limits.timeout_seconds)
    if baseline_target.ok:
        return report("stopped", "the target test already passes", target_test, where)
    best = run_tests(workspace, "", limits.timeout_seconds)

    budget.spend_step()
    prompt = hypothesis_prompt(source_files(workspace), baseline_target)
    prompts.append(prompt)
    first = model(prompt)
    if first.kind != "hypothesis":
        return report("refused", f"the model tried to act ({first.kind}) before writing a hypothesis", target_test, where, prompts=prompts)
    hypothesis = first.reason.strip()
    if not hypothesis:
        return report("refused", "the hypothesis was empty, so no edit is allowed", target_test, where, prompts=prompts)

    failure = baseline_target
    last_state = ""
    while budget.attempts < limits.max_attempts:
        budget.spend_attempt()
        context = build_slice(failure.output, workspace)
        prompt = patch_prompt(hypothesis, context.text, failure, last_state)
        prompts.append(prompt)
        proposal = model(prompt)
        if proposal.kind == "stop":
            return report("stopped", proposal.reason or "the model stopped without a patch", target_test, where, hypothesis, attempts, best.summary, kept_diff, prompts)
        if proposal.kind != "patch":
            return report("refused", f"expected a patch, got {proposal.kind!r}", target_test, where, hypothesis, attempts, best.summary, kept_diff, prompts)
        try:
            check_write(proposal.file)
        except ValueError as error:
            return report("refused", str(error), target_test, where, hypothesis, attempts, best.summary, kept_diff, prompts)
        try:
            budget.remember_patch(f"{proposal.file}::{proposal.function}::{proposal.replacement}")
            before = read_source(workspace, proposal.file)
            after = replace_function(before, proposal.function, proposal.replacement)
        except (ValueError, RuntimeError) as error:
            return report("stopped", str(error), target_test, where, hypothesis, attempts, best.summary, kept_diff, prompts)

        write_source(workspace, proposal.file, after)
        target_result = run_tests(workspace, target_test, limits.timeout_seconds)
        suite_result = run_tests(workspace, "", limits.timeout_seconds)
        state = scorer.verdict(best, suite_result)
        attempts.append(Attempt(len(attempts) + 1, proposal.file, proposal.function, state, suite_result.summary))
        last_state = state

        if state == scorer.WORSE:
            write_source(workspace, proposal.file, before)
            failure = suite_result
            continue

        best = suite_result
        failure = target_result
        kept_diff = unified_diff(proposal.file, before, after)
        if state == scorer.CLOSER:
            continue

        if not approve(kept_diff):
            write_source(workspace, proposal.file, before)
            return report("stopped", "the patch was not approved, so the workspace was put back", target_test, where, hypothesis, attempts, suite_result.summary, kept_diff, prompts)
        return report("fixed", "the target test passes and the full suite passes", target_test, where, hypothesis, attempts, suite_result.summary, kept_diff, prompts)

    return report("stopped", f"no patch passed the suite in {limits.max_attempts} attempts", target_test, where, hypothesis, attempts, best.summary, kept_diff, prompts)
