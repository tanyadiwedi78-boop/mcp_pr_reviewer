import pytest

from repair_agent.astpatch import function_span, function_source, replace_function, validate_replacement

MODULE = (
    'def first(value: int) -> int:\n'
    '    """Return value plus one."""\n'
    '    return value + 1\n'
    '\n'
    '\n'
    'def second(value: int) -> int:\n'
    '    """Return value plus two."""\n'
    '    return value + 2\n'
)

GOOD = 'def first(value: int) -> int:\n    """Return value plus ten."""\n    return value + 10\n'


def test_function_span_finds_the_function():
    assert function_span(MODULE, "second") == (6, 8)


def test_function_span_raises_for_a_missing_function():
    with pytest.raises(ValueError, match="not found"):
        function_span(MODULE, "third")


def test_function_span_refuses_a_decorated_function():
    source = "@staticmethod\ndef first() -> int:\n    return 1\n"
    with pytest.raises(ValueError, match="decorators"):
        function_span(source, "first")


def test_function_source_returns_the_current_text():
    text = function_source(MODULE, "first")
    assert text.startswith("def first")
    assert "return value + 1" in text


def test_validate_replacement_rejects_a_syntax_error():
    with pytest.raises(ValueError, match="does not parse"):
        validate_replacement("first", "def first(:\n    return 1\n")


def test_validate_replacement_rejects_two_statements():
    with pytest.raises(ValueError, match="exactly one function"):
        validate_replacement("first", GOOD + "\nVALUE = 1\n")


def test_validate_replacement_rejects_a_non_function():
    with pytest.raises(ValueError, match="function definition"):
        validate_replacement("first", "VALUE = 1\n")


def test_validate_replacement_rejects_a_wrong_name():
    with pytest.raises(ValueError, match="expected first"):
        validate_replacement("first", "def other() -> int:\n    return 1\n")


def test_replace_function_swaps_only_that_function():
    result = replace_function(MODULE, "first", GOOD)
    assert "return value + 10" in result
    assert "return value + 2" in result


def test_replace_function_keeps_the_rest_of_the_module():
    result = replace_function(MODULE, "second", 'def second(value: int) -> int:\n    """Return value plus twenty."""\n    return value + 20\n')
    assert "def first" in result
    assert "return value + 20" in result


def test_replace_function_refuses_a_missing_function():
    with pytest.raises(ValueError, match="not found"):
        replace_function(MODULE, "third", "def third() -> int:\n    return 1\n")


def test_replace_function_returns_valid_python():
    import ast

    result = replace_function(MODULE, "first", GOOD)
    ast.parse(result)
