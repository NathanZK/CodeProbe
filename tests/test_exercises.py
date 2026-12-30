import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from codeprobe import exercises, learning, store


def errors(ex, **options):
    report = exercises.validate(ex, **options)
    assert not report["ok"]
    return "\n".join(report["errors"])


def test_the_example_in_the_guide_is_valid(lease):
    guide = (Path(exercises.__file__).parent / "guide.md").read_text()
    ex = json.loads(re.findall(r"```json\n(.*?)```", guide, re.S)[0])
    for r in ex["references"]:
        if r["id"] == "budget-commit":  # the guide's repository is invented, so its commit is replaced by a real one
            r["commit"] = lease["provenance"]["commit"]
    report = exercises.validate(ex | {"concepts": lease["concepts"], "provenance": lease["provenance"] | {"introduced": ex["provenance"]["introduced"]}})
    assert report["ok"], report
    assert all(w["caught_by"] for w in report["wrong_solutions"])


def test_the_fixture_is_valid(lease):
    assert exercises.validate(lease)["ok"]


@pytest.mark.usefixtures("small_ok")
def test_concurrent_exercise_is_valid(counter):
    report = exercises.validate(counter)
    assert report["ok"], report
    assert report["interleavings"]["two at once"]["exhaustive"]


@pytest.mark.parametrize("change, message", [
    (lambda e: e.pop("hints"), "hints"),
    (lambda e: e.update(extra=1), "extra"),
    (lambda e: e.update(id="../../etc/x"), "id"),
    (lambda e: e.update(difficulty="brutal"), "difficulty"),
    (lambda e: e.update(memory_mb=100_000), "memory_mb"),
    (lambda e: e["tests"].update(hidden=[]), "hidden"),
    (lambda e: e.update(reference_solution="def is_free(a, b):\n    return True\n"), "reference solution fails"),
    (lambda e: e.update(reference_solution="def is_free(a, b:\n"), "not valid Python"),
    (lambda e: e.update(reference_solution="def other(a, b): return 1"), "must define `is_free`"),
    (lambda e: e.update(reference_solution="def is_free(a, b):\n    while True: pass\n"), "timeout"),
    (lambda e: e.update(reference_solution="def is_free(u, now):\n    return u is None or u <= now\n"), "trivial"),
    (lambda e: e.update(reference_solution="def is_free(u, now):\n    if u is None:\n        return True\n    left = u - now\n    late = left <= 0\n    if late:\n        return True\n    return False\n"), "has 7 statements"),
    (lambda e: e.update(starter_code=e["reference_solution"]), "already passes"),
    (lambda e: e.update(starter_code="import nothing_like_this\n"), "does not load"),
    (lambda e: e["wrong_solutions"][0].update(code=e["reference_solution"]), "not rejected by any hidden case"),
    (lambda e: e["wrong_solutions"][0].update(code="def is_free(a, b):\n    return 7\n"), "not a plausible mistake"),
    (lambda e: e["tests"]["hidden"][0].update(args=[10, 5], expect=False), "repeats a public case"),
    (lambda e: e["tests"]["hidden"][1].update(name="no lease"), "duplicate case name"),
    (lambda e: [c.pop("edge", 0) for c in e["tests"]["hidden"]], "edge case"),
    (lambda e: e["tests"]["hidden"][0].pop("expect"), "checks nothing"),
    (lambda e: e.update(concurrent=True), "race step"),
    (lambda e: e["provenance"].update(commit="0" * 40), "does not exist in demo"),
    (lambda e: e["provenance"].update(commit="--help"), "commit"),
    (lambda e: e["provenance"]["sources"][0].update(file="Imaginary.kt"), "Imaginary.kt does not exist"),
    (lambda e: e["provenance"]["sources"][0].update(file="../../../etc/passwd"), "does not exist"),
    (lambda e: e["provenance"]["sources"][0].update(symbol="claimNex"), "does not occur"),
    (lambda e: e["provenance"].update(repo="elsewhere"), "not connected"),
    (lambda e: e.update(concepts=["blockchain"]), "not in the concept map"),
])
def test_invalid_exercises_are_rejected(lease, change, message):
    ex = copy.deepcopy(lease)
    change(ex)
    assert message in errors(ex)
    assert not exercises.publish(ex)["published"]
    assert store.exercises() == []


def test_concurrent_exercise_needs_a_mistake_only_races_catch(counter):
    counter["wrong_solutions"] = [counter["wrong_solutions"][1]] * 2
    assert "only race cases catch" in errors(counter)


def test_nondeterministic_reference_is_rejected(lease):
    lease["reference_solution"] = "import os\ndef is_free(u, now):\n    return (u is None or u <= now) if os.urandom(1)[0] > 60 else 'flaky'\n"
    assert "reference solution fails" in errors(lease)


def test_published_exercises_are_immutable(lease):
    assert exercises.publish(lease)["published"]
    assert exercises.publish(lease)["published"], "publishing the same content again is harmless"
    result = exercises.publish(lease | {"title": "Another title"})
    assert not result["published"] and "taken" in result["errors"][0]
    assert store.exercise(lease["id"])["title"] == lease["title"]


def test_republishing_does_not_answer_a_session(lease):
    exercises.publish(lease)
    store.open_session()
    assert exercises.publish(lease)["answered_session"] is False
    assert store.session()["status"] == "waiting"


def test_export_then_import_elsewhere(lease, tmp_path, monkeypatch):
    exercises.publish(lease)
    exported = tmp_path / "out.json"
    cli("export", lease["id"], "-o", str(exported))
    monkeypatch.setenv("CODEPROBE_HOME", str(tmp_path / "other"))
    assert "not connected" in cli("publish", str(exported), ok=False).stdout
    again = json.loads(cli("publish", "--unverified", str(exported)).stdout)
    assert again["published"] and "not verified" in again["warnings"][0]
    assert store.exercise(lease["id"]) == lease


def test_inbox(lease, home):
    inbox = home / "inbox"
    inbox.mkdir()
    (inbox / "good.json").write_text(json.dumps(lease))
    (inbox / "broken.json").write_text('{"id": ')
    (inbox / "deep.json").write_text("[" * 100_000)
    (inbox / "binary.json").write_bytes(b"\xff\xfe\x00")
    (inbox / "wrong.json").write_text(json.dumps(lease | {"id": "wrong", "hints": []}))
    results = {r["file"]: r["published"] for r in exercises.import_inbox()}
    assert results == {"good.json": True, "broken.json": False, "deep.json": False, "binary.json": False, "wrong.json": False}
    assert sorted(p.name for p in inbox.iterdir()) == sorted(["broken.json", "broken.report.json", "deep.json", "deep.report.json", "binary.json", "binary.report.json", "wrong.json", "wrong.report.json"])
    assert len(exercises.import_inbox()) == 4, "reports are not mistaken for exercises"


def test_concept_map_is_verified(repo):
    good = store.repo("demo")["concept_map"]
    for change, message in [(lambda c: c["sources"][0].update(symbol="nope"), "does not occur"), (lambda c: c.update(prerequisites=["ghost"]), "unknown prerequisite")]:
        bad = copy.deepcopy(good)
        change(bad["concepts"][0])
        with pytest.raises(store.UserError, match=message):
            exercises.save_concepts(bad)
    assert store.repo("demo")["concept_map"] == good


def test_a_concept_in_use_cannot_disappear(lease, repo):
    exercises.publish(lease)
    smaller = copy.deepcopy(store.repo("demo")["concept_map"])
    smaller["concepts"] = [smaller["concepts"][1] | {"prerequisites": []}]
    with pytest.raises(store.UserError, match="cannot be dropped"):
        exercises.save_concepts(smaller, replace=True)
    assert exercises.save_concepts(smaller)["kept_concepts"] == ["lease-expiry"], "saving a map only adds"
    assert len(store.repo("demo")["concept_map"]["concepts"]) == 2


def cli(*args, ok=True, stdin=None):
    done = subprocess.run([sys.executable, "-m", "codeprobe", *args], capture_output=True, text=True, input=stdin, env=os.environ)
    assert (done.returncode == 0) == ok, done.stderr + done.stdout
    return done


def test_cli_rejects_malformed_files(home):
    assert "Not valid JSON" in cli("validate", "-", ok=False, stdin="{oops").stderr
    assert "Expected a JSON object" in cli("publish", "-", ok=False, stdin="[]").stderr
    assert "Cannot read" in cli("validate", "/nonexistent.json", ok=False).stderr


# --- learning evidence ------------------------------------------------------------------------

def submit(exercise_id, status, at, failed=()):
    with store.db() as con:
        result = {"status": status, "passed": 1, "total": 2, "cases": [{"name": n, "status": "wrong_answer"} for n in failed]}
        con.execute("INSERT INTO attempts (exercise_id, kind, code, status, result, elapsed_s, created) VALUES (?, 'submit', '', ?, ?, 600, ?)",
                    (exercise_id, status, json.dumps(result), at))


def status(now):
    return {c["concept"]: c["status"] for c in learning.evidence(now)}


def top(now):
    return learning.recommend(learning.evidence(now))[0]


@pytest.mark.usefixtures("small_ok")
def test_evidence_moves_the_recommendation(lease, counter):
    exercises.publish(lease)
    exercises.publish(counter)
    t, day = 1_800_000_000, store.DAY
    assert top(t)["concept"] == "lease-expiry", "a prerequisite comes before the concept that needs it"
    submit("lease-is-free", "accepted", t)
    assert status(t + 60) == {"lease-expiry": "independent", "stale-write": "never_practised"}
    assert top(t + 60)["concept"] == "stale-write"
    submit("shared-counter", "wrong_answer", t + day, ["two at once"])
    submit("shared-counter", "wrong_answer", t + day + 60, ["two at once"])
    first = top(t + day + 120)
    assert (first["concept"], first["status"]) == ("stale-write", "struggling")
    assert first["facts"]["cases_failed_repeatedly"] == ["two at once"] and first["unsolved_exercises"] == ["shared-counter"]
    submit("shared-counter", "accepted", t + day + 600)
    assert status(t + day + 700)["stale-write"] == "independent"
    assert status(t + 4 * day) == {"lease-expiry": "due_for_review", "stale-write": "independent"}


@pytest.mark.usefixtures("small_ok")
def test_a_failing_concept_pulls_up_its_unproven_prerequisite(lease, counter):
    exercises.publish(lease)
    exercises.publish(counter)
    submit("shared-counter", "wrong_answer", 1_800_000_000)
    assert top(1_800_000_100)["concept"] == "lease-expiry" and "Prerequisite of stale-write" in top(1_800_000_100)["why"]


def test_help_is_not_independent_ability(lease):
    exercises.publish(lease)
    t = 1_800_000_000
    with store.db() as con:
        con.execute("INSERT INTO help VALUES ('lease-is-free', 'hint', 1, ?)", (t - 60,))
    submit("lease-is-free", "accepted", t)
    assert status(t + 1)["lease-expiry"] == "assisted"
    assert learning.library()[0]["status"] == "solved_with_help"
    submit("lease-is-free", "accepted", t + 2 * store.DAY)
    assert status(t + 2 * store.DAY + 1)["lease-expiry"] == "independent"


def test_assigning_must_fit_the_evidence(lease):
    """A careless agent must not answer a session with what was just solved or just failed."""
    exercises.publish(lease)
    t, day = 1_800_000_000, store.DAY
    learning.assign("lease-is-free", "new", t)
    submit("lease-is-free", "wrong_answer", t)
    with pytest.raises(store.UserError, match="failed within the last day"):
        learning.assign("lease-is-free", "again", t + 60)
    learning.assign("lease-is-free", "after a break", t + 2 * day)
    submit("lease-is-free", "accepted", t + 2 * day)
    with pytest.raises(store.UserError, match="already solved"):
        learning.assign("lease-is-free", "again", t + 3 * day)
    learning.assign("lease-is-free", "retention", t + 6 * day)


def test_review_gaps_grow(lease):
    exercises.publish(lease)
    t, day = 1_800_000_000, store.DAY
    submit("lease-is-free", "accepted", t)
    submit("lease-is-free", "accepted", t + 4 * day)
    assert status(t + 9 * day)["lease-expiry"] == "independent"
    assert status(t + 11 * day)["lease-expiry"] == "due_for_review"


def test_interrupted_attempts_and_typos_are_not_evidence(lease):
    exercises.publish(lease)
    submit("lease-is-free", "load_error", 1_800_000_000)
    store.start_attempt("lease-is-free", "submit", "x", 5)
    store.recover()
    assert store.attempts()[0]["status"] == "interrupted"
    assert status(None)["lease-expiry"] == "never_practised"


def test_commit_history_is_readable_and_read_only(repo, tmp_path):
    """Agents reach the history through CodeProbe, so none of them needs permission to run git."""
    def commits(*args):
        return subprocess.run([sys.executable, "-m", "codeprobe", "commits", "demo", *args], capture_output=True, text=True)

    (line,) = json.loads(commits().stdout)
    assert line.startswith(repo["commit"][:7]) and line.endswith("init")
    assert json.loads(commits("--path", "Other.kt").stdout) == []
    assert "+    fun claimNext" in commits("--show", repo["commit"][:8]).stdout
    target = tmp_path / "written"
    for attack in (["--show", f"--output={target}"], ["--show=--output=" + str(target)], ["--path", f"--output={target}"]):
        commits(*attack)
    assert commits("--show", "HEAD~1").returncode == 1
    assert not target.exists()


GATE = """class Gate:
    def __init__(self):
        self.last, self.active = 0, None
    def begin(self):
        self.last += 1
        self.active = self.last
        return self.last
    def complete(self, token):
        if token != self.active:
            return False
        self.active = None
        return True
"""


@pytest.mark.usefixtures("small_ok")
def test_every_statement_of_the_reference_must_matter_to_some_case(lease):
    """An author's own wrong solutions can miss a rule; removing the reference's statements one by one does not."""
    def steps(*calls):
        return [{"call": c, "args": a, "expect": e} for c, a, e in calls]

    gate = lease | {
        "entry": {"kind": "class", "name": "Gate"}, "starter_code": "class Gate:\n    ...\n", "reference_solution": GATE,
        "wrong_solutions": [{"why": "Accepts every token", "code": GATE.replace("token != self.active", "False")},
                            {"why": "Accepts only the first token", "code": GATE.replace("token != self.active", "token != 1")}],
        "tests": {"public": [{"name": "completes", "steps": steps(("begin", [], 1), ("complete", [1], True))},
                             {"name": "counts", "steps": steps(("begin", [], 1), ("begin", [], 2))}],
                  "hidden": [{"name": "stale", "edge": True, "steps": steps(("begin", [], 1), ("begin", [], 2), ("complete", [1], False))},
                             {"name": "newest", "steps": steps(("begin", [], 1), ("begin", [], 2), ("complete", [2], True))},
                             {"name": "unknown", "steps": steps(("begin", [], 1), ("complete", [9], False))},
                             {"name": "third", "steps": steps(("begin", [], 1), ("begin", [], 2), ("begin", [], 3), ("complete", [3], True))},
                             {"name": "nothing began", "steps": steps(("complete", [1], False))}]}}
    assert re.search(r"line 11 .*self\.active = None.*no case", errors(gate))
    gate["tests"]["hidden"][1]["steps"] += steps(("complete", [2], False))
    report = exercises.validate(gate)
    assert report["ok"], report["errors"]


@pytest.mark.usefixtures("small_ok")
def test_the_reference_must_survive_any_first_call(lease):
    """No case calls `close` first, so only trying it shows that the reference forgot the initial state."""
    code = "class Door:\n    def open(self):\n        self.is_open = True\n        return True\n    def close(self):\n        was = self.is_open\n        self.is_open = False\n        return was\n"

    def case(name, *calls, **more):
        return {"name": name, "steps": [{"call": c, "expect": e} for c, e in calls], **more}

    door = lease | {
        "entry": {"kind": "class", "name": "Door"}, "starter_code": "class Door:\n    ...\n", "reference_solution": code,
        "wrong_solutions": [{"why": "Never closes", "code": code.replace("self.is_open = False", "pass")}, {"why": "Always was open", "code": code.replace("return was", "return True")}],
        "tests": {"public": [case("opens", ("open", True)), case("closes", ("open", True), ("close", True))],
                  "hidden": [case("closes once", ("open", True), ("close", True), ("close", False), edge=True), case("opens twice", ("open", True), ("open", True)),
                             case("reopens", ("open", True), ("close", True), ("open", True), ("close", True)),
                             case("closes three times", ("open", True), ("close", True), ("close", False), ("close", False)),
                             case("opens twice, closes twice", ("open", True), ("open", True), ("close", True), ("close", False))]}}
    assert re.search("`close` crashes .*AttributeError", errors(door))
    door["reference_solution"] = code.replace("class Door:", "class Door:\n    is_open = False")
    door["tests"]["hidden"].append(case("starts closed", ("close", False)))
    report = exercises.validate(door)
    assert report["ok"], report["errors"]


def test_unchecked_boundaries_are_reported(lease):
    lease["tests"]["hidden"] = [c for c in lease["tests"]["hidden"] if c["name"] != "lease that ends at zero"]
    lease["tests"]["hidden"][0]["args"] = [10, 12]
    lease["tests"]["hidden"].append({"name": "negative", "args": [-3, 5], "expect": True})
    lease["wrong_solutions"][0]["code"] = "def is_free(u, now):\n    return u is None or u < now - 5\n"
    lease["wrong_solutions"][1]["code"] = "def is_free(u, now):\n    return not u or u <= now - 3\n"
    assert "`remaining > 0`" in " ".join(exercises.validate(lease)["warnings"])
