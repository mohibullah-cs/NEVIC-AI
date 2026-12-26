"""A safe calculator. It walks Python's syntax tree and never calls eval()."""
import ast
import math
import operator

from .registry import ToolError, registry

MAX_LENGTH = 300
MAX_BITS = 4000  # about 1200 digits

BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
          ast.Mod: operator.mod, ast.Pow: operator.pow}
UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


def _factorial(n):
    if n != int(n) or not 0 <= n <= 500:
        raise ToolError("factorial needs a whole number from 0 to 500.")
    return math.factorial(int(n))


FUNCTIONS = {
    "sqrt": math.sqrt, "abs": abs, "round": round, "floor": math.floor, "ceil": math.ceil,
    "log": math.log, "log10": math.log10, "log2": math.log2, "exp": math.exp,
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin,
    "acos": math.acos, "atan": math.atan, "radians": math.radians,
    "degrees": math.degrees, "factorial": _factorial, "min": min, "max": max,
}


def _check(value):
    if isinstance(value, complex):
        raise ToolError("The result is not a real number.")
    if isinstance(value, int) and value.bit_length() > MAX_BITS:
        raise ToolError("The number is too large.")
    return value


def _eval(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return _check(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
        left, right = _eval(node.left), _eval(node.right)
        # Refuse huge powers before Python spends minutes computing them.
        if isinstance(node.op, ast.Pow) and abs(left) > 1 and right * math.log2(abs(left)) > MAX_BITS:
            raise ToolError("The number is too large.")
        return _check(BINARY[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
        return UNARY[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in CONSTANTS:
        return CONSTANTS[node.id]
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in FUNCTIONS and not node.keywords):
        args = [_eval(a) for a in node.args]
        if node.func.id == "round" and len(args) > 1 and abs(args[1]) > 100:
            raise ToolError("round() precision is too large.")
        return _check(FUNCTIONS[node.func.id](*args))
    raise ToolError("Only numbers, + - * / // % **, parentheses and math functions are allowed.")


def evaluate(expression: str):
    expression = expression.strip().replace("^", "**").replace("×", "*").replace("÷", "/")
    if not expression or len(expression) > MAX_LENGTH:
        raise ToolError(f"Expression must be 1 to {MAX_LENGTH} characters.")
    try:
        result = _eval(ast.parse(expression, mode="eval").body)
        if isinstance(result, float):
            if not math.isfinite(result):
                raise ToolError("The result is not a finite number.")
            result = float(f"{result:.15g}")  # hide noise such as 0.30000000000000004
            if result.is_integer() and abs(result) < 1e15:
                result = int(result)  # show 8235 rather than 8235.0
        return result
    except ZeroDivisionError:
        raise ToolError("Division by zero.") from None
    except OverflowError:
        raise ToolError("The number is too large.") from None
    except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
        raise ToolError("Could not evaluate that expression.") from None


@registry.tool(
    "Evaluate a math expression exactly. Supports + - * / // % ** ( ), sqrt, log, log10, "
    "trigonometry (radians), factorial, round, min, max, pi and e. "
    "Write percentages as multiplication, e.g. 15% of 80 is 0.15*80. No commas in numbers.",
    {"expression": {"type": "string", "description": "For example: (1250*3) / 7"}},
    ["expression"],
)
def calculator(expression: str):
    return {"expression": expression, "result": evaluate(expression)}
