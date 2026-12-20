import shutil
from pathlib import Path

IGNORED_NAMES = (".git", "venv", ".venv", "__pycache__", ".pytest_cache", "node_modules")
TEST_DIRECTORIES = {"tests", "test"}


def copy_project(source: Path, destination: Path) -> Path:
    """Copy a project to a scratch directory, leaving git and virtualenvs behind."""
    if not source.is_dir():
        raise ValueError(f"{source} is not a directory")
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns(*IGNORED_NAMES))
    return destination


def resolve_inside(root: Path, relative: str) -> Path:
    """Resolve a relative path and refuse anything that leaves the workspace."""
    candidate = (root / relative).resolve()
    base = root.resolve()
    if candidate != base and base not in candidate.parents:
        raise ValueError(f"{relative} resolves outside the workspace")
    return candidate


def is_test_file(relative: str) -> bool:
    """Return True when a path is a test file or sits in a test directory."""
    path = Path(relative)
    for part in path.parts[:-1]:
        if part in TEST_DIRECTORIES:
            return True
    name = path.name
    if name == "conftest.py":
        return True
    return name.startswith("test_") or name.endswith("_test.py")


def python_files(root: Path) -> list[str]:
    """List the Python files in the workspace, relative to it."""
    found: list[str] = []
    for path in sorted(root.rglob("*.py")):
        found.append(path.relative_to(root).as_posix())
    return found


def source_files(root: Path) -> list[str]:
    """List the Python files that are not tests."""
    found: list[str] = []
    for relative in python_files(root):
        if is_test_file(relative):
            continue
        found.append(relative)
    return found


def read_source(root: Path, relative: str) -> str:
    """Read one Python file inside the workspace."""
    path = resolve_inside(root, relative)
    if not path.is_file():
        raise ValueError(f"{relative} does not exist in the workspace")
    return path.read_text(encoding="utf-8")


def write_source(root: Path, relative: str, text: str) -> None:
    """Write one Python file inside the workspace, never a test file."""
    if is_test_file(relative):
        raise ValueError(f"{relative} is a test file and the agent does not edit tests")
    path = resolve_inside(root, relative)
    if not path.is_file():
        raise ValueError(f"{relative} does not exist in the workspace")
    path.write_text(text, encoding="utf-8")
