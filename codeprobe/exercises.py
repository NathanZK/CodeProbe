"""Independent validation and publishing. Nothing becomes practisable without passing this."""
import ast
import json
import re
from importlib.resources import files

from jsonschema import Draft202012Validator

from . import sandbox, store
from .store import UserError

EXERCISE_SCHEMA = json.loads(files(__package__).joinpath("exercise.schema.json").read_text())
CONCEPTS_SCHEMA = json.loads(files(__package__).joinpath("concepts.schema.json").read_text())
MAX_FILE = 2_000_000
MIN_STATEMENTS = 10  # shortcut: catches short exercises, not long statements that dictate the solution; only the guide covers those


def parse(text):
    if len(text) > MAX_FILE:
        raise UserError("The file is larger than 2 MB")
    try:
        value = json.loads(text)
    except (ValueError, RecursionError) as e:
        raise UserError(f"Not valid JSON: {e}") from None
    if not isinstance(value, dict):
        raise UserError("Expected a JSON object")
    return value


def schema_errors(schema, value):
    found = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: str(list(e.absolute_path)))
    return [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message[:300]}" for e in found[:20]]


def source_errors(repo, commit, sources):
    """Every claimed file and symbol must exist in the repository at that commit."""
    try:
        store.git(repo["path"], "cat-file", "-e", f"{commit}^{{commit}}")
    except UserError:
        return [f"commit {commit} does not exist in {repo['name']}"]
    errors = []
    for s in sources:
        try:
            text = store.git(repo["path"], "show", f"{commit}:{s['file']}")
        except UserError:
            errors.append(f"{s['file']} does not exist at commit {commit[:10]}")
            continue
        if not re.search(rf"(?<!\w){re.escape(s['symbol'])}(?!\w)", text):
            errors.append(f"symbol {s['symbol']!r} does not occur in {s['file']}")
    return errors


def save_concepts(concept_map):
    errors = schema_errors(CONCEPTS_SCHEMA, concept_map)
    if not errors:
        repo = store.repo(concept_map["repo"])
        ids = [c["id"] for c in concept_map["concepts"]]
        errors += [f"duplicate concept id {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
        for c in concept_map["concepts"]:
            errors += [f"{c['id']}: unknown prerequisite {p}" for p in c["prerequisites"] if p not in ids or p == c["id"]]
            errors += [f"{c['id']}: {e}" for e in source_errors(repo, concept_map["commit"], c["sources"])]
        used = {c for e in store.exercises() if e["provenance"]["repo"] == repo["name"] for c in e["concepts"]}
        errors += [f"concept {c} is used by a published exercise and cannot be dropped" for c in sorted(used - set(ids))]
    if errors:
        raise UserError("Concept map rejected:\n- " + "\n- ".join(errors))
    store.save_concepts(concept_map)
    return {"saved": len(concept_map["concepts"]), "repo": concept_map["repo"]}


def validate(ex, unverified=False):
    """Check an exercise by schema, by provenance and by running it. Returns a report; `ok` decides."""
    report = {"ok": False, "errors": [], "warnings": [], "checks": []}
    errors, checks = report["errors"], report["checks"]

    errors += schema_errors(EXERCISE_SCHEMA, ex)
    if errors:
        return report
    checks.append("schema")

    public, hidden = ex["tests"]["public"], ex["tests"]["hidden"]
    names = [c["name"] for c in public + hidden]
    errors += [f"duplicate case name {n!r}" for n in sorted({n for n in names if names.count(n) > 1})]
    bodies = [json.dumps({k: v for k, v in c.items() if k in ("args", "init", "steps")}, sort_keys=True) for c in public]
    errors += [f"hidden case {c['name']!r} repeats a public case" for c in hidden
               if json.dumps({k: v for k, v in c.items() if k in ("args", "init", "steps")}, sort_keys=True) in bodies]
    if not any(c.get("edge") for c in hidden):
        errors.append("no hidden case is marked as an edge case")
    for c in public + hidden:
        steps = sandbox.steps_of(ex, c)
        if not any(sandbox.checked(s) for s in steps):
            errors.append(f"case {c['name']!r} checks nothing")
        if "args" in c and ex["entry"]["kind"] == "class":
            errors.append(f"case {c['name']!r}: class exercises need `steps`")
    racing = [c["name"] for c in public + hidden if any("race" in s for s in sandbox.steps_of(ex, c))]
    if ex.get("concurrent") and not racing:
        errors.append("concurrent exercises need at least one case with a race step")
    if racing and not ex.get("concurrent"):
        errors.append("cases use race steps, so `concurrent` must be true")
    for label in ("starter_code", "support_code", "reference_solution"):
        try:
            ast.parse(ex.get(label, ""))
        except (SyntaxError, ValueError, RecursionError) as e:
            errors.append(f"{label} is not valid Python: {e}")

    p = ex["provenance"]
    known = next((r for r in store.repos() if r["name"] == p["repo"]), None)
    if known:
        errors += [f"provenance: {e}" for e in source_errors(known, p["commit"], p["sources"])]
        mapped = {c["id"] for c in (known["concept_map"] or {}).get("concepts", [])}
        errors += [f"concept {c!r} is not in the concept map of {p['repo']}" for c in ex["concepts"] if c not in mapped]
        if not errors:
            checks.append("provenance: every file and symbol exists at the commit")
    elif unverified:
        report["warnings"].append(f"repository {p['repo']!r} is not connected here, so provenance was not verified")
    else:
        errors.append(f"repository {p['repo']!r} is not connected, so provenance cannot be verified")
    if errors:
        return report

    for attempt in (1, 2):
        result = sandbox.grade(ex, ex["reference_solution"], hidden=True)
        if result["status"] != "accepted":
            errors += [f"reference solution fails {c['name']!r}: {failure(c)}" for c in result["cases"] if c["status"] != "pass"]
            return report
    checks.append(f"reference solution passes all {result['total']} cases, twice")
    size = sum(isinstance(n, ast.stmt) and not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) for n in ast.walk(ast.parse(ex["reference_solution"])))
    if size < MIN_STATEMENTS:
        errors.append(f"the exercise is trivial: its reference solution has {size} statements, at least {MIN_STATEMENTS} are needed. "
                      "`def` and `class` lines do not count. Build the rule into the behaviour around it (state, several operations, failure cases).")
    report["interleavings"] = {c["name"]: c["interleavings"] for c in result["cases"] if "interleavings" in c}

    starter = sandbox.grade(ex, ex["starter_code"], hidden=True)
    if starter["status"] == "load_error":
        errors.append(f"starter code does not load: {failure(starter['cases'][0])}")
    elif starter["status"] == "accepted":
        errors.append("starter code already passes every case")
    else:
        checks.append("starter code loads and does not pass")

    hidden_names = {c["name"] for c in hidden}
    report["wrong_solutions"] = []
    only_by_race = False
    for i, wrong in enumerate(ex["wrong_solutions"]):
        result = sandbox.grade(ex, wrong["code"], hidden=True)
        caught = [c["name"] for c in result["cases"] if c["status"] != "pass"]
        report["wrong_solutions"].append({"why": wrong["why"], "caught_by": caught, "passed": result["passed"], "total": result["total"]})
        if result["status"] == "load_error":
            errors.append(f"wrong_solutions[{i}] does not load: {failure(result['cases'][0])}")
        elif not hidden_names & set(caught):
            errors.append(f"wrong_solutions[{i}] is not rejected by any hidden case: {wrong['why']}")
        elif result["passed"] == 0:
            errors.append(f"wrong_solutions[{i}] fails every case, so it is not a plausible mistake")
        only_by_race |= bool(caught) and set(caught) <= set(racing)
    if ex.get("concurrent") and not only_by_race:
        errors.append("concurrent exercises need a wrong solution that only race cases catch")
    if not errors:
        checks.append(f"all {len(ex['wrong_solutions'])} wrong solutions are rejected by hidden cases")
        if ex["entry"]["kind"] == "class":
            errors += [f"`{method}` crashes with {error} in the reference solution when it is the first call. Handle the initial state, and add that case."
                       for method, error in crashes_when_first(ex)]
        for kind, line, code in unchecked(ex):
            if kind == "statement":
                errors.append(f"reference solution line {line} (`{code}`) can be removed and no case notices. Add the missing case, and state the rule "
                              "if the statement does not; or remove the line if nothing depends on it.")
            elif kind == "return":  # often a shortcut that only saves time
                report["warnings"].append(f"reference solution line {line} (`{code}`) can be removed and no case notices. Is a case missing?")
            else:
                report["warnings"].append(f"no case has the exact boundary of `{code}` (reference solution line {line}). Add one, unless both sides give the same answer.")
    if not errors:
        checks.append("every statement of the reference solution is needed by some case")
    report["ok"] = not errors
    return report


def crashes_when_first(ex):
    """Call each method of a class exercise on a fresh object. Yields the calls where the reference uses state it never set up."""
    seen = set()
    for case in ex["tests"]["public"] + ex["tests"]["hidden"]:
        for step in sandbox.steps_of(ex, case):
            for call in step["race"].values() if "race" in step else [step]:
                if "call" not in call or "on" in call or call["call"] in seen or '"$ref"' in json.dumps(call) and '"$as"' not in json.dumps(case.get("init", [])):
                    continue
                seen.add(call["call"])
                first = {"name": "first call", "init": case.get("init", []), "steps": [{"call": call["call"], "args": call.get("args", [])}]}
                types = (sandbox.run_case(ex, ex["reference_solution"], first).get("error") or {}).get("types", [])
                if {"AttributeError", "NameError"} & set(types):
                    yield call["call"], types[0]


def unchecked(ex):
    """Remove each statement of the reference, then move each boundary. Yields (kind, line, code) for what no case notices."""
    cases = ex["tests"]["public"] + ex["tests"]["hidden"]
    other = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}
    total = sum(1 for _ in ast.walk(ast.parse(ex["reference_solution"])))
    for i in range(total):
        tree = ast.parse(ex["reference_solution"])
        node = list(ast.walk(tree))[i]
        code, kind = ast.unparse(node), None
        if isinstance(node, ast.Compare) and type(node.ops[0]) in other:
            kind, node.ops[0] = "boundary", other[type(node.ops[0])]()
        for field in ("body", "orelse", "finalbody"):
            for k, s in enumerate(getattr(node, field, None) if isinstance(getattr(node, field, None), list) else []):
                docstring = isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)
                empty_return = isinstance(s, ast.Return) and ast.unparse(s) in ("return", "return None")
                if docstring or empty_return or not isinstance(s, (ast.Assign, ast.AugAssign, ast.Expr, ast.Delete, ast.Raise, ast.Return)):
                    continue
                getattr(node, field)[k] = ast.copy_location(ast.Pass(), s)
                if all(sandbox.run_case(ex, ast.unparse(tree), c)["status"] == "pass" for c in cases):
                    yield "return" if isinstance(s, ast.Return) else "statement", s.lineno, ast.unparse(s)
                getattr(node, field)[k] = s
        if kind and all(sandbox.run_case(ex, ast.unparse(tree), c)["status"] == "pass" for c in cases):
            yield kind, node.lineno, code


def failure(case):
    """One line saying what went wrong, for validation reports."""
    error = case.get("error") or {}
    if case.get("hidden"):  # reports reach the browser, so no values from hidden cases
        error = error and {**error, "message": ""}
    text = case["status"]
    if error:
        text += f" ({(error['types'] or ['exception'])[0]} {error['message']} at line {error['line']})"
    for row in [] if case.get("hidden") else case.get("rows", []):
        if not row["ok"]:
            text += f" at {json.dumps(row['step'])[:300]}, got {json.dumps(row.get('got'))[:200]}"
    return text


def publish(ex, reason=None, unverified=False):
    report = validate(ex, unverified)
    if not report["ok"]:
        return {**report, "published": False}
    path = store.exercise_path(ex["id"])
    is_new = not path.exists()
    if not is_new and store.exercise(ex["id"]) != ex:
        # History refers to the published text, so it never changes under an id.
        report["errors"].append(f"exercise id {ex['id']!r} is taken by a different exercise; choose a new id")
        return {**report, "ok": False, "published": False}
    store.write_atomic(path, json.dumps(ex, indent=2, ensure_ascii=False))
    return {**report, "published": True, "id": ex["id"], "answered_session": is_new and store.answer_session(ex["id"], reason)}


def import_inbox():
    """Filesystem contract: agents drop <name>.json into inbox/. Accepted files leave it; rejected ones get a report."""
    inbox, results = store.home() / "inbox", []
    inbox.mkdir(parents=True, exist_ok=True)
    for path in sorted(inbox.glob("[!.]*.json")):
        if path.name.endswith(".report.json"):
            continue
        try:
            result = publish(parse(path.read_text()))
        except (UserError, UnicodeDecodeError, sandbox.SandboxError) as e:
            result = {"ok": False, "published": False, "errors": [str(e)]}
        report = path.with_suffix(".report.json")
        if result["published"]:
            path.unlink()
            report.unlink(missing_ok=True)
        else:
            store.write_atomic(report, json.dumps(result, indent=2))
        results.append({"file": path.name, **result})
    return results


def inbox_files():
    return [p.name for p in sorted((store.home() / "inbox").glob("[!.]*.json")) if not p.name.endswith(".report.json")]
