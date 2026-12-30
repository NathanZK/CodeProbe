"""Format 3: topics, similar problems, lessons and references, and sources that are not repositories."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from codeprobe import exercises, learning, mcp, store
from conftest import LEASE
from test_app import RIGHT, App, app, use_agent  # noqa: F401  (fixture)
from test_exercises import cli, errors
from test_harder import skewed  # noqa: F401  (fixture)
from test_library import lease2  # noqa: F401  (fixture)

PATH = "/api/exercises/lease-is-free"
ARTICLE = "https://example.com/leases"
WHY = "Both decide at which instant a claim on something stops counting, and who may act then."
SECRET = ("SECRET-LESSON", "SECRET-WHY", "SECRET-NOTE", "SECRET-INTRODUCED", "SECRET-CLAIM")


def said(marker):
    return f"{marker}: a sentence long enough to be accepted as a part of the lesson of this exercise."


@pytest.fixture
def lease3(lease2, repo):  # noqa: F811
    lease2 |= {
        "schema_version": 3, "topics": [{"id": "expiry", "because": ["expiry"]}],
        "lesson": {"pattern": {"text": said("SECRET-LESSON"), "sources": ["article"]}, "insight": {"text": said("SECRET-LESSON")},
                   "invariant": {"text": said("SECRET-LESSON")}, "limits": {"text": said("SECRET-LESSON")},
                   "context": [{"claim": said("SECRET-CLAIM"), "basis": "documented", "sources": ["table", "first"]},
                               {"claim": said("SECRET-CLAIM"), "basis": "unknown"}]},
        "references": [
            {"id": "table", "kind": "file", "title": "The lease table", "file": "Lease.kt", "symbol": "claimNext", "why": said("SECRET-WHY")},
            {"id": "first", "kind": "commit", "title": "The first version", "commit": repo["commit"], "why": said("SECRET-WHY")},
            {"id": "article", "kind": "article", "title": "About leases", "url": ARTICLE, "why": said("SECRET-WHY")}]}
    for requirement in lease2["requirements"]:
        requirement["basis"] = "source"
    lease2["provenance"]["sources"][0]["note"] = "SECRET-NOTE"
    lease2["provenance"]["introduced"] = ["SECRET-INTRODUCED: the limits"]
    return lease2


def publish(ex, **options):
    report = exercises.publish(ex, **options)
    assert report["published"], report["errors"]
    return report


def another(ex, exercise_id="lease-again", concept="stale-write", **more):
    """A second exercise of the same repository, told apart by its main concept."""
    return copy.deepcopy(ex) | {"id": exercise_id, "title": f"Another: {exercise_id}", "concepts": [concept], **more}


def link(target="lease-is-free", kind="same_idea"):
    return {"id": target, "kind": kind, "why": WHY}


# --- format 3 ---------------------------------------------------------------------------------

def test_format_3_is_published_with_its_topics(lease3):
    publish(lease3)
    assert learning.library()[0]["topics"] == [{"id": "expiry", "name": next(t["name"] for t in learning.TOPICS if t["id"] == "expiry")}]


def test_versions_1_and_2_still_publish(lease3):
    version_2 = {k: v for k, v in lease3.items() if k not in ("topics", "lesson", "references")} | {"schema_version": 2}
    version_1 = another(LEASE | {"provenance": lease3["provenance"]}, "version-1")
    publish(version_2)
    publish(version_1)


def part(e, key="pattern"):
    return e["lesson"][key]


@pytest.mark.parametrize("change, message", [
    (lambda e: e["topics"][0].update(id="blockchain"), "blockchain is not in the vocabulary"),
    (lambda e: e["topics"].append(e["topics"][0]), "expiry is named twice"),
    (lambda e: e["topics"][0].update(because=["ghost"]), "nothing here is called 'ghost'"),
    (lambda e: e.pop("topics"), "'topics' is a required property"),
    (lambda e: e.pop("lesson"), "'lesson' is a required property"),
    (lambda e: e.pop("references"), "'references' is a required property"),
    (lambda e: e["requirements"][0].pop("basis"), "'basis' is a required property"),
    (lambda e: e["provenance"].pop("introduced"), "'introduced' is a required property"),
    (lambda e: part(e, "insight").update(sources=["ghost"]), "unknown reference ghost"),
    (lambda e: part(e).pop("sources"), "nothing cites article"),
    (lambda e: part(e, "insight").update(own=said("added by the author")), "'sources' is a dependency of 'own'"),
    (lambda e: e["references"].append(e["references"][2]), "article is defined twice"),
    (lambda e: e["lesson"]["context"][1].update(basis="documented"), "documented needs a source"),
    (lambda e: e["lesson"]["context"][1].update(basis="inferred"), "inferred needs a source"),
    (lambda e: e["references"][0].update(file="Ghost.kt"), "Ghost.kt does not exist"),
    (lambda e: e["references"][0].update(symbol="claimNothing"), "does not occur"),
    (lambda e: e["references"][1].update(commit="0" * 40), "does not exist in demo"),
    (lambda e: e["references"][2].pop("url"), "needs `url`, or `access`"),  # neither url nor access
    (lambda e: e["references"][2].update(url="http://example.com/leases"), "does not match"),
    (lambda e: e["provenance"].pop("commit"), "so the commit is needed"),
    (lambda e: e["provenance"]["sources"][0].update(ref="article"), "sources"),
    (lambda e: e.update(similar=[link()]), "is this problem itself"),
])
def test_each_rule_of_format_3(lease3, change, message):
    change(lease3)
    assert message in errors(lease3)


def test_a_harder_version_is_not_similar(lease3, skewed):  # noqa: F811
    publish(lease3)
    publish(skewed | {"id": "skewed"})
    assert "version of it in a harder world" in errors(lease3 | {"similar": [link("skewed")]})
    store.annotate("lease-is-free", {"similar": [link("skewed")]})  # as a file edited by hand would
    library = {e["id"]: e for e in store.exercises()}
    assert learning.similar("lease-is-free", library) == learning.similar("skewed", library) == []


def test_similar_needs_a_common_topic_and_is_stored_once(lease3):
    publish(lease3)
    second = another(lease3, similar=[link()])
    assert "no topic in common" in errors(second | {"topics": [{"id": "locking", "because": ["expiry"]}]})
    publish(second)
    with pytest.raises(store.UserError, match="stored once"):
        exercises.annotate("lease-is-free", {"similar": [link("lease-again")]})


def test_a_reason_that_reads_from_one_side_only_is_a_warning(lease3):
    one_sided = {"id": "not-here", "kind": "adjacent", "why": "Both hand out work for a while. That one also has to say who may give it back."}
    assert any("point the wrong way" in w for w in publish(lease3 | {"similar": [one_sided]})["warnings"])


def test_an_unknown_similar_target_is_only_a_warning(lease3):
    report = publish(lease3 | {"similar": [link("not-here")]})
    assert any("not-here is not in this library" in w for w in report["warnings"])
    assert learning.similar("lease-is-free", {e["id"]: e for e in store.exercises()}) == []


# --- what is added later ----------------------------------------------------------------------

def test_annotate_changes_nothing_else(lease2):  # noqa: F811
    publish(lease2)
    path = store.exercise_path("lease-is-free")
    before, time = path.read_text(), path.stat().st_mtime_ns
    notes = {"topics": [{"id": "expiry", "because": ["expiry"]}]}
    cli("annotate", "lease-is-free", "-", stdin=json.dumps(notes))
    assert path.read_text() == json.dumps({**json.loads(before), **notes}, indent=2, ensure_ascii=False)
    assert path.stat().st_mtime_ns == time
    after = path.read_text()
    for bad, message in (({"statement": "x" * 300}, "statement cannot be added later"), ({"topics": [{"id": "nope", "because": ["expiry"]}]}, "not in the vocabulary")):
        assert message in cli("annotate", "lease-is-free", "-", stdin=json.dumps(bad), ok=False).stderr
    assert path.read_text() == after
    assert exercises.publish(lease2)["published"], "the file without notes is still the same exercise"
    assert exercises.add_all([lease2])["unchanged"] == ["lease-is-free"] and path.read_text() == after


def test_identical_ignores_what_is_said_about_a_problem(lease3):
    bare = {k: v for k, v in lease3.items() if k not in exercises.NOTES}
    assert exercises.identical(bare, lease3 | {"similar": [link("x")], "no_harder": "Complete."})
    assert not exercises.identical(bare, lease3 | {"title": "Something else"})


# --- the browser ------------------------------------------------------------------------------

def keys_of(value):
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in keys_of(v)}
    return {k for v in value for k in keys_of(v)} if isinstance(value, list) else set()


@pytest.fixture
def app3(lease3):
    publish(lease3)
    running = App()
    yield running
    running.stop()


def test_nothing_of_the_lesson_leaks_before_the_solution_opens(app3):
    exercise = app3.call(PATH)[1]
    seen = json.dumps([exercise, app3.call("/api/exercises")[1], app3.call("/api/topics")[1], app3.call("/api/progress")[1]])
    for marker in (*SECRET, ARTICLE, "About leases"):
        assert marker not in seen
    assert not {"lesson", "because", "basis", "introduced", "note", "why"} & keys_of(exercise) and exercise["references"] == []
    assert [t["id"] for t in exercise["topics"]] == ["expiry"]
    for opened in ("/source/0", "/reference/table", "/reference/first"):
        status, body = app3.call(PATH + opened)
        assert status == 400 and "opens together with the solution" in body["error"]


def test_after_the_solution_the_originals_open(app3, repo):
    solution = app3.call(PATH + "/solution", {})[1]
    assert solution["lesson"]["context"][1]["basis"] == "unknown" and len(solution["references"]) == 3
    assert solution["topics"][0]["because"] == ["A lease is free from its expiry instant on"]
    assert solution["requirements"][0]["basis"] == "source" and solution["provenance"]["introduced"]
    for opened in ("/source/0", "/reference/table"):
        status, file = app3.call(PATH + opened)
        assert status == 200 and "claimNext" in file["text"] and (file["line"], file["url"]) == (2, None)
    commit = app3.call(PATH + "/reference/first")[1]
    assert repo["commit"] in commit["text"] and "+class LeaseTable" in commit["text"]
    subprocess.run(["git", "-C", str(repo["path"]), "remote", "add", "origin", "git@github.com:someone/demo.git"], check=True)
    assert app3.call(PATH + "/source/0")[1]["url"] == f"https://github.com/someone/demo/blob/{repo['commit']}/Lease.kt#L2"
    for unlisted in ("/source/1", "/reference/nope", "/reference/article"):
        status, body = app3.call(PATH + unlisted)
        assert status == 400 and "lists no such file or commit" in body["error"]
    assert app3.call(PATH + "/source/..%2F..%2Fetc")[0] == 404
    with store.db() as con:
        con.execute("DELETE FROM repos")
    status, body = app3.call(PATH + "/source/0")
    assert status == 400 and "not connected" in body["error"]


def test_similar_problems_are_shown_at_both(app, lease3):  # noqa: F811
    exercises.publish(lease3, replace=True)
    publish(another(lease3, similar=[link(kind="less_explicit")]))
    mine = app.call(PATH)[1]["similar"]
    theirs = app.call("/api/exercises/lease-again")[1]["similar"]
    assert [(s["id"], s["kind"], s["incoming"], s["why"]) for s in mine] == [("lease-again", "less_explicit", True, WHY)]
    assert [(s["id"], s["incoming"]) for s in theirs] == [("lease-is-free", False)]
    after = app.call(PATH + "/submit", {"code": RIGHT})[1]["after"]
    assert [s["id"] for s in after["similar"]] == ["lease-again"] and "idea" not in after
    store.exercise_path("lease-again").unlink()
    assert app.call(PATH)[1]["similar"] == []



def test_changes_at_the_same_time_are_all_kept(lease3):
    """Found in review: two corrections at once both reported success, and one was gone."""
    publish(lease3 | {"explanation": "Alpha is wrong. Beta is wrong. " + lease3["explanation"]})
    code = ("import sys\nfrom codeprobe import exercises\nword = sys.argv[1]\nprint('ready', flush=True); sys.stdin.readline()\n"
            "for i in range(10):\n    exercises.correct('lease-is-free', {'field': 'explanation', 'was': f'{word} is wrong' if not i else f'{word} is {i}',"
            " 'now': f'{word} is {i + 1}', 'why': 'It said something else before.'})\n")
    both = [subprocess.Popen([sys.executable, "-c", code, word], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) for word in ("Alpha", "Beta")]
    for p in both:
        assert p.stdout.readline() == "ready\n"
    for p in both:
        p.stdin.write("go\n")
        p.stdin.flush()
    assert [p.wait(30) for p in both] == [0, 0]
    for p in both:
        p.communicate()
    after = store.exercise("lease-is-free")
    assert after["explanation"].startswith("Alpha is 10. Beta is 10.") and len(after["corrections"]) == 20


def test_what_publishing_again_leaves_out_is_said(lease3):
    publish(lease3)
    changed = copy.deepcopy(lease3)
    part(changed)["text"] = said("another text")
    report = publish(changed)
    assert report["published"] and "its lesson stayed as they were" in report["warnings"][-1]
    assert store.exercise("lease-is-free")["lesson"] == lease3["lesson"]


def test_the_same_similar_problem_twice_is_refused(lease3):
    assert "not-here is named twice" in errors(lease3 | {"similar": [link("not-here"), link("not-here")]})


def test_a_saved_reference_keeps_its_address(home):
    exercises.save_concepts(BOOK)
    moved = copy.deepcopy(BOOK)
    moved["references"][0]["url"] = "https://example.com/other"
    with pytest.raises(store.UserError, match="ch1 already names"):
        exercises.save_concepts(moved)
    assert exercises.save_concepts(moved, replace=True)["saved"] == 1


# --- books, articles and topics ---------------------------------------------------------------

BOOK = {"repo": "leasing", "kind": "book",
        "references": [{"id": "ch1", "kind": "book", "title": "A Book on Leases", "url": ARTICLE, "why": "Defines the lease and what it guarantees."}],
        "topics": [{"id": "one", "name": "Chapter 1", "domain": "Time", "explored": "yes", "paths": ["Lease.kt"]}],
        "concepts": [{"id": "lease-expiry", "name": "Lease expiry", "topic": "one", "summary": "A lease is free again once its time is over.",
                      "importance": 2, "prerequisites": [], "sources": [{"ref": "ch1"}]}]}


def from_book(lease3):
    ex = copy.deepcopy(lease3) | {"id": "lease-from-a-book", "references": BOOK["references"]}
    ex["lesson"]["pattern"]["sources"] = ex["lesson"]["context"][0]["sources"] = ["ch1"]
    ex["provenance"] = {"repo": "leasing", "sources": [{"ref": "ch1"}], "abstraction": ex["provenance"]["abstraction"], "introduced": ["The numbers and names"]}
    return ex


def test_a_book_from_the_map_to_the_solution(lease3, home):
    cli("concepts", "-", stdin=json.dumps(BOOK))
    cli("publish", "-", stdin=json.dumps(from_book(lease3)))
    running = App()
    try:
        path = "/api/exercises/lease-from-a-book"
        before = running.call(path)[1]
        assert before["provenance"]["commit"] is None and before["provenance"]["sources"] == [{"ref": "ch1"}]
        assert before["references"] == [{"id": "ch1", "kind": "book", "title": "A Book on Leases", "url": ARTICLE}]
        assert running.call(path + "/submit", {"code": RIGHT})[1]["status"] == "accepted"
        assert running.call(path + "/solution", {})[1]["references"] == BOOK["references"]
        for opened in ("/reference/ch1", "/source/0"):
            assert running.call(path + opened)[0] == 400
        source = next(s for s in running.call("/api/topics")[1]["sources"] if s["repo"] == "leasing")
        assert (source["kind"], source["commit"], source["references"][0]["url"]) == ("book", None, ARTICLE)
        assert next(r for r in running.call("/api/repos")[1] if r["name"] == "leasing")["kind"] == "book"
        assert "A book on time" in running.call("/api/study", {"subject": "A book on time"})[1]["prompt"]
        assert running.call("/api/study", {"subject": " "})[0] == 400
    finally:
        running.stop()


@pytest.mark.parametrize("change, message", [
    (lambda e: e["provenance"].update(sources=[{"file": "Lease.kt", "symbol": "claimNext"}], commit="0" * 40), "is not a repository"),
    (lambda e: e.update(references=[e["references"][0] | {"url": "https://example.com/elsewhere"}]), "not among the references of leasing"),
])
def test_a_book_is_cited_from_its_map(lease3, change, message):
    exercises.save_concepts(BOOK)
    ex = from_book(lease3)
    change(ex)
    assert message in errors(ex)


def test_a_source_without_a_path_never_touches_the_current_folder(repo, monkeypatch):
    monkeypatch.chdir(repo["path"])  # a git repository with a Lease.kt
    exercises.save_concepts(BOOK)
    book = store.repo("leasing")
    assert book["path"] == "" and not {"head", "problem", "commits_since_analysis"} & set(book)
    found = learning.coverage("leasing")[0]
    assert (found["code_files"], found["topics"][0]["code_files"], found["unclaimed"]) == (0, 0, {})
    with pytest.raises(store.UserError, match="is not a repository"):
        store.commits("leasing")


def test_an_agent_is_not_given_a_source_without_a_path(app, home, repo):  # noqa: F811
    exercises.save_concepts(BOOK)
    use_agent(home, "/bin/echo", "repos:", "{repos}", "end")
    app.call("/api/session", {})
    assert f"repos: {repo['path'].resolve()} end" in app.wait_for_session("failed")["detail"]


def test_a_book_and_a_repository_do_not_overwrite_each_other(repo):
    saved = store.repo("demo")["concept_map"]
    with pytest.raises(store.UserError, match="saved as a repository already"):
        exercises.save_concepts(BOOK | {"repo": "demo"})
    assert store.repo("demo")["concept_map"] == saved
    exercises.save_concepts(BOOK)
    with pytest.raises(store.UserError, match="saved as a book already"):
        exercises.save_concepts(saved | {"repo": "leasing"})
    assert store.repo("leasing")["concept_map"]["kind"] == "book"


def test_every_shipped_example_is_well_formed():
    # Publishing all of them takes minutes, so only what can be checked without the sandbox.
    found = [p for p in (Path(__file__).parent.parent / "examples").glob("*/*.json") if p.name != "concepts.map.json"]
    assert found
    for path in found:
        ex = json.loads(path.read_text())
        assert exercises.schema_errors(exercises.EXERCISE_SCHEMA, ex) == [], path.name
        assert exercises.note_errors(ex)[0] == [], path.name


def test_the_agent_interface_has_topics_and_annotate():
    assert {"get_topics", "annotate_exercise"} <= set(mcp.TOOLS)


def test_a_wrong_sentence_is_corrected_in_the_open(app, lease3):  # noqa: F811
    publish(lease3 | {"explanation": "A wrong beginning. " + lease3["explanation"]}, replace=True)
    path = store.exercise_path("lease-is-free")
    before, at = json.loads(path.read_text()), path.stat().st_mtime_ns
    was = "A wrong beginning"
    fix = {"field": "explanation", "was": was, "now": "A better beginning", "why": "The reference returns something else for this case."}
    assert exercises.correct("lease-is-free", fix)["corrections"][0]["was"] == was
    after = json.loads(path.read_text())
    assert after["explanation"] == before["explanation"].replace(was, "A better beginning") and path.stat().st_mtime_ns == at
    assert {k for k in after if after[k] != before.get(k)} == {"explanation", "corrections"}
    assert "corrections" not in app.call(PATH)[1], "it would quote the explanation before the solution is open"
    assert app.call(PATH + "/solution", {})[1]["corrections"][0]["why"] == fix["why"]
    exercises.correct("lease-is-free", [{**fix, "was": "A better beginning", "now": "An even better one"}])
    assert len(store.exercise("lease-is-free")["corrections"]) == 2, "earlier corrections stay"


@pytest.mark.parametrize("change", [{"field": "statement"}, {"field": "reference_solution"}, {"was": "not in the text"}, {"was": "e"}, {"why": "no"}, {"extra": 1}, {"now": LEASE["explanation"]}, {"now": 5}, {"field": ["x"]}])
def test_what_was_solved_cannot_be_corrected(lease3, change):
    publish(lease3)
    path = store.exercise_path("lease-is-free")
    before = path.read_bytes()
    with pytest.raises(store.UserError):
        exercises.correct("lease-is-free", {"field": "explanation", "was": lease3["explanation"], "now": "x" * 100, "why": "A reason that is long enough."} | change)
    assert path.read_bytes() == before
