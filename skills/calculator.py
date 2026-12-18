"""Safe math calculator skill supporting Tamil, English, and Tanglish expressions."""

from __future__ import annotations

import ast
import logging
import math
import operator
import re
from typing import Any

from core.lang_utils import float_to_tamil, get_response
from skills import SkillSpec

logger = logging.getLogger("jarvis.skills.calculator")

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _safe_eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _safe_eval(node.left)
        right = _safe_eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent too large")
        return float(_BIN_OPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return float(_UNARY_OPS[type(node.op)](_safe_eval(node.operand)))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fn_name = node.func.id
        if fn_name == "sqrt" and len(node.args) == 1:
            return math.sqrt(_safe_eval(node.args[0]))
    raise ValueError("Unsupported math expression")


def _extract_expression(text: str) -> str:
    expr = text.lower()
    replacements = (
        ("கூட்டல்", "+"), ("கழித்தல்", "-"), ("பெருக்கல்", "*"), ("வகுத்தல்", "/"),
        ("kootal", "+"), ("kazhithal", "-"), ("perukkal", "*"), ("vaguthal", "/"),
        ("plus", "+"), ("minus", "-"), ("multiplied by", "*"), ("times", "*"),
        ("into", "*"), ("divided by", "/"), ("over", "/"), ("power", "**"),
        ("square root of", "sqrt("), ("x", "*"), ("×", "*"), ("÷", "/"),
    )
    for src, dst in replacements:
        expr = re.sub(rf"\b{re.escape(src)}\b" if src.isascii() else re.escape(src), f" {dst} ", expr)

    if "sqrt(" in expr and ")" not in expr:
        expr = re.sub(r"sqrt\(\s*(\d+(?:\.\d+)?)", r"sqrt(\1)", expr)

    # Keep only valid math characters
    expr = re.sub(r"[^0-9+\-*/().%sqrt\s]", " ", expr)
    return " ".join(expr.split())


def handle(query: str, context: dict[str, Any]) -> str:
    """Evaluate a math expression safely and reply in Tamil or English."""
    lang = context.get("lang", "ta")
    responses = context.get("responses", {})
    try:
        expr = _extract_expression(query)
        if not expr or not re.search(r"\d", expr):
            return get_response(responses, "calculator.invalid", lang)

        tree = ast.parse(expr, mode="eval")
        val = _safe_eval(tree)
        rounded = round(val, 4)
        res_str = str(int(rounded)) if rounded.is_integer() else str(rounded)
        return get_response(
            responses,
            "calculator.result",
            lang,
            expr=expr,
            result=res_str,
            result_ta=float_to_tamil(res_str),
        )
    except ZeroDivisionError:
        return get_response(responses, "calculator.zero_div", lang)
    except Exception as exc:
        logger.debug("Calculator could not parse '%s': %s", query, exc)
        return get_response(responses, "calculator.invalid", lang)


def register() -> SkillSpec:
    """Register the calculator skill plugin."""
    return SkillSpec(
        name="calculator",
        description="Evaluate arithmetic calculations.",
        keywords={
            "ta": ["கணக்கிடு", "கூட்டல்", "கழித்தல்", "பெருக்கல்", "வகுத்தல்", "எவ்வளவு"],
            "tanglish": ["calculate pannu", "kanakku", "evlo"],
            "en": ["calculate", "compute", "what is", "plus", "minus", "times", "divided by", "sqrt"],
        },
        handler=handle,
        priority=1,
    )
