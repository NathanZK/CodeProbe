"""Small changes to a reference solution. A test suite that accepts one of them has a gap, or the change makes no difference."""
import ast
from concurrent.futures import ThreadPoolExecutor

from . import sandbox

BOUNDARY = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}
OPERATOR = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In,
            ast.And: ast.Or, ast.Or: ast.And, ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Add, ast.FloorDiv: ast.Mult, ast.Div: ast.Mult, ast.Mod: ast.FloorDiv}
REMOVABLE = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Assert, ast.Expr, ast.Delete, ast.Raise, ast.Return, ast.Break, ast.Continue)


def changes(node):
    """Yields (kind, line, before, field, index, replacement) for one node. `index` is None when the field is not a list."""
    def text(n):
        return ast.unparse(n).split("\n")[0]

    for field in ("body", "orelse", "finalbody"):
        for i, s in enumerate(getattr(node, field, None) if isinstance(getattr(node, field, None), list) else []):
            if isinstance(s, (ast.With, ast.AsyncWith)) and not any(w.optional_vars for w in s.items):
                yield "guard", s.lineno, text(s), field, i, ast.If(ast.Constant(True), s.body, [])
            docstring = isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)
            empty_return = isinstance(s, ast.Return) and ast.unparse(s) in ("return", "return None")
            declared = isinstance(s, ast.AnnAssign) and s.value is None
            if isinstance(s, REMOVABLE) and not docstring and not empty_return and not declared:
                kind = "exit" if isinstance(s, (ast.Return, ast.Break, ast.Continue)) else "statement"
                yield kind, s.lineno, text(s), field, i, ast.Pass()
    if isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            for kind, table in (("boundary", BOUNDARY), ("operator", OPERATOR)):
                if type(op) in table:
                    yield kind, node.lineno, text(node), "ops", i, table[type(op)]()
    if isinstance(node, (ast.BoolOp, ast.BinOp, ast.AugAssign)) and type(node.op) in OPERATOR:
        yield "operator", node.lineno, text(node), "op", None, OPERATOR[type(node.op)]()
    if isinstance(node, (ast.If, ast.While, ast.IfExp)):
        for value in (False,) if isinstance(node, ast.While) else (True, False):
            yield "condition", node.lineno, f"{text(node.test)} -> {value}", "test", None, ast.Constant(value)
    if isinstance(node, ast.comprehension):
        for i, test in enumerate(node.ifs):
            yield "condition", test.lineno, f"{text(test)} -> True", "ifs", i, ast.Constant(True)
    if isinstance(node, ast.Constant) and type(node.value) in (int, bool):
        yield "constant", node.lineno, repr(node.value), "value", None, node.value + 1 if type(node.value) is int else not node.value
    if isinstance(node, ast.Name) and node.id in ("min", "max"):
        yield "operator", node.lineno, node.id, "id", None, "max" if node.id == "min" else "min"


def mutants(source):
    """Yields {kind, line, before, code} for every change that alters the program."""
    tree = ast.parse(source)
    seen = {ast.unparse(tree)}
    for node in list(ast.walk(tree)):
        for kind, line, before, field, i, new in list(changes(node)):
            holder, key = (node.__dict__, field) if i is None else (getattr(node, field), i)
            old, holder[key] = holder[key], new
            code = ast.unparse(tree)
            holder[key] = old
            if code not in seen:
                seen.add(code)
                yield {"kind": kind, "line": line, "before": before, "code": code}


def survivors(ex):
    """Run every case on every mutant. Returns (number of mutants, the ones no case noticed)."""
    cases = sorted(ex["tests"]["public"] + ex["tests"]["hidden"], key=lambda c: "race" in str(c.get("steps")))  # cheap ones first
    found = list(mutants(ex["reference_solution"]))

    def survives(mutant):
        return all(sandbox.run_case(ex, mutant["code"], c)["status"] == "pass" for c in cases)

    with ThreadPoolExecutor(6) as pool:
        alive = list(pool.map(survives, found))
    return len(found), [m for m, a in zip(found, alive) if a]
