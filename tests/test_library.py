"""Breadth and depth of the library: topics, coverage, requirements, mutation evidence."""
import copy
import json
import subprocess

import pytest

from codeprobe import exercises, learning, mcp, mutation, server, store
from test_exercises import cli, errors, submit


@pytest.fixture
def lease2(lease):
    """The lease exercise in format 2: every rule is named, covered and broken by some mistake."""
    for case in lease["tests"]["public"]:
        case["explanation"] = "The lease decides, not the worker."
    lease |= {"schema_version": 2, "takeaway": "Ownership with a time limit needs one rule for the exact instant at which it ends.", "requirements": [
        {"id": "expiry", "text": "A lease is free from its expiry instant on"}, {"id": "none", "text": "A job without a lease is free"}]}
    for case in lease["tests"]["hidden"]:
        case["covers"] = ["none"] if case["args"][0] is None else ["expiry"]
    lease["wrong_solutions"][0]["breaks"] = ["expiry"]
    lease["wrong_solutions"][1] = {"why": "Treats a missing lease as held", "breaks": ["none"], "code": "def is_free(u, now):\n    return u is not None and u <= now\n"}
    return lease


def test_format_2_is_valid_and_reports_its_evidence(lease2):
    report = exercises.publish(lease2)
    assert report["published"], report["errors"]
    assert report["mutation"]["total"] > 5
    entry = learning.library()[0]
    assert (entry["requirements"], entry["hidden_cases"]) == (2, 5)
    assert entry["mutants_rejected"] == [report["mutation"]["rejected"], report["mutation"]["total"]]


@pytest.mark.parametrize("change, message", [
    (lambda e: e.pop("requirements"), "requirements"),
    (lambda e: e["tests"]["hidden"][0].pop("covers"), "covers no requirement"),
    (lambda e: e["tests"]["hidden"][0].update(covers=["ghost"]), "unknown requirement ghost"),
    (lambda e: e["requirements"].append({"id": "extra", "text": "A rule that nobody tests"}), "extra: no hidden case covers it"),
    (lambda e: e["wrong_solutions"][1].update(breaks=["expiry"]), "none: no wrong solution breaks it"),
    # The case that catches the mistake must be one that claims to check the broken rule.
    (lambda e: [c.update(covers=["expiry", "none"]) if c["name"] == "long expired" else c.update(covers=["expiry"]) for c in e["tests"]["hidden"]],
     "none: the hidden cases covering it accept"),
])
def test_every_requirement_needs_a_case_that_rejects_a_mistake(lease2, change, message):
    change(lease2)
    assert message in errors(lease2)


def test_a_second_exercise_on_a_concept_says_what_it_adds(lease2):
    exercises.publish(lease2)
    again = copy.deepcopy(lease2) | {"id": "lease-again"}
    assert "lease-is-free already practises lease-expiry" in errors(again)
    assert "adds" in errors(again | {"variant_of": "lease-is-free"})
    assert "ghost is not published" in errors(again | {"variant_of": "ghost", "adds": "The lease can be renewed by its owner"})
    assert exercises.publish(again | {"variant_of": "lease-is-free", "adds": "The lease can be renewed by its owner"})["published"]
    assert exercises.publish(lease2, replace=True)["published"], "a variation does not lock its original"


def test_mutants_cover_more_than_removed_statements():
    source = "def f(a, b):\n    with lock:\n        if a < b and a != 3:\n            return min(a, b)\n    return a + 1\n"
    found = {(m["kind"], m["before"]) for m in mutation.mutants(source)}
    assert {("guard", "with lock:"), ("boundary", "a < b"), ("operator", "a != 3"), ("operator", "a < b and a != 3"), ("operator", "min"),
            ("condition", "a < b and a != 3 -> False"), ("constant", "1"), ("exit", "return a + 1")} <= found
    assert all(compile(m["code"], "m", "exec") for m in mutation.mutants(source))


def test_a_suite_that_accepts_many_mutants_is_refused(lease2, monkeypatch):
    monkeypatch.setattr(exercises, "MIN_MUTATION", 101)
    assert "of the small changes to the reference" in errors(lease2)


@pytest.fixture
def mapped(repo):
    """The demo repository with topics, and a directory that no topic claims."""
    git = ["git", "-C", str(repo["path"]), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for name in ("pay/Refund.kt", "pay/RefundTest.kt", "web/app.ts"):
        (repo["path"] / name).parent.mkdir(exist_ok=True)
        (repo["path"] / name).write_text("class Refund\n")
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-qm", "more"], check=True)
    concept_map = copy.deepcopy(store.repo("demo")["concept_map"])
    concept_map["commit"] = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    concept_map["topics"] = [
        {"id": "leases", "name": "Leases", "domain": "Concurrency", "explored": "yes", "paths": ["Lease.kt"]},
        {"id": "refunds", "name": "Refunds", "domain": "Payments", "explored": "no", "paths": ["pay"]}]
    for c in concept_map["concepts"]:
        c |= {"topic": "leases", "idea": "Leases"}
    exercises.save_concepts(concept_map)
    return concept_map


def test_coverage_shows_what_is_thin_and_what_nobody_looked_at(mapped, lease):
    exercises.publish(lease)
    (repo,) = learning.coverage()
    leases, refunds = repo["topics"]
    assert (leases["code_files"], leases["files_cited"], refunds["code_files"]) == (1, 1, 1), "test files do not count"
    assert [(c["id"], [e["id"] for e in c["exercises"]]) for c in leases["concepts"]] == [("lease-expiry", ["lease-is-free"]), ("stale-write", [])]
    assert refunds["concepts"] == [] and refunds["explored"] == "no"
    assert repo["unclaimed"] == {"web": 1}
    assert json.loads(cli("coverage", "demo").stdout) == [repo] == mcp.call("get_coverage", {"repo": "demo"})


def test_coverage_names_exercises_that_practise_a_concept_on_the_side(mapped, lease):
    exercises.publish(lease | {"concepts": ["lease-expiry", "stale-write"]})
    main, side = learning.coverage()[0]["topics"][0]["concepts"]
    assert (main["also_in"], side["exercises"], side["also_in"]) == ([], [], [{"id": "lease-is-free", "title": lease["title"]}])


def test_a_map_without_topics_still_works(repo, lease):
    exercises.publish(lease)
    (found,) = learning.coverage("demo")
    assert [t["id"] for t in found["topics"]] == [None] and len(found["topics"][0]["concepts"]) == 2


@pytest.mark.parametrize("change, message", [
    (lambda m: m["concepts"][0].pop("topic"), "lease-expiry: names no topic"),
    (lambda m: m["concepts"][0].update(topic="ghost"), "unknown topic ghost"),
    (lambda m: m["concepts"][0].pop("idea"), "lease-expiry: names no idea"),
    (lambda m: m["topics"][1].update(paths=["nowhere"]), "refunds: nowhere does not exist"),
    (lambda m: m["topics"][1].update(id="leases"), "duplicate topic id leases"),
])
def test_topics_are_verified(mapped, change, message):
    change(mapped)
    with pytest.raises(store.UserError, match=message):
        exercises.save_concepts(mapped)


def test_the_browser_learns_nothing_that_gives_the_answer_away(mapped, lease2):
    exercises.publish(lease2)
    page = json.dumps(server.topics({}))
    assert "Lease expiry" in page and "free again" not in page, "names, not summaries"
    assert "requirements" not in server.public_exercise(lease2) and "survivors" not in page


def test_the_next_exercise_starts_easy_and_follows_the_evidence(lease, counter, small_ok):
    t, day = 1_800_000_000, store.DAY
    counter["difficulty"] = "hard"
    exercises.publish(lease)
    exercises.publish(counter)
    assert learning.next_up(now=t)["exercise"]["id"] == "lease-is-free", "a newcomer never starts with the hard one"
    assert learning.next_up({"lease-is-free"}, t)["exercise"]["id"] == "shared-counter", "unless nothing else is left"
    submit("lease-is-free", "wrong_answer", t)
    assert learning.next_up(now=t + 60)["exercise"]["id"] == "lease-is-free"
    submit("lease-is-free", "accepted", t + 60)
    assert learning.next_up(now=t + 120)["exercise"]["id"] == "shared-counter"
    submit("shared-counter", "accepted", t + 120)
    assert learning.next_up(now=t + 180) is None, "nothing is new or due"
    later = learning.next_up(now=t + 4 * day)
    assert later["status"] == "due_for_review" and "still there" in later["why"]


def test_races_on_a_single_object_are_pointed_out(counter, small_ok):
    """A lock in the object passes such races, whatever the statement says about several processes."""
    def as_class(case):
        first, *rest = case["steps"]
        if "race" not in first and first["args"] and "$new" in first["args"][0]:
            case = case | {"init": [first["args"][0]], "steps": [first | {"args": first["args"][1:]}, *rest]}
        for s in case["steps"]:
            for call in s.get("race", {}).values():
                call["args"] = call["args"][1:]
        return case
    wrap = "\n\nclass Adder:\n    def __init__(self, store):\n        self.store = store\n\n    async def add(self, n):\n        await add(self.store, n)\n"
    ex = counter | {"entry": {"kind": "class", "name": "Adder"}, "starter_code": "class Adder:\n    def __init__(self, store):\n        ...\n\n    async def add(self, n):\n        ...\n",
                    "reference_solution": counter["reference_solution"] + wrap,
                    "wrong_solutions": [w | {"code": w["code"] + wrap} for w in counter["wrong_solutions"]],
                    "tests": {k: [as_class(c) for c in v] for k, v in counter["tests"].items()}}
    report = exercises.validate(ex)
    assert report["ok"], report["errors"]
    assert any("a lock inside it" in w for w in report["warnings"])
    race = next(s["race"] for c in ex["tests"]["hidden"] for s in c["steps"] if "race" in s)
    race["other"] = {"on": "db", "call": "peek", "args": []}
    assert not any("a lock inside it" in w for w in exercises.validate(ex)["warnings"])


def test_within_an_idea_the_next_exercise_is_an_easier_or_the_original_one(monkeypatch):
    def entry(name, difficulty, **more):
        return {"id": name, "difficulty": difficulty, "concepts": [name], "repo": "r", "idea": "same", "status": "new", "concurrent": False, "task": "write", "variant_of": None, **more}
    shelf = [entry("deep", "medium"), entry("repair", "easy", task="fix", variant_of="simple"), entry("simple", "easy"),
             entry("a", "easy", status="solved", idea="other"), entry("b", "easy", status="solved", idea="other")]
    monkeypatch.setattr(learning, "library", lambda: shelf)
    monkeypatch.setattr(learning, "evidence", lambda now=None: None)
    monkeypatch.setattr(learning, "recommend", lambda _: [{"concept": e["id"], "repo": "r", "status": "never_practised", "facts": {"last_practised": None}} for e in shelf if e["status"] == "new"])
    for expected in ("simple", "repair", "deep"):
        assert learning.next_up()["exercise"]["id"] == expected
        next(e for e in shelf if e["id"] == expected)["status"] = "solved"


def test_importing_many_files_adds_and_never_changes_what_is_there(lease2, tmp_path):
    exercises.publish(lease2)
    more = {"changed": lease2 | {"title": "Another Text"}, "bad": lease2 | {"id": "bad", "concepts": ["ghost"]},
            "variation": lease2 | {"id": "lease-later", "variant_of": "lease-renewed", "adds": "The lease can be renewed by its owner"},
            "original": lease2 | {"id": "lease-renewed", "variant_of": "lease-is-free", "adds": "The lease starts later than now"}}
    more["original"]["adds"], paths = "The lease can start in the future", []
    for name in ("changed", "bad", "original", "variation"):
        paths.append(tmp_path / f"{name}.json")
        paths[-1].write_text(json.dumps(more[name]))
    done = exercises.add_all([exercises.parse(p.read_text()) for p in paths])
    assert (done["kept"], done["added"], list(done["refused"]), done["ok"]) == (["lease-is-free"], ["lease-renewed", "lease-later"], ["bad"], False)
    assert store.exercise("lease-is-free")["title"] == lease2["title"]
    assert "unchanged" in cli("publish", *map(str, paths[2:])).stdout
    assert "one exercise at a time" in cli("publish", "--replace", *map(str, paths[2:]), ok=False).stderr


def test_publishing_never_overwrites_without_being_asked(lease2):
    exercises.publish(lease2)
    path = store.exercise_path(lease2["id"])
    before, nearly = path.read_bytes(), copy.deepcopy(lease2)
    nearly["tests"]["hidden"][0]["args"] = [10.0, 10]  # == says that this is the same
    assert nearly == lease2 and "taken by a different exercise" in str(exercises.publish(nearly)["errors"])
    with pytest.raises(FileExistsError):  # somebody else created the file in the meantime
        store.write_atomic(path, "{}", replace=False)
    assert path.read_bytes() == before and [p.name for p in path.parent.iterdir()] == [path.name]


def test_an_import_leaves_the_open_session_alone_and_survives_a_failure(lease2, monkeypatch):
    store.open_session()
    second, third = (lease2 | {"id": i, "variant_of": v, "adds": "The lease can start in the future"} for i, v in (("b-second", "lease-is-free"), ("a-third", "b-second")))
    real = exercises.validate
    monkeypatch.setattr(exercises, "validate", lambda ex, u: real(ex, u) if ex["id"] != "b-second" else (_ for _ in ()).throw(exercises.sandbox.SandboxError("gone")))
    done = exercises.add_all([third, second, lease2])
    assert done["added"] == ["lease-is-free"] and done["refused"]["b-second"] == ["gone"]
    assert store.session()["status"] == "waiting"


def test_chains_of_variations(lease2):
    second, third = (lease2 | {"id": i, "variant_of": v, "adds": "The lease can start in the future"} for i, v in (("b-second", "lease-is-free"), ("a-third", "b-second")))
    assert exercises.add_all([third, second, lease2])["added"] == ["lease-is-free", "b-second", "a-third"]
    assert exercises.publish(lease2 | {"title": "Another Title"}, replace=True)["published"]


def suggested(now):
    """What the first page suggests at `now`, as (exercise, status)."""
    found = learning.next_up(now=now)
    return found and (found["exercise"]["id"], found["status"])


def test_a_failed_review_comes_back_and_help_needs_a_day(lease):
    t, day = 1_800_000_000, store.DAY
    exercises.publish(lease)
    submit("lease-is-free", "accepted", t)
    submit("lease-is-free", "wrong_answer", t + 4 * day)
    assert suggested(t + 4 * day + 60) == ("lease-is-free", "struggling")
    with store.db() as con:
        con.execute("INSERT INTO help VALUES ('lease-is-free', 'solution', NULL, ?)", (t + 5 * day,))
    submit("lease-is-free", "accepted", t + 5 * day + 60)
    assert suggested(t + 5 * day + 120) is None, "a pass now would only test memory"
    assert suggested(t + 6 * day + 120) == ("lease-is-free", "assisted")


def test_exercises_without_their_repository_are_suggested_and_counted(home, lease):
    lease["provenance"]["repo"] = "elsewhere"
    assert exercises.publish(lease, unverified=True)["published"]
    assert learning.next_up()["exercise"]["id"] == "lease-is-free"
    submit("lease-is-free", "accepted", 1_800_000_000)
    assert [(c["repo"], c["status"]) for c in learning.evidence(1_800_000_100) if c["repo"] == "elsewhere"] == [("elsewhere", "independent")]


def test_the_same_concept_in_two_repositories_is_judged_apart():
    def concept(repo, name, status, before=()):
        return {"repo": repo, "concept": name, "status": status, "prerequisites": list(before), "importance": 1, "places_in_repo": 1, "no_exercise": None,
                "facts": {"failed_submissions": 0, "last_practised": None, "review_due": None, "exercises_available": 1}}
    why = {(c["repo"], c["concept"]): c["why"] for c in learning.recommend([
        concept("a", "lease", "independent"), concept("a", "write", "never_practised", ["lease"]), concept("z", "lease", "never_practised")])}
    assert "Prerequisites without evidence" not in why["a", "write"]


def test_level_and_order_of_suggestions(monkeypatch):
    def entry(name, difficulty, **more):
        return {"id": name, "difficulty": difficulty, "concepts": [name], "repo": "r", "idea": None, "status": "new", "concurrent": False, "task": "write", "variant_of": None, **more}
    shelf = [entry("one", "easy", status="solved"), entry("one-hard", "hard", concepts=["one"]), entry("two", "medium"), entry("failed", "medium", status="attempted"), entry("simple", "easy")]
    ranked = [{"concept": c, "repo": "r", "status": s, "facts": {"last_practised": None}} for c, s in
              (("failed", "struggling"), ("one", "independent"), ("two", "never_practised"), ("simple", "never_practised"))]
    monkeypatch.setattr(learning, "library", lambda: shelf)
    monkeypatch.setattr(learning, "submissions", lambda: [])
    monkeypatch.setattr(learning, "evidence", lambda now=None: None)
    monkeypatch.setattr(learning, "recommend", lambda found: ranked)
    for expected in ("failed", "two", "one-hard", "simple"):
        assert learning.next_up()["exercise"]["id"] == expected
        next(e for e in shelf if e["id"] == expected)["status"] = "solved"
        next(c for c in ranked if c["concept"] == {"one-hard": "one"}.get(expected, expected))["status"] = "independent"


def test_old_attempts_do_not_show_the_cases_of_a_replaced_exercise(lease2):
    old = {"cases": [{"name": "the exact expiry instant", "status": "wrong_answer", "hidden": True, "rows": [{"step": {"args": [77, 77], "expect": True}, "ok": False}]}]}
    assert "steps" not in server.with_case(lease2, copy.deepcopy(old))["cases"][0]
    old["cases"][0]["rows"][0]["step"] = exercises.sandbox.steps_of(lease2, lease2["tests"]["hidden"][0])[0]
    assert server.with_case(lease2, old)["cases"][0]["rules"]
