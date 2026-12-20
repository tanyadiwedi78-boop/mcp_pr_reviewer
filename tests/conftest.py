import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CONFTEST = (
    "import sys\n"
    "from pathlib import Path\n\n"
    "ROOT = Path(__file__).resolve().parent\n"
    "if str(ROOT) not in sys.path:\n"
    "    sys.path.insert(0, str(ROOT))\n"
)


def write_project(root: Path, calc: str, tests: str) -> Path:
    """Write a small project with one module and one test file."""
    (root / "tests").mkdir(parents=True)
    (root / "calc.py").write_text(calc, encoding="utf-8")
    (root / "conftest.py").write_text(CONFTEST, encoding="utf-8")
    (root / "tests" / "test_calc.py").write_text(tests, encoding="utf-8")
    return root


@pytest.fixture
def sample_project(tmp_path):
    """A project where add subtracts and one test fails."""
    calc = 'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b\n'
    tests = "from calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"
    return write_project(tmp_path / "sample", calc, tests)


@pytest.fixture
def two_bug_project(tmp_path):
    """A project where add and sub are both wrong, so one patch can get closer."""
    calc = (
        'def add(a: int, b: int) -> int:\n'
        '    """Return the sum of two numbers."""\n'
        '    return a - b\n\n\n'
        'def sub(a: int, b: int) -> int:\n'
        '    """Return the difference of two numbers."""\n'
        '    return a + b\n'
    )
    tests = (
        "from calc import add, sub\n\n\n"
        "def test_add():\n"
        "    assert add(2, 3) == 5\n\n\n"
        "def test_sub():\n"
        "    assert sub(5, 3) == 2\n\n\n"
        "def test_zero():\n"
        "    assert add(0, 0) == 0\n"
    )
    return write_project(tmp_path / "two_bugs", calc, tests)
