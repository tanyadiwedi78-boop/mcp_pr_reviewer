import ast


def function_span(source: str, name: str, refuse_decorators: bool = True) -> tuple[int, int]:
    """Return the first and last line numbers of one module-level function."""
    module = ast.parse(source)
    for node in module.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        if node.name != name:
            continue
        if refuse_decorators and node.decorator_list:
            raise ValueError(f"{name} has decorators, which whole-function replacement does not support")
        end = node.end_lineno or node.lineno
        return node.lineno, end
    raise ValueError(f"function {name} not found")


def function_source(source: str, name: str) -> str:
    """Return the current text of one module-level function."""
    start, end = function_span(source, name, refuse_decorators=False)
    lines = source.splitlines()[start - 1:end]
    return "\n".join(lines) + "\n"


def validate_replacement(name: str, replacement: str) -> str:
    """Return the replacement when it is exactly one function with the expected name."""
    try:
        module = ast.parse(replacement)
    except SyntaxError as error:
        raise ValueError(f"the replacement does not parse: {error}") from error
    if len(module.body) != 1:
        raise ValueError("the replacement must be exactly one function and nothing else")
    node = module.body[0]
    if not isinstance(node, ast.FunctionDef):
        raise ValueError("the replacement must be a function definition")
    if node.name != name:
        raise ValueError(f"the replacement defines {node.name}, expected {name}")
    if replacement.endswith("\n"):
        return replacement
    return replacement + "\n"


def replace_function(source: str, name: str, replacement: str) -> str:
    """Return the module source with one function replaced whole."""
    clean = validate_replacement(name, replacement)
    start, end = function_span(source, name)
    lines = source.splitlines(keepends=True)
    candidate = "".join(lines[:start - 1]) + clean + "".join(lines[end:])
    ast.parse(candidate)
    return candidate
