"""A harder version of an exercise: what makes one valid, when it is offered, and what failing it does not take away."""
import copy
import json

import pytest

from codeprobe import exercises, learning, mcp, server, store
from test_app import RIGHT, app, use_agent  # noqa: F401  (fixture)
from test_exercises import cli, errors, status, submit
from test_library import lease2, suggested  # noqa: F401  (fixture)

T, DAY = 1_800_000_000, store.DAY
SKEWED = "def is_free(leased_until, now):\n    if leased_until is None:\n        return True\n    return leased_until + 5 <= now\n"


@pytest.fixture
def skewed(lease2, small_ok):  # noqa: F811
    """The lease exercise again, in a world where the clocks of two workers differ."""
    ex = copy.deepcopy(lease2) | {
        "id": "lease-with-skewed-clocks", "title": "Is the Lease Free on Every Clock?", "difficulty": "medium", "variant_of": "lease-is-free", "harder": True,
        "adds": "The clocks of two workers now differ by up to 5 seconds.", "reference_solution": SKEWED}
    ex["tests"] = {
        "public": [{"name": "no lease", "args": [None, 5], "expect": True, "explanation": "Nobody holds it."},
                   {"name": "just over", "args": [10, 12], "expect": False, "explanation": "The owner may still read 10."}],
        "hidden": [{"name": "first safe instant", "args": [10, 15], "expect": True, "edge": True, "covers": ["expiry"]},
                   {"name": "one second too early", "args": [10, 14], "expect": False, "edge": True, "covers": ["expiry"]},
                   {"name": "long over", "args": [10, 99], "expect": True, "covers": ["expiry"]},
                   {"name": "still held", "args": [10, 1], "expect": False, "covers": ["expiry"]},
                   {"name": "no lease at zero", "args": [None, 0], "expect": True, "covers": ["none"]}]}
    ex["wrong_solutions"] = [{"why": "Trusts one clock", "breaks": ["expiry"], "code": RIGHT},
                             {"why": "Treats a missing lease as held", "breaks": ["none"], "code": "def is_free(u, now):\n    return u is not None and u + 5 <= now\n"}]
    return ex


@pytest.fixture
def both(lease2, skewed):  # noqa: F811
    for ex in (lease2, skewed):
        report = exercises.publish(ex)
        assert report["published"], report["errors"]
    return report


def helped(exercise_id, at):
    with store.db() as con:
        con.execute("INSERT INTO help VALUES (?, 'hint', 1, ?)", (exercise_id, at))


# --- what makes a harder version valid -------------------------------------------------------

def test_the_report_says_which_cases_the_earlier_solution_fails(both):
    assert both["earlier_solution"] == {"passed": 5, "total": 7, "rejected_by": ["just over", "one second too early"]}


def test_a_version_that_the_earlier_solution_passes_is_not_harder(lease2, skewed):  # noqa: F811
    exercises.publish(lease2)
    same = lease2 | {"id": "same-again", **{k: skewed[k] for k in ("harder", "variant_of", "adds")}}
    assert "already passes every case" in errors(same)


def test_a_new_interface_is_allowed_but_cannot_be_compared(lease2, skewed):  # noqa: F811
    exercises.publish(lease2)
    renamed = lambda code: code.replace("is_free", "may_take")  # noqa: E731
    other = skewed | {"entry": {"kind": "function", "name": "may_take"}, "starter_code": renamed(skewed["starter_code"]), "reference_solution": renamed(SKEWED),
                      "wrong_solutions": [w | {"code": renamed(w["code"])} for w in skewed["wrong_solutions"]]}
    report = exercises.validate(other)
    assert report["ok"], report["errors"]
    assert any("adapted to the new interface" in w for w in report["warnings"])


@pytest.mark.parametrize("change, message", [
    ({"variant_of": None}, "'variant_of' is a dependency"), ({"adds": None}, "'adds' is a dependency"), ({"schema_version": 1}, "needs schema_version 2"),
    ({"variant_of": "nowhere"}, "nowhere is not published")])
def test_a_harder_version_names_its_original_and_what_changes(lease2, skewed, change, message):  # noqa: F811
    exercises.publish(lease2)
    assert message in errors({k: v for k, v in (skewed | change).items() if v is not None})


def test_a_harder_version_is_not_labelled_easier(lease2, skewed):  # noqa: F811
    exercises.publish(lease2 | {"difficulty": "hard"})
    assert "labelled medium, but its original is hard" in errors(skewed)


# --- evidence --------------------------------------------------------------------------------

def test_failing_the_harder_version_takes_nothing_away(both):
    submit("lease-is-free", "accepted", T)
    for i in range(3):
        submit("lease-with-skewed-clocks", "wrong_answer", T + 60 + i)
    before = learning.evidence(T + 120)[0]
    assert (before["status"], before["suggested_difficulty"]) == ("independent", "medium")
    assert before["facts"]["failed_submissions"] == 3 and before["unsolved_exercises"] == ["lease-with-skewed-clocks"]
    helped("lease-with-skewed-clocks", T + 200)
    submit("lease-with-skewed-clocks", "accepted", T + 300)
    assert status(T + 400)["lease-expiry"] == "independent", "nor does solving it with help"
    late = learning.evidence(T + 4 * DAY)[0]
    assert late["status"] == "due_for_review" and late["facts"]["last_practised"] == learning.day(T)


def test_failing_it_counts_only_when_the_original_was_never_solved(both):
    submit("lease-with-skewed-clocks", "wrong_answer", T)
    assert status(T + 1)["lease-expiry"] == "struggling"
    helped("lease-is-free", T + 2)
    submit("lease-is-free", "accepted", T + 3)
    submit("lease-with-skewed-clocks", "wrong_answer", T + 4)
    assert status(T + 5)["lease-expiry"] == "assisted", "a solve with help is not taken back either"


def test_failing_the_original_again_still_counts(both):
    submit("lease-is-free", "accepted", T)
    submit("lease-with-skewed-clocks", "accepted", T + DAY)
    submit("lease-is-free", "wrong_answer", T + 8 * DAY)
    assert status(T + 8 * DAY + 1)["lease-expiry"] == "struggling"


def test_a_harder_version_with_its_own_concept_is_judged_on_its_own(lease2, skewed):  # noqa: F811
    exercises.publish(lease2)
    assert exercises.publish(skewed | {"concepts": ["stale-write", "lease-expiry"]})["published"]
    submit("lease-is-free", "accepted", T)
    submit("lease-with-skewed-clocks", "wrong_answer", T + 60)
    assert status(T + 120) == {"lease-expiry": "independent", "stale-write": "struggling"}


def test_help_belongs_to_the_exercise_it_was_used_on(both):
    helped("lease-is-free", T)
    submit("lease-is-free", "accepted", T + 60)
    submit("lease-with-skewed-clocks", "accepted", T + 600)
    assert {e["id"]: e["status"] for e in learning.library()} == {"lease-is-free": "solved_with_help", "lease-with-skewed-clocks": "solved"}
    assert status(T + 700)["lease-expiry"] == "independent"


# --- when it is suggested --------------------------------------------------------------------

def test_the_original_goes_first_but_blocks_nothing(both):
    assert suggested(T) == ("lease-is-free", "never_practised")
    submit("lease-is-free", "wrong_answer", T)
    assert suggested(T + 1)[0] == "lease-is-free"
    assert learning.next_up({"lease-is-free"}, T + 1)["exercise"]["id"] == "lease-with-skewed-clocks"
    submit("lease-is-free", "accepted", T + 2 * DAY)
    assert suggested(T + 2 * DAY + 1)[0] == "lease-with-skewed-clocks"
    assert suggested(T + 6 * DAY)[0] == "lease-is-free", "a review checks the original, not something harder"


@pytest.mark.parametrize("with_help", [False, True])
def test_help_on_the_original_changes_nothing_about_what_comes_next(app, skewed, with_help):  # noqa: F811
    exercises.publish(skewed)
    if with_help:
        helped("lease-is-free", T)
    submit("lease-is-free", "accepted", T + 1)
    found = learning.next_up(now=T + 2)
    assert found["exercise"]["id"] == "lease-with-skewed-clocks" and "Is the Lease Free?" in found["why"]
    assert [e["id"] for e in app.call("/api/exercises/lease-is-free")[1]["further"]["harder"]] == ["lease-with-skewed-clocks"]


def test_a_solve_with_help_counts_towards_the_next_level(monkeypatch):
    def entry(name, difficulty, status):
        return {"id": name, "difficulty": difficulty, "concepts": [name], "repo": "r", "idea": None, "status": status, "concurrent": False, "task": "write", "variant_of": None}
    shelf = [entry("a", "easy", "solved_with_help"), entry("b", "easy", "solved_with_help"), entry("deep", "medium", "new"), entry("simple", "easy", "new")]
    monkeypatch.setattr(learning, "library", lambda: shelf)
    monkeypatch.setattr(learning, "evidence", lambda now=None: None)
    monkeypatch.setattr(learning, "recommend", lambda _: [{"concept": i, "repo": "r", "status": "never_practised", "facts": {"last_practised": None}} for i in ("deep", "simple")])
    assert learning.next_up()["exercise"]["id"] == "deep"


def test_a_prerequisite_solved_with_help_is_not_missing():
    def concept(name, state, *before):
        return {"repo": "r", "concept": name, "status": state, "prerequisites": before, "no_exercise": None, "importance": 1, "places_in_repo": 1,
                "facts": {"exercises_available": 1, "review_due": None, "last_practised": None, "failed_submissions": 0}}
    ranked = learning.recommend([concept("base", "assisted"), concept("next", "never_practised", "base"), concept("other", "never_practised", "unseen")])
    assert {c["concept"]: "Prerequisites without evidence" in c["why"] for c in ranked} == {"base": False, "next": False, "other": True}


def test_without_its_original_it_is_an_ordinary_exercise(both):
    store.exercise_path("lease-is-free").unlink()
    assert suggested(T)[0] == "lease-with-skewed-clocks"
    assert server.public_exercise(store.exercise("lease-with-skewed-clocks"))["original"] is None


def test_a_loop_of_originals_ends():
    loop = {"a": {"id": "a", "harder": True, "variant_of": "b"}, "b": {"id": "b", "harder": True, "variant_of": "a"}}
    assert learning.originals(loop["a"], loop) == ["b", "a"]


# --- the learner's page ---------------------------------------------------------------------

def test_the_page_offers_it_and_leaks_nothing(app, skewed):  # noqa: F811
    exercises.publish(skewed)
    base, harder = "/api/exercises/lease-is-free", "/api/exercises/lease-with-skewed-clocks"
    assert [e["id"] for e in app.call(base)[1]["further"]["harder"]] == ["lease-with-skewed-clocks"], "before solving, too"
    done = app.call(base + "/submit", {"code": RIGHT, "elapsed_s": 5})[1]
    assert done["after"]["next"] is None and done["after"]["related"] == [], "it is offered as a harder version, not as something different"
    further = app.call(base)[1]["further"]
    assert [(e["id"], e["adds"]) for e in further["harder"]] == [("lease-with-skewed-clocks", "The clocks of two workers now differ by up to 5 seconds.")]
    page = app.call(harder)[1]
    assert page["original"] == {"id": "lease-is-free", "title": "Is the Lease Free?", "status": "solved", "code": RIGHT}
    assert page["adds"] and "one second too early" not in str(page) and "leased_until + 5" not in str(page) and "wrong_solutions" not in page
    failed = app.call(harder + "/submit", {"code": RIGHT, "elapsed_s": 5})[1]
    assert failed["status"] == "wrong_answer"
    assert app.call(base)[1]["status"] == "solved"
    assert app.call(harder + "/submit", {"code": SKEWED, "elapsed_s": 5})[1]["status"] == "accepted"
    assert app.call(base)[1]["further"]["harder"][0]["status"] == "solved"


# --- asking for one -------------------------------------------------------------------------

def test_anybody_can_ask(app):  # noqa: F811
    assert app.call("/api/session", {"harder_than": "lease-is-free"})[1]["harder_than"] == "Is the Lease Free?"


def test_only_a_harder_version_answers_the_request(app, lease2, skewed):  # noqa: F811
    submit("lease-is-free", "accepted", T)
    view = app.call("/api/session", {"harder_than": "lease-is-free"})[1]
    assert view["session"]["status"] == "waiting" and view["harder_than"] == "Is the Lease Free?"
    assert "harder version" in view["prompt"] and "lease-is-free" in view["prompt"]
    assert "already open" in app.call("/api/session", {})[1]["error"]
    other = exercises.publish(lease2 | {"id": "lease-two", "concepts": ["stale-write"]}, "something else")
    assert other["published"] and not other["answered_session"]
    assert exercises.publish(skewed, "You solved the first one alone.")["answered_session"]
    session = app.call("/api/session")[1]["session"]
    assert (session["status"], session["exercise_id"]) == ("ready", "lease-with-skewed-clocks")


def test_an_agent_can_say_that_there_is_none(app, home):  # noqa: F811
    with pytest.raises(store.UserError, match="Say why"):
        learning.no_harder("lease-is-free", " ")
    submit("lease-is-free", "accepted", T)
    use_agent(home, "{python}", "-m", "codeprobe", "no-harder", "lease-is-free", "--reason", "Nothing about its world is worth changing.")
    app.call("/api/session", {"harder_than": "lease-is-free"})
    assert app.wait_for_session("none", "failed")["reason"] == "Nothing about its world is worth changing."
    assert app.call("/api/exercises/lease-is-free")[1]["further"] == {"harder": [], "none": "Nothing about its world is worth changing."}
    app.call("/api/session", {"harder_than": "lease-is-free"})
    app.wait_for_session("none", "failed")


def test_deleting_the_original_does_not_block_the_next_request(app):  # noqa: F811
    submit("lease-is-free", "accepted", T)
    app.call("/api/session", {"harder_than": "lease-is-free"})
    store.exercise_path("lease-is-free").unlink()
    assert app.call("/api/session")[1]["session"] is None
    status, view = app.call("/api/session", {})
    assert (status, view["session"]["status"], view["session"]["exercise_id"]) == (200, "waiting", None)


def test_the_mcp_tool_says_there_is_none(lease2):  # noqa: F811
    exercises.publish(lease2)
    store.open_session("lease-is-free")
    assert mcp.call("no_harder_version", {"id": "lease-is-free", "reason": "It is one comparison."})["answered_session"]
    assert store.session()["status"] == "none"


# --- progression is part of writing an exercise ------------------------------------------------

def test_publishing_asks_for_the_decision_and_a_reason_settles_it(lease2, skewed):  # noqa: F811
    assert "no-harder lease-is-free" in exercises.publish(lease2, "new")["next"]
    learning.no_harder("lease-is-free", "It is one comparison.")
    assert "next" not in exercises.publish(store.exercise("lease-is-free"))
    assert "next" not in exercises.publish(skewed), "one step at a time: a harder version is not extended again"


def test_the_decision_does_not_answer_an_ordinary_session(lease2):  # noqa: F811
    exercises.publish(lease2)
    store.open_session()
    assert json.loads(cli("no-harder", "lease-is-free", "--reason", "It is one comparison.").stdout)["answered_session"] is False
    assert store.session()["status"] == "waiting"


def test_the_reason_travels_with_the_exercise_and_shows_only_after_solving(app):  # noqa: F811
    before = store.exercise("lease-is-free")
    learning.no_harder("lease-is-free", "It is one comparison.")
    assert store.exercise("lease-is-free")["no_harder"] == "It is one comparison."
    assert exercises.add_all([before])["unchanged"] == ["lease-is-free"], "the exercise itself is the same"
    assert "one comparison" not in json.dumps([app.call("/api/exercises")[1], app.call("/api/exercises/lease-is-free")[1]])
    assert [e["no_harder"] for e in learning.library()] == [True]
    assert app.call("/api/exercises/lease-is-free")[1]["further"] == {"harder": [], "none": True}, "there is a reason, but it may name the approach"
    submit("lease-is-free", "accepted", T)
    assert app.call("/api/exercises/lease-is-free")[1]["further"] == {"harder": [], "none": "It is one comparison."}


def test_a_second_harder_version_is_questioned(both, skewed):
    again = exercises.validate(skewed | {"id": "lease-with-slow-clocks"})
    assert again["ok"] and any("lease-with-skewed-clocks" in w for w in again["warnings"])


# --- numbered families -------------------------------------------------------------------------

def test_the_number_is_the_place_in_the_chain():
    title = lambda i, **more: {"id": i, "title": i.upper(), "variant_of": None, **more}  # noqa: E731
    found = {e["id"]: e for e in (
        title("base"), title("second", variant_of="base", harder=True), title("third", variant_of="second", harder=True),
        title("branch", variant_of="base", harder=True), title("sideways", variant_of="base"),
        title("after-sideways", variant_of="sideways", harder=True), title("orphan", variant_of="deleted", harder=True))}
    assert {i: learning.numbered(e, found) for i, e in found.items()} == {
        "base": None, "second": "BASE II", "third": "BASE III", "branch": "BASE II",  # two ways to go on, each one step from the base
        "sideways": None, "after-sideways": "SIDEWAYS II", "orphan": None}


def test_the_number_is_shown_and_the_titles_stay(app, skewed):  # noqa: F811
    assert exercises.publish(skewed)["published"]
    shown = {e["id"]: (e["title"], e["numbered"]) for e in learning.library()}
    assert shown["lease-is-free"] == ("Is the Lease Free?", None)
    assert shown["lease-with-skewed-clocks"] == ("Is the Lease Free on Every Clock?", "Is the Lease Free? II")
    assert app.call("/api/exercises/lease-with-skewed-clocks")[1]["numbered"] == "Is the Lease Free? II"
