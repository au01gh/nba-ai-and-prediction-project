"""get_calculation: plain arithmetic done in code, so the model never does math itself."""

import ast
import operator

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
}

CALC_TOOL = {
    "type": "function",
    "function": {
        "name": "get_calculation",
        "description": (
            "Work out arithmetic with + - * / and parentheses, e.g. (23 - 14 + 13 - 6) / 2. "
            "Use it for any number no other tool gives directly, with numbers taken from "
            "tool results."
        ),
        "parameters": {
            "type": "object",
            "properties": {"expression": {"type": "string", "description": "e.g. 50 - 14"}},
            "required": ["expression"],
        },
    },
}


def evaluate(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](evaluate(node.left), evaluate(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](evaluate(node.operand))
    raise ValueError("Only numbers, + - * / and parentheses are allowed.")


def get_calculation(expression):
    if len(expression) > 200:
        raise ValueError("Expression is too long.")
    try:
        result = evaluate(ast.parse(expression, mode="eval").body)
    except (SyntaxError, ZeroDivisionError) as e:
        raise ValueError(f"Cannot calculate {expression!r}: {e}") from None
    return {"expression": expression, "result": round(result, 4)}
