from repair_agent.slicer import MAX_SLICE_CHARS, build_slice, called_names, failing_line, frames, locate, window

OUTPUT = (
    "_________________ test_add _________________\n"
    "tests/test_calc.py:5: in test_add\n"
    "    assert add(2, 3) == 5\n"
    "E   assert -1 == 5\n"
    "E    +  where -1 = add(2, 3)\n"
    "=========================== short test summary info ============================\n"
    "FAILED tests/test_calc.py::test_add - assert -1 == 5\n"
    "1 failed in 0.02s\n"
)

SOURCE_FRAME_OUTPUT = (
    "tests/test_calc.py:5: in test_add\n"
    "    assert add(2, 3) == 5\n"
    "calc.py:3: in add\n"
    "    return a - b\n"
    "1 failed in 0.02s\n"
)


def test_frames_reads_the_traceback():
    found = frames(OUTPUT)
    assert len(found) == 1
    assert found[0].file == "tests/test_calc.py"
    assert found[0].line == 5
    assert found[0].function == "test_add"


def test_failing_line_returns_the_assertion():
    assert failing_line(OUTPUT) == "assert add(2, 3) == 5"


def test_called_names_finds_the_function():
    assert "add" in called_names("assert add(2, 3) == 5")


def test_locate_falls_back_to_the_called_function(sample_project):
    assert locate(OUTPUT, sample_project) == ("calc.py", "add")


def test_locate_prefers_a_source_frame(sample_project):
    assert locate(SOURCE_FRAME_OUTPUT, sample_project) == ("calc.py", "add")


def test_build_slice_carries_the_function_and_the_test(sample_project):
    context = build_slice(OUTPUT, sample_project)
    assert context.file == "calc.py"
    assert context.function == "add"
    assert "--- calc.py, function add ---" in context.text
    assert "return a - b" in context.text
    assert "--- the failing test ---" in context.text
    assert "def test_add" in context.text


def test_build_slice_reports_a_rough_token_count(sample_project):
    context = build_slice(OUTPUT, sample_project)
    assert context.tokens == len(context.text) // 4


def test_build_slice_returns_nothing_when_the_cause_is_unclear(sample_project):
    context = build_slice("no traceback here", sample_project)
    assert context.text == ""


def test_window_returns_a_long_function_whole():
    body = "\n".join(f"    value = {index}" for index in range(60))
    source = f"def big() -> int:\n{body}\n    return value\n"
    text = window(source, "big")
    assert len(text.splitlines()) == 62
    assert text.startswith("def big")


def test_window_pads_a_short_function_to_about_thirty_lines():
    above = "\n".join(f"BEFORE_{index} = {index}" for index in range(30))
    below = "\n".join(f"AFTER_{index} = {index}" for index in range(30))
    source = f"{above}\n\ndef small() -> int:\n    return 1\n\n\n{below}\n"
    text = window(source, "small")
    assert 20 <= len(text.splitlines()) <= 30
    assert "def small" in text
    assert "BEFORE_29" in text


def test_build_slice_caps_a_huge_function(tmp_path):
    body = "\n".join(f"    value_{index} = {index}" for index in range(1200))
    source = f"def huge() -> int:\n{body}\n    return value_0\n"
    (tmp_path / "huge.py").write_text(source, encoding="utf-8")
    (tmp_path / "tests").mkdir()
    output = "tests/test_huge.py:3: in test_huge\n    assert huge() == 0\n"
    context = build_slice(output, tmp_path)
    assert "[slice truncated]" in context.text
    assert len(context.text) <= MAX_SLICE_CHARS + 40
