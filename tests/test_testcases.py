"""Typed test cases are data: parsed, never evaluated."""
import pytest

from codeprobe import sandbox, store, testcases

SUPPORT = "class Store:\n    def __init__(self, v):\n        self.v = v\n    def peek(self):\n        return self.v\n"


def test_reads_the_syntax_the_app_prints():
    ex = {"entry": {"kind": "class", "name": "Cache"}, "support_code": SUPPORT}
    case = testcases.parse(ex, 'Cache(db := Store({"a": [1, -2.5, None, True]}), 3)\nget("a")\ndb.peek()\nadvance 5\nput(db)')
    assert case["init"] == [{"$new": "Store", "args": [{"a": [1, -2.5, None, True]}], "$as": "db"}, 3]
    assert case["steps"] == [{"call": "get", "args": ["a"]}, {"call": "peek", "args": [], "on": "db"}, {"advance": 5}, {"call": "put", "args": [{"$ref": "db"}]}]


@pytest.mark.parametrize("text", ["", "get(1)", "Cache()\nx.peek()", "Cache()\n_private()", "Cache(open('/etc/passwd'))", "Cache({1: 2})",
                                  "Cache({'$ref': 'x'})", "Cache()\nadvance 0", "Cache()\nget(unknown)", "Cache(b'x')"])
def test_refuses_anything_else(text):
    with pytest.raises(store.UserError):
        testcases.parse({"entry": {"kind": "class", "name": "Cache"}, "support_code": SUPPORT}, text)


def test_a_hidden_failure_in_a_validation_report_has_no_values(lease):
    from codeprobe import exercises
    result = sandbox.grade(lease, "def is_free(u, now):\n    return u is None or u < now\n", hidden=True)
    failing = next(c for c in result["cases"] if c["status"] != "pass")
    assert "[10, 10]" not in exercises.failure(failing)


BOX = {"entry": {"kind": "class", "name": "Box"}, "support_code": "",
       "reference_solution": "class Box:\n    def __init__(self, n):\n        self.n = n\n    def get(self):\n        return self.n\n    def take(self):\n        return True\n",
       "tests": {"public": [{"name": "public", "init": [1], "steps": [{"call": "get", "expect": 1}]}],
                 "hidden": [{"name": "hidden", "init": [1], "steps": [{"call": "take", "expect": True}]}]}}


def test_a_call_that_only_hidden_cases_check_is_still_judged():
    code = BOX["reference_solution"].replace("return True", "return 'garbage'")
    assert sandbox.custom_case(BOX, code, testcases.parse(BOX, "Box(1)\ntake()") | {"name": "mine"})["status"] == "wrong_answer"


def test_a_failing_constructor_still_shows_the_case():
    code = BOX["reference_solution"].replace("self.n = n", "raise KeyError(n)")
    result = sandbox.run_case(BOX, code, BOX["tests"]["public"][0])
    assert result["rows"] == [] and result["init"] == [1] and result["steps"] == BOX["tests"]["public"][0]["steps"]


def test_huge_numbers_and_blank_cases():
    with pytest.raises(store.UserError):
        testcases.parse(BOX, "Box(0x" + "F" * 3900 + ")\nget()")
    picked = testcases.parse_all(BOX, ["", "Box(1)\nget()", "  \n"])
    assert [(c["name"], c["typed"]) for c in picked] == [("Case 2", True)]


def test_reads_the_two_fields_of_a_class_case_like_leetcode():
    ex = {"entry": {"kind": "class", "name": "Cache"}, "support_code": SUPPORT}
    case = testcases.parse(ex, {"ops": '["Cache", "get", "db.peek", "advance"]', "args": '[[db := Store([1]), 3], ["a"], [], [5]]'})
    assert case == testcases.parse(ex, 'Cache(db := Store([1]), 3)\nget("a")\ndb.peek()\nadvance 5')


def test_reads_one_field_per_parameter():
    ex = {"entry": {"kind": "function", "name": "f"}}
    assert testcases.parse(ex, {"params": ["[1, 2]", "None"]}) == testcases.parse(ex, "f([1, 2], None)")


@pytest.mark.parametrize("fields", [{"ops": '["Cache", "get"]', "args": "[[]]"}, {"ops": '["Cache", "get(1)"]', "args": "[[], []]"},
                                    {"ops": "Cache", "args": "[[]]"}, {"ops": '["Cache"]', "args": "[1]"}, {"params": ["1); import os"]},
                                    {"params": "1"}, {"ops": [], "args": []}, {}])
def test_refuses_broken_fields(fields):
    with pytest.raises(store.UserError):
        testcases.parse({"entry": {"kind": "class", "name": "Cache"}, "support_code": SUPPORT}, fields)


def test_a_load_error_is_reported_whichever_case_runs_first(lease):
    picked = testcases.parse_all(lease, ["is_free()", "is_free(1, 2)"])
    assert sandbox.grade(lease, "def x(:", hidden=False, picked=picked)["status"] == "load_error"
