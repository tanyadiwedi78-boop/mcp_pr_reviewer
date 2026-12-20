import pytest

from repair_agent.workspace import copy_project, is_test_file, python_files, read_source, resolve_inside, source_files, write_source


def test_copy_project_leaves_git_behind(sample_project):
    (sample_project / ".git").mkdir()
    (sample_project / ".git" / "config").write_text("x", encoding="utf-8")
    copy = copy_project(sample_project, sample_project.parent / "copy")
    assert not (copy / ".git").exists()


def test_copy_project_copies_sources_and_tests(sample_project):
    copy = copy_project(sample_project, sample_project.parent / "copy")
    assert (copy / "calc.py").is_file()
    assert (copy / "tests" / "test_calc.py").is_file()


def test_copy_project_refuses_a_missing_directory(tmp_path):
    with pytest.raises(ValueError, match="not a directory"):
        copy_project(tmp_path / "missing", tmp_path / "copy")


def test_resolve_inside_accepts_a_normal_path(sample_project):
    assert resolve_inside(sample_project, "calc.py") == (sample_project / "calc.py").resolve()


def test_resolve_inside_refuses_an_escape(sample_project):
    with pytest.raises(ValueError, match="outside the workspace"):
        resolve_inside(sample_project, "../calc.py")


def test_is_test_file_detects_the_test_directory():
    assert is_test_file("tests/test_calc.py") is True


def test_is_test_file_detects_a_root_test():
    assert is_test_file("test_calc.py") is True


def test_is_test_file_detects_conftest():
    assert is_test_file("conftest.py") is True


def test_is_test_file_accepts_a_module():
    assert is_test_file("calc.py") is False


def test_python_files_lists_everything(sample_project):
    files = python_files(sample_project)
    assert "calc.py" in files
    assert "tests/test_calc.py" in files


def test_source_files_skips_tests(sample_project):
    files = source_files(sample_project)
    assert files == ["calc.py"]


def test_read_source_returns_the_file(sample_project):
    assert "return a - b" in read_source(sample_project, "calc.py")


def test_read_source_refuses_a_missing_file(sample_project):
    with pytest.raises(ValueError, match="does not exist"):
        read_source(sample_project, "missing.py")


def test_write_source_updates_the_file(sample_project):
    write_source(sample_project, "calc.py", "def add(a: int, b: int) -> int:\n    return a + b\n")
    assert "return a + b" in read_source(sample_project, "calc.py")


def test_write_source_refuses_a_test_file(sample_project):
    with pytest.raises(ValueError, match="does not edit tests"):
        write_source(sample_project, "tests/test_calc.py", "def test_add():\n    assert True\n")
