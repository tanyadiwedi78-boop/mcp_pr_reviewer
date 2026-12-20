import difflib
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from repair_agent.astpatch import replace_function
from repair_agent.guardrails import Budget, Limits
from repair_agent.model import Proposal
from repair_agent.runner import TestResult
from repair_agent.tools import DirectTools, Tools
from repair_agent.workspace import copy_project, is_test_file

MAX_PROMPT_CHARS = 20000
ModelFn = Callable[[str], Proposal]
ApprovalFn = Callable[[str], bool]
ToolsFactory = Callable[[Path], Tools]


@dataclass
class RepairReport:
    """What one repair run did and why it stopped."""

    status: str
    reason: str
    target_test: str
    hypothesis: str = ""
    attempts: int = 0
    file: str = ""
    function: str = ""
    diff: str = ""
    evidence: str = ""
    workspace: str = ""
    prompts: list[str] = field(default_factory=list)


def build_hypothesis_prompt(tools: Tools, failure: TestResult) -> str:
    """Describe the failing run and ask for a hypothesis before any edit."""
    listing = "\n".join(tools.sources())
    return (
        "One test fails in this project. Write a hypothesis for the cause before any edit.\n"
        "Answer with kind='hypothesis' and the hypothesis in 'reason'.\n\n"
        f"Python files:\n{listing}\n\n"
        f"pytest output:\n{failure.output}\n"
    )


def build_patch_prompt(tools: Tools, hypothesis: str, failure: TestResult) -> str:
    """Give the model the failing run and the current source it may replace."""
    parts: list[str] = [f"Hypothesis: {hypothesis}", "", f"pytest output:\n{failure.output}", ""]
    for relative in tools.sources():
        if is_test_file(relative):
            continue
        parts.append(f"--- {relative} ---")
        parts.append(tools.read(relative))
    prompt = "\n".join(parts)
    if len(prompt) > MAX_PROMPT_CHARS:
        return prompt[:MAX_PROMPT_CHARS] + "\n[prompt truncated]"
    return prompt


def patch_signature(proposal: Proposal) -> str:
    """Return a stable key for one proposed patch."""
    return f"{proposal.file}::{proposal.function}::{proposal.replacement}"


def unified_diff(relative: str, before: str, after: str) -> str:
    """Return a readable diff for the approval gate."""
    lines = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"a/{relative}",
        tofile=f"b/{relative}",
    )
    return "".join(lines)


def make_report(
    status: str,
    reason: str,
    target_test: str,
    budget: Budget,
    hypothesis: str = "",
    file: str = "",
    function: str = "",
    diff: str = "",
    evidence: str = "",
    workspace: str = "",
    prompts: list[str] | None = None,
) -> RepairReport:
    """Assemble the report a run hands back."""
    return RepairReport(
        status=status,
        reason=reason,
        target_test=target_test,
        hypothesis=hypothesis,
        attempts=budget.attempts,
        file=file,
        function=function,
        diff=diff,
        evidence=evidence,
        workspace=workspace,
        prompts=prompts or [],
    )


def run_repair(
    source_project: Path,
    target_test: str,
    model: ModelFn,
    approve: ApprovalFn,
    limits: Limits,
    tools_for: ToolsFactory | None = None,
) -> RepairReport:
    """Reproduce one failing test, fix it in a copy, stop for approval before keeping the patch."""
    workspace = copy_project(source_project, Path(tempfile.mkdtemp(prefix="repair-")) / "project")
    if tools_for is None:
        tools: Tools = DirectTools(workspace=workspace, timeout_seconds=limits.timeout_seconds)
    else:
        tools = tools_for(workspace)
    budget = Budget(limits=limits)
    prompts: list[str] = []
    baseline = tools.run(target_test)
    if baseline.ok:
        return make_report(
            "stopped",
            "the target test already passes, so there is nothing to repair",
            target_test,
            budget,
            workspace=tools.location(),
        )

    budget.spend_step()
    hypothesis_prompt = build_hypothesis_prompt(tools, baseline)
    prompts.append(hypothesis_prompt)
    first = model(hypothesis_prompt)
    if first.kind != "hypothesis":
        return make_report(
            "refused",
            f"the model tried to act ({first.kind}) before writing a hypothesis",
            target_test,
            budget,
            workspace=tools.location(),
            prompts=prompts,
        )
    hypothesis = first.reason.strip()
    if not hypothesis:
        return make_report(
            "refused",
            "the hypothesis was empty, so no edit is allowed",
            target_test,
            budget,
            workspace=tools.location(),
            prompts=prompts,
        )

    failure = baseline
    evidence = baseline.summary
    while budget.attempts < limits.max_attempts:
        budget.spend_attempt()
        patch_prompt = build_patch_prompt(tools, hypothesis, failure)
        prompts.append(patch_prompt)
        proposal = model(patch_prompt)
        if proposal.kind == "stop":
            return make_report(
                "stopped",
                proposal.reason or "the model stopped without a patch",
                target_test,
                budget,
                hypothesis,
                evidence=evidence,
                workspace=tools.location(),
                prompts=prompts,
            )
        if proposal.kind != "patch":
            return make_report(
                "refused",
                f"expected a patch, got {proposal.kind!r}",
                target_test,
                budget,
                hypothesis,
                evidence=evidence,
                workspace=tools.location(),
                prompts=prompts,
            )
        if is_test_file(proposal.file):
            return make_report(
                "refused",
                f"{proposal.file} is a test file and the agent does not edit tests",
                target_test,
                budget,
                hypothesis,
                evidence=evidence,
                workspace=tools.location(),
                prompts=prompts,
            )
        if not proposal.file.endswith(".py"):
            return make_report(
                "refused",
                "the agent only edits Python files",
                target_test,
                budget,
                hypothesis,
                evidence=evidence,
                workspace=tools.location(),
                prompts=prompts,
            )
        try:
            budget.remember_patch(patch_signature(proposal))
            before = tools.read(proposal.file)
            after = replace_function(before, proposal.function, proposal.replacement)
        except (ValueError, RuntimeError) as error:
            return make_report(
                "stopped",
                str(error),
                target_test,
                budget,
                hypothesis,
                file=proposal.file,
                function=proposal.function,
                evidence=evidence,
                workspace=tools.location(),
                prompts=prompts,
            )

        tools.write(proposal.file, after)
        target_result = tools.run(target_test)
        if not target_result.ok:
            tools.write(proposal.file, before)
            failure = target_result
            evidence = target_result.summary
            continue
        suite_result = tools.run("")
        if not suite_result.ok:
            tools.write(proposal.file, before)
            failure = suite_result
            evidence = suite_result.summary
            continue

        diff = unified_diff(proposal.file, before, after)
        if not approve(diff):
            tools.write(proposal.file, before)
            return make_report(
                "stopped",
                "the patch was not approved, so the workspace was put back",
                target_test,
                budget,
                hypothesis,
                file=proposal.file,
                function=proposal.function,
                diff=diff,
                evidence=suite_result.summary,
                workspace=tools.location(),
                prompts=prompts,
            )
        return make_report(
            "fixed",
            "the target test passes and the full suite passes",
            target_test,
            budget,
            hypothesis,
            file=proposal.file,
            function=proposal.function,
            diff=diff,
            evidence=suite_result.summary,
            workspace=tools.location(),
            prompts=prompts,
        )

    return make_report(
        "stopped",
        f"no patch fixed the test in {limits.max_attempts} attempts",
        target_test,
        budget,
        hypothesis,
        evidence=evidence,
        workspace=tools.location(),
        prompts=prompts,
    )
