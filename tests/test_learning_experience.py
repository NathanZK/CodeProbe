"""What the learner is told: what next, which rule broke, what to take along."""
import copy

import pytest

from codeprobe import exercises, learning, server, store
from test_app import RIGHT, WRONG, app  # noqa: F401  (fixture)
from test_exercises import errors, status, submit
from test_library import lease2  # noqa: F401  (fixture)

T = 1_800_000_000


def test_format_2_needs_a_takeaway_and_explained_examples(lease2):
    no_note = copy.deepcopy(lease2)
    del no_note["tests"]["public"][0]["explanation"]
    assert "'no lease' needs an explanation" in errors(no_note)
    del lease2["takeaway"]
    assert "takeaway" in errors(lease2)


def test_a_repair_task_starts_from_a_program_that_only_hidden_cases_reject(lease2):
    fix = lease2 | {"task": "fix", "starter_code": WRONG}
    assert exercises.validate(fix)["ok"]
    assert "passes the examples" in errors(fix | {"starter_code": "def is_free(u, now):\n    return False\n"})


def test_only_the_main_concept_is_judged(lease):
    """One failure used to mark every tagged concept as weak, though nobody knows which part failed."""
    lease["concepts"] = ["lease-expiry", "stale-write"]
    exercises.publish(lease)
    submit("lease-is-free", "wrong_answer", T)
    assert status(T + 1) == {"lease-expiry": "struggling", "stale-write": "never_practised"}


def test_help_today_blocks_reassignment_and_lowers_the_level(lease):
    exercises.publish(lease | {"difficulty": "medium"})
    with store.db() as con:
        con.execute("INSERT INTO help VALUES ('lease-is-free', 'solution', NULL, ?)", (T,))
    submit("lease-is-free", "accepted", T + 60)
    assert learning.evidence(T + 120)[0]["suggested_difficulty"] == "easy"
    with pytest.raises(store.UserError, match="with help within the last day"):
        learning.assign("lease-is-free", "again", T + 3600)
    learning.assign("lease-is-free", "again", T + 2 * store.DAY)


def test_a_concept_left_out_on_purpose_is_not_recommended(lease, repo):
    concept_map = store.repo("demo")["concept_map"]
    concept_map["concepts"][1]["no_exercise"] = "A formula; nothing to work out."
    exercises.save_concepts(concept_map)
    assert [c["concept"] for c in learning.recommend(learning.evidence())] == ["lease-expiry"]


def test_a_failing_case_names_its_rules_and_nothing_else_leaks(app, lease2):  # noqa: F811
    exercises.publish(lease2 | {"id": "lease-two", "concepts": ["stale-write"]})
    assert "takeaway" not in app.call("/api/exercises/lease-two")[1]
    result = app.call("/api/exercises/lease-two/submit", {"code": WRONG, "elapsed_s": 5})[1]
    failed = [c for c in result["cases"] if c["status"] != "pass"]
    assert failed[0]["rules"] == ["A lease is free from its expiry instant on"]
    assert "after" not in result
    done = app.call("/api/exercises/lease-two/submit", {"code": RIGHT, "elapsed_s": 5})[1]
    assert done["after"]["takeaway"] == lease2["takeaway"]
    assert done["after"]["next"]["exercise"]["id"] == "lease-is-free"
    assert app.call("/api/next")[1]["exercise"]["id"] == "lease-is-free"


def test_a_published_exercise_can_be_replaced_on_request(lease):
    exercises.publish(lease)
    better = lease | {"title": "Is This Lease Free?"}
    assert not exercises.publish(better)["published"]
    store.annotate("lease-is-free", {"corrections": []})
    replaced = exercises.publish(better, replace=True)
    assert replaced["published"] and "had corrections, and this one does not" in replaced["warnings"][-1]
    assert store.exercise("lease-is-free")["title"] == "Is This Lease Free?"
