from repair_agent.runner import TestResult

TOOL_TEXT = """Tools, one JSON object per turn and nothing else:
{"tool": "list_files", "reason": "..."}
{"tool": "read_file", "path": "calc.py", "reason": "..."}
{"tool": "run_tests", "target": "tests/test_calc.py::test_add", "reason": "..."}
{"tool": "propose_patch", "file": "calc.py", "function": "add",
 "replacement": "def add(a: int, b: int) -> int:\\n    return a + b\\n",
 "reason": "..."}

Rules:
- Put your hypothesis for the cause in the reason field before you propose any patch.
- A patch holds exactly one whole function, with the same name, and nothing else.
- Test files may be read, never edited."""


def build_prompt(hypothesis: str, context: str, failure: TestResult,
                 transcript: list[str], step: int, limit: int,
                 memory_line: str = "") -> str:
    """The whole world the model sees on one turn: the rules, the failure, the slice, the history."""
    parts = [TOOL_TEXT, ""]
    parts.append("Hypothesis so far: " + (hypothesis or "none yet, write one in the reason field"))
    if memory_line:
        parts.append(memory_line)
    parts.append("")
    parts.append("pytest output:")
    parts.append(failure.output)
    parts.append("")
    parts.append("Relevant source:")
    parts.append(context)
    parts.append("")
    parts.append("What the tools have returned so far:")
    parts.extend(transcript[-6:] if transcript else ["(nothing yet)"])
    parts.append("")
    parts.append(f"Step {step} of {limit}. Reply with one JSON object.")
    return "\n".join(parts)
