import pytest

from repair_agent.patch import function_source, function_span, replace_function, validate_replacement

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


def test_function_span_refuses_a_missing_function():
    with pytest.raises(ValueError, match="not found"):
        function_span(MODULE, "third")


def test_function_span_refuses_a_decorated_function():
    source = "@staticmethod\ndef first() -> int:\n    return 1\n"
    with pytest.raises(ValueError, match="decorators"):
        function_span(source, "first")


def test_function_span_can_allow_decorators():
    source = "@staticmethod\ndef first() -> int:\n    return 1\n"
    assert function_span(source, "first", refuse_decorators=False) == (2, 3)


def test_function_source_returns_the_function():
    assert "return value + 1" in function_source(MODULE, "first")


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
