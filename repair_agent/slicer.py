import re
from dataclasses import dataclass
from pathlib import Path

from repair_agent.patch import function_span
from repair_agent.workspace import is_test_file, read_source, source_files

FRAME_PATTERN = re.compile(r"^(?P<file>[^\s:]+\.py):(?P<line>\d+): in (?P<function>[\w<>]+)", re.MULTILINE)
CALL_PATTERN = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
WINDOW_LINES = 30
MAX_SLICE_CHARS = 10000
CHARS_PER_TOKEN = 4


@dataclass(frozen=True)
class Frame:
    """One traceback frame: a file, a line and the function it is in."""

    file: str
    line: int
    function: str


@dataclass(frozen=True)
class Slice:
    """The context one attempt is given."""

    file: str
    function: str
    text: str

    @property
    def tokens(self) -> int:
        """Return a rough token count, four characters per token."""
        return len(self.text) // CHARS_PER_TOKEN


def frames(output: str) -> list[Frame]:
    """Return the traceback frames in the order pytest printed them."""
    found: list[Frame] = []
    for match in FRAME_PATTERN.finditer(output):
        found.append(Frame(file=match.group("file"),
                           line=int(match.group("line")),
                           function=match.group("function")))
    return found


def failing_line(output: str) -> str:
    """Return the first source line pytest echoes under a frame."""
    lines = output.splitlines()
    for index, line in enumerate(lines):
        if FRAME_PATTERN.match(line) and index + 1 < len(lines):
            return lines[index + 1].strip()
    return ""


def called_names(line: str) -> list[str]:
    """Return the function names called on one source line."""
    return CALL_PATTERN.findall(line)


def find_function(name: str, root: Path) -> tuple[str, str] | None:
    """Return the file that holds a module-level function with this name."""
    for relative in source_files(root):
        source = read_source(root, relative)
        try:
            function_span(source, name, refuse_decorators=False)
        except ValueError:
            continue
        return relative, name
    return None


def locate(output: str, root: Path) -> tuple[str, str] | None:
    """Return the file and function most likely to hold the bug."""
    chosen: Frame | None = None
    for frame in frames(output):
        if is_test_file(frame.file):
            continue
        if not (root / frame.file).is_file():
            continue
        chosen = frame
    if chosen is not None:
        return chosen.file, chosen.function
    for name in called_names(failing_line(output)):
        found = find_function(name, root)
        if found is not None:
            return found
    return None


def window(source: str, name: str) -> str:
    """Return one function plus lines around it, about thirty lines in all."""
    start, end = function_span(source, name, refuse_decorators=False)
    lines = source.splitlines()
    length = end - start + 1
    padding = max(0, (WINDOW_LINES - length) // 2)
    first = max(1, start - padding)
    last = min(len(lines), end + padding)
    return "\n".join(lines[first - 1:last])


def failing_test(output: str, root: Path) -> str:
    """Return the source of the failing test function, when it can be found."""
    for frame in frames(output):
        if not is_test_file(frame.file):
            continue
        if not (root / frame.file).is_file():
            continue
        try:
            return window(read_source(root, frame.file), frame.function)
        except ValueError:
            return ""
    return ""


def build_slice(output: str, root: Path) -> Slice:
    """Build the context for one attempt: the broken function and the failing test."""
    found = locate(output, root)
    if found is None:
        return Slice(file="", function="", text="")
    relative, name = found
    parts = [f"--- {relative}, function {name} ---", window(read_source(root, relative), name)]
    test_text = failing_test(output, root)
    if test_text:
        parts.append("--- the failing test ---")
        parts.append(test_text)
    text = "\n".join(parts)
    if len(text) > MAX_SLICE_CHARS:
        text = text[:MAX_SLICE_CHARS] + "\n[slice truncated]"
    return Slice(file=relative, function=name, text=text)
