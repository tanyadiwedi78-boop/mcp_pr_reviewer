import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture
def sample_project(tmp_path):
    """Create a small project with one buggy function and two tests."""
    root = tmp_path / "sample"
    (root / "tests").mkdir(parents=True)
    (root / "calc.py").write_text(
        'def add(a: int, b: int) -> int:\n    """Return the sum of two numbers."""\n    return a - b\n',
        encoding="utf-8",
    )
    (root / "conftest.py").write_text(
        "import sys\n"
        "from pathlib import Path\n\n"
        "ROOT = Path(__file__).resolve().parent\n"
        "if str(ROOT) not in sys.path:\n"
        "    sys.path.insert(0, str(ROOT))\n",
        encoding="utf-8",
    )
    (root / "tests" / "test_calc.py").write_text(
        "from calc import add\n\n\n"
        "def test_add():\n"
        "    assert add(2, 3) == 5\n\n\n"
        "def test_add_negative():\n"
        "    assert add(-1, -2) == -3\n",
        encoding="utf-8",
    )
    return root
