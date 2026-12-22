"""Test cases the user types, in the syntax the app prints. Parsed with `ast` and never evaluated."""
import ast
import math
import re

from .store import UserError

MAX_CASES, MAX_CHARS, MAX_LINES = 10, 4000, 30
FORMAT = "Write one call per line, with plain Python values."


def lines_of(ex, fields):
    """The input fields of the app, turned into one call per line: {"params": [...]} or {"ops": "[...]", "args": "[[...]]"}."""
    def read(text):
        if not isinstance(text, str) or len(text) > MAX_CHARS:
            raise UserError(f"Each field is text of at most {MAX_CHARS} characters")
        try:
            return ast.parse(text.strip(), mode="eval").body
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            raise UserError(f"Cannot read {text.strip()[:60]!r}. Write plain Python values.") from None

    try:
        if isinstance(fields.get("params"), list):
            return f"{ex['entry']['name']}({', '.join(ast.unparse(read(f)) for f in fields['params'])})"
        ops, args = read(fields.get("ops")), read(fields.get("args"))
        if not (isinstance(ops, ast.List) and all(isinstance(o, ast.Constant) and isinstance(o.value, str) and re.fullmatch(r"[A-Za-z_][\w.]*", o.value) for o in ops.elts)):
            raise UserError('Operations are a list of names, such as ["get", "add"]')
        if not (isinstance(args, ast.List) and all(isinstance(a, ast.List) for a in args.elts) and len(args.elts) == len(ops.elts)):
            raise UserError("Arguments are a list with one list for each operation")
        lines = []
        for op, given in zip(ops.elts, args.elts):
            inside = ", ".join(ast.unparse(a) for a in given.elts)
            lines.append(f"advance {inside}" if op.value == "advance" else f"{op.value}({inside})")
        return "\n".join(lines)
    except (RecursionError, ValueError):
        raise UserError("These fields cannot be read. Write plain Python values.") from None


def parse(ex, text):
    """`Cache(db := Store({...}))`, `get("a")`, `db.count()`, `advance 5` -> the exercise's case format."""
    if isinstance(text, dict):
        text = lines_of(ex, text)
    if not isinstance(text, str) or len(text) > MAX_CHARS:
        raise UserError(f"A test case is text of at most {MAX_CHARS} characters")
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]
    if len(lines) > MAX_LINES:
        raise UserError(f"A test case has at most {MAX_LINES} lines")
    classes = {n.name for n in ast.parse(ex.get("support_code", "")).body if isinstance(n, ast.ClassDef) and not n.name.startswith("_")}
    known, case = set(), {"steps": []}
    kind, name = ex["entry"]["kind"], ex["entry"]["name"]

    def value(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, int, float, type(None))):
            if isinstance(node.value, float) and not math.isfinite(node.value) or isinstance(node.value, int) and abs(node.value) >= 10**100:
                raise UserError("That number is too large")
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant) and type(node.operand.value) in (int, float):
            return -value(node.operand)
        if isinstance(node, (ast.List, ast.Tuple)):
            return [value(v) for v in node.elts]
        if isinstance(node, ast.Dict):
            keys = [k.value if isinstance(k, ast.Constant) else None for k in node.keys]
            if not all(isinstance(k, str) and not k.startswith("$") for k in keys):
                raise UserError("Dictionary keys must be strings")
            return {k: value(v) for k, v in zip(keys, node.values)}
        if isinstance(node, ast.Name) and node.id in known:
            return {"$ref": node.id}
        if isinstance(node, ast.NamedExpr) and isinstance(node.value, ast.Call) and not node.target.id.startswith("_"):
            made = value(node.value)
            known.add(node.target.id)
            return {**made, "$as": node.target.id}
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in classes and not node.keywords:
            return {"$new": node.func.id, "args": [value(a) for a in node.args]}
        raise UserError(f"{ast.unparse(node)[:60]!r} is not a value you can use. {FORMAT}")

    for number, line in enumerate(lines):
        wait = re.fullmatch(r"advance\s+(\d{1,9}(\.\d{1,9})?)", line)
        if wait:
            seconds = float(wait[1]) if wait[2] else int(wait[1])
            if not seconds or (kind == "class" and not number):
                raise UserError(f"line {number + 1}: advance needs a positive number, after the constructor")
            case["steps"].append({"advance": seconds})
            continue
        try:
            node = ast.parse(line, mode="eval").body
            if not isinstance(node, ast.Call) or node.keywords:
                raise UserError(FORMAT)
            func = node.func
            if isinstance(func, ast.Name):
                on, call = None, func.id
            elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in known:
                on, call = func.value.id, func.attr
            else:
                raise UserError(FORMAT)
            if kind == "class" and not number:
                if on or call != name:
                    raise UserError(f"the first line must create the object: {name}(...)")
                case["init"] = [value(a) for a in node.args]
                continue
            if call.startswith("_") or (not on and kind == "function" and call != name):
                raise UserError(f"{call!r} cannot be called. {FORMAT}")
            case["steps"].append({"call": call, "args": [value(a) for a in node.args], **({"on": on} if on else {})})
        except UserError as e:
            raise UserError(f"line {number + 1}: {e}") from None
        except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
            raise UserError(f"line {number + 1}: cannot read this line. {FORMAT}") from None
    if not case["steps"]:
        raise UserError(f"Add at least one call. {FORMAT}")
    return case


def parse_all(ex, picked, revealed=frozenset()):
    """The cases Run was asked for, in order: an untouched example as {"example": index}, a hidden case a submission
    has shown as {"revealed": name}, anything else as text."""
    if not isinstance(picked, list) or len(picked) > MAX_CASES:
        raise UserError(f"cases must be a list of at most {MAX_CASES} test cases")
    public, cases = ex["tests"]["public"], []
    for number, item in enumerate(picked, 1):
        name = f"Case {number}"
        if isinstance(item, str) or isinstance(item, dict) and ("ops" in item or "params" in item):
            if isinstance(item, str) and not item.strip():
                continue  # an empty box must not stop the run
            try:
                cases.append({**parse(ex, item), "name": name, "typed": True})
            except UserError as e:
                raise UserError(f"{name}: {e}") from None
        elif isinstance(item, dict) and type(item.get("example")) is int and 0 <= item["example"] < len(public):
            cases.append({**public[item["example"]], "name": name})
        elif isinstance(item, dict) and isinstance(item.get("revealed"), str) and item["revealed"] in revealed:
            case = next((c for c in ex["tests"]["hidden"] if c["name"] == item["revealed"]), None)
            if not case:
                raise UserError(f"{name}: not a test case")
            cases.append({**case, "name": name})
        else:
            raise UserError(f"{name}: not a test case")
    if not cases:
        raise UserError("Add at least one test case")
    return cases
