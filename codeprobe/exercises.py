"""Independent validation and publishing. Nothing becomes practisable without passing this."""
import ast
import json
import re
import time
from importlib.resources import files

from jsonschema import Draft202012Validator

from . import learning, mutation, sandbox, store
from .store import UserError

EXERCISE_SCHEMA = json.loads(files(__package__).joinpath("exercise.schema.json").read_text())
CONCEPTS_SCHEMA = json.loads(files(__package__).joinpath("concepts.schema.json").read_text())
NOTES = ("topics", "similar", "lesson", "references")  # said about a problem and not part of it, so they can be added later
MAX_FILE = 2_000_000
MIN_MUTATION = 80  # percent; suites whose only survivors make no difference reached 82 to 100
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
    said = lambda e: e.schema.get("description", e.message) if e.validator in ("anyOf", "oneOf") else e.message  # "not valid under any schema" helps nobody
    return [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {said(e)[:300]}" for e in found[:20]]


def source_errors(repo, commit, sources):
    """Every claimed file and symbol must exist in the repository at that commit."""
    if not commit:
        return ["a source names a file, so the commit is needed"]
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


@store.locked()
def save_concepts(concept_map, replace=False):
    """Concepts and topics that are saved already and missing from the new map stay, unless `replace` is set."""
    errors, kept = schema_errors(CONCEPTS_SCHEMA, concept_map), {}
    if not errors:
        kind = concept_map.get("kind", "repository")
        repo = next((r for r in store.repos() if r["name"] == concept_map["repo"]), None)
        if kind == "repository" or repo and repo["kind"] != kind:
            repo = store.repo(concept_map["repo"])  # says how to connect it, if it is not
            if repo["kind"] != kind:
                raise UserError(f"{repo['name']} is saved as a {repo['kind']} already. Choose another name")
        repo = repo or {"concept_map": None, "path": ""}
        if not replace:
            urls = {x["id"]: x.get("url") for x in (repo["concept_map"] or {}).get("references", [])}
            errors += [f"references: {x['id']} already names {urls[x['id']]}; choose another id, or send the complete map with `replace`"
                       for x in concept_map.get("references", []) if x.get("id") in urls and x.get("url") != urls[x["id"]]]
            for key in ("topics", "concepts", "references"):
                new = {x["id"] for x in concept_map.get(key, [])}
                kept[key] = [x for x in (repo["concept_map"] or {}).get(key, []) if x["id"] not in new]
                if kept[key]:
                    concept_map = {**concept_map, key: concept_map.get(key, []) + kept[key]}
        ids = [c["id"] for c in concept_map["concepts"]]
        errors += [f"duplicate concept id {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
        topics = [t["id"] for t in concept_map.get("topics", [])]
        errors += [f"duplicate topic id {i}" for i in sorted({i for i in topics if topics.count(i) > 1})]
        for r in concept_map.get("references", []):
            errors += [f"references: {r.get('id')}: {e}" for e in schema_errors(EXERCISE_SCHEMA["properties"]["references"]["items"], r)]
            if r.get("kind") in ("file", "commit"):
                errors.append(f"references: {r.get('id')}: a {r['kind']} belongs to a repository")
        cited = {r.get("id") for r in concept_map.get("references", [])}
        for t in concept_map.get("topics", []) if repo["path"] else []:
            for path in t["paths"]:
                try:
                    store.git(repo["path"], "cat-file", "-e", f"{concept_map['commit']}:{path.rstrip('/')}")
                except UserError:
                    errors.append(f"{t['id']}: {path} does not exist at commit {concept_map['commit'][:10]}")
        for c in concept_map["concepts"]:
            if topics and "topic" not in c:
                errors.append(f"{c['id']}: names no area")
            elif "topic" in c and c["topic"] not in topics:
                errors.append(f"{c['id']}: unknown area {c['topic']}")
            errors += [f"{c['id']}: unknown prerequisite {p}" for p in c["prerequisites"] if p not in ids or p == c["id"]]
            if repo["path"]:
                errors += [f"{c['id']}: {e}" for e in ["a repository's sources are files"] * any("ref" in s for s in c["sources"])
                           or source_errors(repo, concept_map["commit"], c["sources"])]
            else:
                errors += [f"{c['id']}: unknown reference {s.get('ref', s.get('file'))}" for s in c["sources"] if s.get("ref") not in cited]
        used = {c for e in store.exercises() if e["provenance"]["repo"] == concept_map["repo"] for c in e["concepts"]}
        errors += [f"concept {c} is used by a published exercise and cannot be dropped" for c in sorted(used - set(ids))]
    if errors:
        raise UserError("Concept map rejected:\n- " + "\n- ".join(errors))
    store.save_concepts(concept_map)
    return {"saved": len(concept_map["concepts"]), "repo": concept_map["repo"], **{f"kept_{k}": [x["id"] for x in v] for k, v in kept.items() if v}}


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
    if ex["schema_version"] >= 2:
        errors += [f"public case {c['name']!r} needs an explanation: why is this the result?" for c in public if not c.get("explanation")]
    errors += untraced(ex)
    original = None
    if ex.get("harder") and ex["schema_version"] == 1:
        errors.append("harder: needs schema_version 2 or later, where every rule is named")
    if ex["schema_version"] >= 2:
        others = {e["id"]: e for e in store.exercises() if e["id"] != ex["id"] and e["provenance"]["repo"] == ex["provenance"]["repo"]}
        same = [i for i, e in others.items() if e["concepts"][0] == ex["concepts"][0]]
        if same and "variant_of" not in ex and not store.exercise_path(ex["id"]).exists():
            errors.append(f"{same[0]} already practises {ex['concepts'][0]}. If this one requires a different behaviour, set variant_of and adds; if not, it is a duplicate")
        if "variant_of" in ex and ex["variant_of"] not in others and not unverified:
            errors.append(f"variant_of: {ex['variant_of']} is not published")
        original = others.get(ex["variant_of"]) if ex.get("harder") else None
        if original and learning.LEVELS.index(ex["difficulty"]) < learning.LEVELS.index(original["difficulty"]):
            errors.append(f"harder: this is labelled {ex['difficulty']}, but its original is {original['difficulty']}")
    racing = [c["name"] for c in public + hidden if any("race" in s for s in sandbox.steps_of(ex, c))]
    if ex.get("concurrent") and not racing:
        errors.append("concurrent exercises need at least one case with a race step")
    races = [s["race"] for c in hidden for s in sandbox.steps_of(ex, c) if "race" in s]
    if ex["entry"]["kind"] == "class" and races and not any("on" in call for race in races for call in race.values()):
        report["warnings"].append("all overlapping calls go to one object, so a lock inside it is enough to pass. "
                                  "If the statement speaks of several processes, let one call come from outside, with `on` and the support code")
    if racing and not ex.get("concurrent"):
        errors.append("cases use race steps, so `concurrent` must be true")
    for label in ("starter_code", "support_code", "reference_solution"):
        try:
            ast.parse(ex.get(label, ""))
        except (SyntaxError, ValueError, RecursionError) as e:
            errors.append(f"{label} is not valid Python: {e}")

    p = ex["provenance"]
    found, warnings = note_errors(ex)
    errors += found
    report["warnings"] += warnings
    known = next((r for r in store.repos() if r["name"] == p["repo"]), None)
    if known:
        errors += [f"provenance: {e}" for e in origin_errors(ex, known)]
        mapped = {c["id"] for c in (known["concept_map"] or {}).get("concepts", [])}
        errors += [f"concept {c!r} is not in the concept map of {p['repo']}" for c in ex["concepts"] if c not in mapped]
        if not errors:
            checks.append("provenance: every file and symbol exists at the commit" if known["path"] else "provenance: every source is in the saved map")
    elif unverified:
        report["warnings"].append(f"source {p['repo']!r} is not connected here, so provenance was not verified")
    else:
        errors.append(f"source {p['repo']!r} is not connected, so provenance cannot be verified. Connect the repository, or save the concept map of the book, article or topic")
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
    elif ex.get("task") == "fix" and any(c["status"] != "pass" for c in starter["cases"][:len(public)]):
        errors.append("the starter of a `fix` task is a program with a hidden fault, so it passes the examples; this one does not")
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
        for r in wrong.get("breaks", []):
            if not {c["name"] for c in hidden if r in c.get("covers", [])} & set(caught):
                errors.append(f"requirement {r}: the hidden cases covering it accept wrong_solutions[{i}], which breaks it")
        only_by_race |= bool(caught) and set(caught) <= set(racing)
    if original:
        rivals = [e["id"] for e in store.exercises() if e.get("harder") and e["variant_of"] == original["id"] and e["id"] != ex["id"]]
        if rivals:
            report["warnings"].append(f"{original['id']} already has a harder version: {', '.join(rivals)}. Publish another one only if something else about the world changes")
        result = sandbox.grade(ex, original["reference_solution"], hidden=True)
        report["earlier_solution"] = {"passed": result["passed"], "total": result["total"], "rejected_by": [c["name"] for c in result["cases"] if c["status"] != "pass"]}
        if result["status"] == "accepted":
            errors.append(f"harder: the reference solution of {original['id']} already passes every case, so nothing has to be worked out again")
        elif result["passed"] == 0:
            report["warnings"].append(f"the reference solution of {original['id']} passes no case, so this shows nothing about whether its design still works. "
                                      "Make sure that one wrong solution is that design, adapted to the new interface")
    if ex.get("concurrent") and not only_by_race:
        errors.append("concurrent exercises need a wrong solution that only race cases catch")
    if not errors:
        checks.append(f"all {len(ex['wrong_solutions'])} wrong solutions are rejected by hidden cases")
        if ex["entry"]["kind"] == "class":
            errors += [f"`{method}` crashes with {error} in the reference solution when it is the first call. Handle the initial state, and add that case."
                       for method, error in crashes_when_first(ex)]
        total, alive = mutation.survivors(ex)
        report["mutation"] = {"rejected": total - len(alive), "total": total, "survivors": [{k: m[k] for k in ("kind", "line", "before")} for m in alive]}
        if (total - len(alive)) * 100 < MIN_MUTATION * total:
            errors.append(f"the cases reject only {total - len(alive)} of the small changes to the reference, out of {total}. At least {MIN_MUTATION} % are needed: see mutation.survivors")
        for m in alive:
            kind, line, code = m["kind"], m["line"], m["before"]
            if kind == "statement":
                errors.append(f"reference solution line {line} (`{code}`) can be removed and no case notices. Add the missing case, and state the rule "
                              "if the statement does not; or remove the line if nothing depends on it.")
            elif kind == "exit":  # often a shortcut that only saves time
                report["warnings"].append(f"reference solution line {line} (`{code}`) can be removed and no case notices. Is a case missing?")
            elif kind != "boundary":
                report["warnings"].append(f"reference solution line {line}: no case notices a changed {kind} in `{code}`. Add a case, unless the change makes no difference.")
            else:
                report["warnings"].append(f"no case has the exact boundary of `{code}` (reference solution line {line}). Add one, unless both sides give the same answer.")
    if not errors:
        checks.append("every statement of the reference solution is needed by some case")
    report["ok"] = not errors
    return report


def note_errors(ex):
    """Topics, similar problems, lesson and references: what can be checked without the source. Returns errors and warnings."""
    errors, warnings, lesson, p = [], [], ex.get("lesson", {}), ex["provenance"]
    vocabulary = {t["id"] for t in learning.TOPICS}
    reasons = {r["id"] for r in ex.get("requirements", [])} or {c["name"] for c in ex["tests"]["hidden"]}
    mine = [t["id"] for t in ex.get("topics", [])]
    errors += [f"topics: {t} is not in the vocabulary; see `topics`" for t in mine if t not in vocabulary]
    errors += [f"topics: {t} is named twice" for t in {t for t in mine if mine.count(t) > 1}]
    errors += [f"topics: {t['id']}: nothing here is called {b!r}" for t in ex.get("topics", []) for b in t["because"] if b not in reasons]

    ids = [r["id"] for r in ex.get("references", [])]
    errors += [f"references: {i} is defined twice" for i in {i for i in ids if ids.count(i) > 1}]
    parts = [part for key, part in lesson.items() if key != "context"] + lesson.get("context", [])
    cited = {i for part in parts for i in part.get("sources", [])} | {s["ref"] for s in p["sources"] if "ref" in s}
    errors += [f"unknown reference {i}" for i in sorted(cited - set(ids))]
    errors += [f"references: nothing cites {i}" for i in ids if i not in cited]
    errors += [f"lesson: {c['basis']} needs a source: {c['claim'][:60]!r}" for c in lesson.get("context", []) if c["basis"] in ("documented", "inferred") and not c.get("sources")]

    if ex.get("similar"):
        library = {e["id"]: e for e in store.exercises()} | {ex["id"]: ex}
        family = learning.family(ex["id"], library)
        linked = [s["id"] for s in ex["similar"]]
        errors += [f"similar: {i} is named twice" for i in sorted({i for i in linked if linked.count(i) > 1})]
        for s in ex["similar"]:
            other = library.get(s["id"])
            if re.search(r"\b(here|this one|that one|the second)\b", s["why"], re.I):
                warnings.append(f"similar: {s['id']}: `why` is shown at both exercises, so words like 'here' or 'the second' point the wrong way at one of them")
            if s["id"] in family:
                errors.append(f"similar: {s['id']} is this problem itself or a version of it in a harder world")
            elif not other:
                warnings.append(f"similar: {s['id']} is not in this library, so it is not shown")
            elif s["kind"] in ("same_idea", "less_explicit") and mine and other.get("topics") and not set(mine) & {t["id"] for t in other["topics"]}:
                errors.append(f"similar: {s['id']} is called {s['kind']}, but has no topic in common")
            elif any(b["id"] == ex["id"] for b in other.get("similar", [])):
                errors.append(f"similar: {s['id']} links here already, and a pair is stored once")
    return errors, warnings


def origin_errors(ex, known):
    """What provenance and references claim about a connected source."""
    p, refs = ex["provenance"], {r["id"]: r for r in ex.get("references", [])}
    if not known["path"]:
        mapped = known["concept_map"]["references"]
        there = {r.get("url") for r in mapped if r.get("url")} | {r["id"] for r in mapped if not r.get("url")}
        return [f"{known['name']} is not a repository, so its sources are references, not {s['file']}" for s in p["sources"] if "file" in s] + \
               [f"{s['ref']} is not among the references of {known['name']}" for s in p["sources"] if s.get("ref") in refs and (refs[s["ref"]].get("url") or s["ref"]) not in there]
    files = [s for s in p["sources"] if "file" in s] + [r for r in refs.values() if r["kind"] == "file"]
    errors = source_errors(known, p.get("commit"), files) if files else ["at least one source must be a file of the repository"]
    for r in refs.values():
        if r["kind"] == "commit":
            try:
                store.git(known["path"], "cat-file", "-e", f"{r['commit']}^{{commit}}")
            except UserError:
                errors.append(f"commit {r['commit']} does not exist in {known['name']}")
    return errors


@store.locked()
def annotate(exercise_id, notes):
    """Add or replace topics, similar problems, lesson or references of a published exercise. The problem itself stays as it was solved."""
    errors = [f"{key} cannot be added later" for key in notes if key not in NOTES]
    ex, warnings = {**store.exercise(exercise_id), **notes}, []
    errors += schema_errors(EXERCISE_SCHEMA, ex)
    if not errors:
        errors, warnings = note_errors(ex)
        known = next((r for r in store.repos() if r["name"] == ex["provenance"]["repo"]), None)
        errors += origin_errors(ex, known) if known else []
    if errors:
        raise UserError("Not saved:\n- " + "\n- ".join(errors))
    store.annotate(exercise_id, notes)
    return {"annotated": exercise_id, "changed": sorted(notes), "warnings": warnings}


@store.locked()
def correct(exercise_id, corrections):
    """Repair wrong sentences in the texts that open with the solution. What was solved stays, and the old wording stays readable."""
    ex = store.exercise(exercise_id)
    texts, done = {"explanation": ex["explanation"], "takeaway": ex.get("takeaway", ""), "abstraction": ex["provenance"]["abstraction"]}, []
    for c in corrections if isinstance(corrections, list) else [corrections]:
        if not isinstance(c, dict) or set(c) != {"field", "was", "now", "why"} or not all(isinstance(v, str) for v in c.values()) or c["field"] not in texts:
            raise UserError(f"Each correction has field ({', '.join(texts)}), was, now and why. Everything else of a published exercise is fixed: history refers to it")
        if texts[c["field"]].count(c["was"]) != 1 or c["was"] == c["now"]:
            raise UserError(f"`was` must occur exactly once in {c['field']} and differ from `now`: {c['was'][:80]!r}")
        texts[c["field"]] = texts[c["field"]].replace(c["was"], c["now"])
        done.append({**c, "on": time.strftime("%Y-%m-%d")})
    new = {"explanation": texts["explanation"], "provenance": {**ex["provenance"], "abstraction": texts["abstraction"]}, "corrections": ex.get("corrections", []) + done}
    if "takeaway" in ex:
        new["takeaway"] = texts["takeaway"]
    errors = schema_errors(EXERCISE_SCHEMA, {**ex, **new})
    if errors:
        raise UserError("Not saved:\n- " + "\n- ".join(errors))
    store.annotate(exercise_id, new)
    return {"corrected": exercise_id, "corrections": done}


def untraced(ex):
    """Format 2: every requirement needs a hidden case that covers it and a wrong solution that breaks it."""
    known = {r["id"] for r in ex.get("requirements", [])}
    if not known:
        return []
    hidden, wrong = ex["tests"]["hidden"], ex["wrong_solutions"]
    found = [f"case {c['name']!r} covers no requirement" for c in hidden if not c.get("covers")]
    found += [f"wrong_solutions[{i}] breaks no requirement" for i, w in enumerate(wrong) if not w.get("breaks")]
    covered, broken = ({r for x in xs for r in x.get(key, [])} for xs, key in ((hidden, "covers"), (wrong, "breaks")))
    found += [f"unknown requirement {r}" for r in sorted((covered | broken) - known)]
    found += [f"requirement {r}: no hidden case covers it" for r in sorted(known - covered)]
    return found + [f"requirement {r}: no wrong solution breaks it" for r in sorted(known - broken)]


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


NEXT = ("One step is left: could this problem go further? Follow 'A harder version' in the guide. If one change to its world makes a problem worth solving, "
        "write and publish it. If the problem is complete as it is, say why: no-harder {id} --reason \"...\", or no_harder_version. Both are good answers.")


def publish(ex, reason=None, unverified=False, replace=False, answer=True):
    report = validate(ex, unverified)
    if not report["ok"]:
        return {**report, "published": False}
    path = store.exercise_path(ex["id"])
    with store.locked():
        old = store.exercise(ex["id"]) if path.exists() else None
        is_new = old is None
        if is_new or replace:
            lost = [k for k in (*NOTES, "corrections", "no_harder") if old and k in old and k not in ex]
            if lost:
                report["warnings"].append(f"replaced: the published version had {', '.join(lost)}, and this one does not")
            store.write_atomic(path, json.dumps(ex, indent=2, ensure_ascii=False))
        elif not identical(old, ex):
            # History refers to the published text, so it does not change unless --replace asks for it.
            report["errors"].append(f"exercise id {ex['id']!r} is taken by a different exercise; choose a new id")
            return {**report, "ok": False, "published": False}
        else:
            other = [k for k in NOTES if k in ex and ex[k] != old.get(k)]
            if other:
                report["warnings"].append(f"published already, and its {', '.join(other)} stayed as they were; `annotate` changes them")
    store.save_mutation(ex["id"], report["mutation"]["rejected"], report["mutation"]["total"])
    done = {**report, "published": True, "id": ex["id"], "answered_session": answer and is_new and store.answer_session(ex["id"], reason)}
    settled = ex.get("harder") or store.exercise(ex["id"]).get("no_harder") or any(e.get("harder") and e["variant_of"] == ex["id"] for e in store.exercises())
    return done if settled else {**done, "next": NEXT.format(id=ex["id"])}


def identical(a, b):
    """Like ==, but 1, 1.0 and True are different. What is said about a problem, such as its topics, is not part of it."""
    a, b = ({k: v for k, v in ex.items() if k not in ("no_harder", *NOTES)} for ex in (a, b))
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def add_all(found, unverified=False):
    """Import many exercises. Only adds: an id that is already in the library keeps its published version.
    An open practice session stays open: nobody chose one of these for it."""
    have, new = {e["id"]: e for e in store.exercises()}, {str(e.get("id")): e for e in found}

    def depth(ex, seen=()):  # an original comes before its variation, and that one before its own
        before = str(ex.get("variant_of"))
        return 1 + depth(new[before], (*seen, before)) if before in new and before not in seen else 0

    done = {"ok": True, "added": [], "unchanged": [], "kept": [], "refused": {}}
    for ex in sorted(found, key=depth):
        name = str(ex.get("id"))
        if name in have:
            done["unchanged" if identical(have[name], ex) else "kept"].append(name)
            continue
        try:
            report = publish(ex, unverified=unverified, answer=False)
        except (UserError, sandbox.SandboxError) as e:
            report = {"published": False, "errors": [str(e)]}
        if report["published"]:
            done["added"].append(name)
        else:
            done["refused"][name], done["ok"] = report["errors"], False
    return done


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
