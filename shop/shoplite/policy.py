"""Rules for service code. Defence in depth: the real boundary is a job with no secrets."""

import ast

SAFE_BUILTINS = (
    "abs", "all", "any", "bool", "dict", "enumerate", "float", "format", "int", "isinstance", "len",
    "list", "max", "min", "range", "round", "set", "sorted", "str", "sum", "tuple", "zip",
    "Exception", "KeyError", "TypeError", "ValueError",
)
BLOCKED_NODES = (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.ClassDef, ast.AsyncFunctionDef,
                 ast.Await, ast.Yield, ast.YieldFrom, ast.Lambda, ast.While)
BLOCKED_ATTRIBUTES = {"format", "format_map", "mro"}
MAX_SOURCE_BYTES = 20_000


class PolicyError(ValueError):
    pass


def check_source(source: str) -> None:
    if len(source.encode()) > MAX_SOURCE_BYTES:
        raise PolicyError("source is too large")
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError) as error:
        raise PolicyError(f"source does not parse: {error}") from error
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            raise PolicyError("only functions are allowed at module level")
    for node in ast.walk(tree):
        if isinstance(node, BLOCKED_NODES):
            raise PolicyError(f"{type(node).__name__} is not allowed")
        if isinstance(node, ast.Attribute) and (node.attr.startswith("_") or node.attr in BLOCKED_ATTRIBUTES):
            raise PolicyError(f"attribute {node.attr} is not allowed")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise PolicyError(f"name {node.id} is not allowed")
        if isinstance(node, ast.FunctionDef) and node.decorator_list:
            raise PolicyError("decorators are not allowed")
    if not any(node.name == "handle" for node in tree.body if isinstance(node, ast.FunctionDef)):
        raise PolicyError("handle function is missing")
