"""The running app over real HTTP, the MCP server over real stdio, and agents as real processes."""
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pytest

from codeprobe import exercises, sandbox, store

RIGHT = "def is_free(u, now):\n    return u is None or u <= now\n"
WRONG = "def is_free(u, now):\n    return u is None or u < now\n"


class App:
    def __init__(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.start()

    def start(self):
        env = {k: v for k, v in os.environ.items() if "KEY" not in k and "TOKEN" not in k}
        self.proc = subprocess.Popen([sys.executable, "-m", "codeprobe", "serve", "--port", str(self.port)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        assert b"running at" in self.proc.stdout.readline()

    def stop(self, how=signal.SIGTERM):
        self.proc.send_signal(how)
        self.proc.wait(10)
        self.proc.stdout.close()

    def call(self, path, body=None, headers=(), raw=None):
        data = raw if raw is not None else None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data, {"Content-Type": "application/json", **dict(headers)})
        try:
            with urllib.request.urlopen(request, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def wait_for_session(self, *statuses):
        for _ in range(200):
            session = self.call("/api/session")[1]["session"]
            if session["status"] in statuses:
                return session
            time.sleep(0.05)
        raise AssertionError(session)


@pytest.fixture
def app(lease):
    exercises.publish(lease)
    running = App()
    yield running
    if running.proc.poll() is None:
        running.stop()


def test_solve_and_survive_a_restart(app):
    path = "/api/exercises/lease-is-free"
    assert app.call(path + "/run", {"code": WRONG})[1]["status"] == "accepted", "the public cases do not show the bug"
    status, bad = app.call(path + "/submit", {"code": WRONG, "elapsed_s": 30})
    assert (status, bad["status"], bad["passed"]) == (200, "wrong_answer", 5)
    assert app.call(path + "/submit", {"code": RIGHT, "elapsed_s": 90})[1]["status"] == "accepted"
    before = app.call("/api/progress")[1]
    app.stop()
    app.start()
    assert app.call("/api/progress")[1] == before
    assert [a["status"] for a in app.call(path + "/attempts")[1]] == ["accepted", "wrong_answer"], "runs are not attempts"
    assert [h["kind"] for h in before["history"]] == ["submit", "submit"]
    assert app.call(path)[1]["status"] == "solved"


def test_the_browser_never_receives_the_answers(app, lease):
    seen = json.dumps([app.call(p)[1] for p in ("/api/exercises", "/api/exercises/lease-is-free", "/api/progress", "/api/session")])
    seen += json.dumps(app.call("/api/exercises/lease-is-free/submit", {"code": WRONG})[1])
    assert lease["reference_solution"] not in json.loads(json.dumps(seen)) and "wrong_solutions" not in seen and "reference_solution" not in seen
    assert lease["hints"][0] not in seen
    assert json.dumps(lease["tests"]["hidden"][1]["args"]) not in seen


def test_hints_and_solution_are_recorded(app, lease):
    path = "/api/exercises/lease-is-free"
    assert app.call(path + "/hint", {})[1]["hints"] == lease["hints"][:1]
    assert app.call(path + "/hint", {})[1]["hints"] == lease["hints"]
    assert app.call(path + "/hint", {})[1]["hints"] == lease["hints"]
    assert app.call(path + "/solution", {})[1]["code"] == lease["reference_solution"]
    app.call(path + "/submit", {"code": RIGHT})
    assert [h["kind"] for h in store.help_used()] == ["hint", "hint", "solution"]
    assert app.call(path)[1]["status"] == "solved_with_help"


def test_a_deleted_exercise_is_not_offered(app, lease):
    store.open_session()
    store.answer_session(lease["id"], "gap")
    assert app.call("/api/session")[1]["session"]["exercise_id"] == lease["id"]
    store.exercise_path(lease["id"]).unlink()
    assert app.call("/api/session")[1]["session"] is None
    assert app.call("/api/exercises")[1] == [] and app.call("/api/progress")[0] == 200


def test_source_notes_open_with_the_solution(app, lease):
    """Authors explain the mechanism there, which would be an unrecorded hint."""
    path = "/api/exercises/lease-is-free"
    assert app.call(path)[1]["provenance"] == {**lease["provenance"], "abstraction": None, "sources": [{"file": "Lease.kt", "symbol": "claimNext"}]}
    app.call(path + "/submit", {"code": RIGHT})
    assert app.call(path + "/solution", {})[1]["provenance"] == lease["provenance"]
    assert store.help_used() == []


def processes():
    return subprocess.run(["ps", "-axo", "pid=,ppid="], capture_output=True, text=True).stdout.splitlines()


def descendants(pid):
    pairs, found = [tuple(map(int, line.split())) for line in processes()], {pid}
    while more := {child for child, parent in pairs if parent in found} - found:
        found |= more
    return found - {pid}


def test_killed_while_grading(app):
    """kill -9 during a submission: the attempt is kept as interrupted and the sandbox does not linger."""
    import threading
    slow = "import time\ndef is_free(u, now):\n    time.sleep(60)\n"
    t = threading.Thread(target=lambda: pytest.raises(Exception, app.call, "/api/exercises/lease-is-free/submit", {"code": slow}))
    t.start()
    time.sleep(0.7)
    running = descendants(app.proc.pid)
    assert running, "the submission is not running yet"
    app.stop(signal.SIGKILL)
    t.join()
    app.start()
    assert app.call("/api/exercises/lease-is-free/attempts")[1][0]["status"] == "interrupted"
    time.sleep(6)
    alive = {int(line.split()[0]) for line in processes()}
    assert not running & alive


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {"Host": "evil.example"}, {"Origin": "null"}])
def test_other_websites_are_refused(app, headers):
    assert app.call("/api/exercises/lease-is-free/run", {"code": RIGHT}, headers)[0] == 403
    assert app.call("/api/exercises", headers=headers)[0] == 403


def test_bad_requests(app):
    path = "/api/exercises/lease-is-free/run"
    assert app.call(path, raw=b"{oops")[0] == 400
    assert app.call(path, raw=b"[]")[0] == 400
    assert app.call(path, {"code": 5})[0] == 400
    assert app.call(path, {"code": RIGHT, "elapsed_s": "x"})[0] == 400
    assert app.call(path, {"code": RIGHT}, {"Content-Type": "text/plain"})[0] == 415
    assert app.call(path, raw=b"x", headers={"Content-Length": "1000001"})[0] == 413
    assert app.call("/api/exercises/nope")[0] == 400
    for bad in ("/static/../server.py", "/static/%2e%2e/server.py", "/vendor/monaco/../../../pyproject.toml", "/nope"):
        assert app.call(bad)[0] == 404
    assert app.call("/api/repos", {"path": "/tmp"})[0] == 400
    assert app.call("/api/exercises")[0] == 200, "still alive"


def test_first_failing_case_is_shown_and_later_hidden_ones_are_not(app, lease):
    path = "/api/exercises/lease-is-free"
    one_late = "def is_free(u, now):\n    return u is None or u <= now - (1 if u == 10 and now == 99 else 0) if now != 99 else False\n"
    result = app.call(path + "/submit", {"code": one_late})[1]
    assert [c["name"] for c in result["cases"]] == ["no lease", "active lease", "the exact expiry instant", "long expired"]
    passed, failed = result["cases"][2], result["cases"][3]
    assert passed["rows"][0]["step"]["args"] == [10, 10] and passed["rows"][0]["got"] is True
    assert failed["rows"][0]["step"] == {"call": "is_free", "args": [10, 99], "expect": True} and failed["rows"][0]["got"] is False
    assert (result["passed"], result["total"], result["first_failed"]) == (6, 7, 4)
    past = app.call(path + "/attempts")[1][0]["result"]
    assert past["cases"] == result["cases"], "passed hidden cases stay visible in the attempt"
    seen = json.dumps([result, past, app.call("/api/progress")[1]])
    for later in lease["tests"]["hidden"][2:]:
        assert later["name"] not in seen


def test_custom_cases_run_against_the_reference(app, lease):
    path = "/api/exercises/lease-is-free"
    status, result = app.call(path + "/run", {"code": WRONG, "cases": ["is_free(7, 7)", "is_free(None, 3)"]})
    assert status == 200 and result["status"] == "wrong_answer"
    mine = result["cases"]
    assert [c["custom"] for c in mine] == [True, True] and [c["status"] for c in mine] == ["wrong_answer", "pass"]
    assert mine[0]["rows"][0]["step"]["expect"] is True and mine[0]["rows"][0]["got"] is False
    assert lease["reference_solution"] not in json.dumps(result)
    assert app.call(path + "/attempts")[1] == []
    for bad in ("is_free(__import__('os'), 1)", "other(1, 2)", "is_free(1e999, 1)", "is_free(u, now=1)", "is_free(" * 500):
        status, error = app.call(path + "/run", {"code": RIGHT, "cases": [bad]})
        assert status == 400 and "case 1" in error["error"].lower(), bad
    assert app.call(path + "/run", {"code": RIGHT, "cases": "is_free(1, 1)"})[0] == 400


def test_run_runs_exactly_the_cases_in_the_panel(app, lease):
    path = "/api/exercises/lease-is-free"
    result = app.call(path + "/run", {"code": WRONG, "cases": [{"example": 1}, "is_free(7, 7)", {"example": 1}]})[1]
    assert [(c["name"], c["status"]) for c in result["cases"]] == [("Case 1", "pass"), ("Case 2", "wrong_answer"), ("Case 3", "pass")]
    assert (result["passed"], result["total"]) == (2, 3)
    assert result["cases"][0]["rows"][0]["step"]["args"] == [10, 5]
    assert app.call(path + "/run", {"code": RIGHT})[1]["total"] == 2, "no list means the examples"
    for bad in ([], [""], [{"example": 2}], [{"example": -1}], [{"example": True}], [{"hidden": 0}], [5]):
        assert app.call(path + "/run", {"code": RIGHT, "cases": bad})[0] == 400, bad


def test_a_failed_case_can_be_read_back_and_run_again(app, lease):
    path, name = "/api/exercises/lease-is-free", "the exact expiry instant"
    assert app.call(path + "/run", {"code": RIGHT, "cases": [{"revealed": name}]})[0] == 400, "not reached yet"
    app.call(path + "/submit", {"code": WRONG})
    # A submission stored by an earlier version kept only the outcome of a hidden case.
    old = store.attempts()[0]["result"]
    old["cases"][2] = sandbox.redact(old["cases"][2], WRONG)
    store.finish_attempt(store.attempts()[0]["id"], old)
    failed = app.call(path + "/attempts")[1][0]["result"]["cases"][2]
    assert failed["name"] == name and failed["steps"] == [{"call": "is_free", "args": [10, 10], "expect": True}]
    again = app.call(path + "/run", {"code": WRONG, "cases": [{"revealed": name}]})[1]
    assert [(c["name"], c["status"]) for c in again["cases"]] == [("Case 1", "wrong_answer")]
    assert app.call(path + "/run", {"code": RIGHT, "cases": [{"revealed": "long expired"}]})[0] == 400


def test_a_failed_hidden_case_comes_back_whole(app, lease, home):
    """Rows stop at the first wrong step; the case to add to the panel must not."""
    app.stop()
    lease |= {"id": "two-steps"}
    lease["tests"]["hidden"][0] = {"name": "asked twice", "edge": True, "steps": [{"call": "is_free", "args": [10, 10], "expect": True}, {"call": "is_free", "args": [10, 9], "expect": False}]}
    exercises.publish(lease)
    app.start()
    path, whole = "/api/exercises/two-steps", lease["tests"]["hidden"][0]["steps"]
    sent = app.call(path + "/submit", {"code": WRONG})[1]["cases"][2]
    assert len(sent["rows"]) == 1 and sent["steps"] == whole and sent["init"] == []
    assert app.call(path + "/attempts")[1][0]["result"]["cases"][2]["steps"] == whole
    for _ in range(60):  # later submissions that never reach the case do not hide it again
        store.finish_attempt(store.start_attempt("two-steps", "submit", "x", 0), {"status": "load_error", "cases": []})
    assert app.call(path + "/run", {"code": RIGHT, "cases": [{"revealed": "asked twice"}]})[0] == 200


# --- agents -------------------------------------------------------------------------------------

def use_agent(home, *command):
    (home / "agent.json").write_text(json.dumps({"name": "Testbot", "command": list(command)}))


def test_without_an_agent_the_session_waits_for_any(app, home):
    state = app.call("/api/session", {})[1]
    assert state["session"]["status"] == "waiting" and state["agent"] is None and "guide" in state["prompt"]
    store.answer_session("lease-is-free", "because")  # what `codeprobe assign` does, from another process
    ready = app.wait_for_session("ready")
    assert (ready["exercise_id"], ready["reason"]) == ("lease-is-free", "because")


def test_a_started_agent_can_answer(app, home):
    use_agent(home, "{python}", "-m", "codeprobe", "assign", "lease-is-free", "--reason", "from the agent")
    app.call("/api/session", {})
    assert app.wait_for_session("ready", "failed")["reason"] == "from the agent"


@pytest.mark.parametrize("command, message", [
    (["/nonexistent/agent"], "Could not start Testbot"),
    (["/bin/sh", "-c", "echo no credentials; exit 3"], "no credentials"),
    (["/usr/bin/true"], "without publishing"),
    (["/bin/echo", "repos:", "{repos}"], "/demo"),
])
def test_agent_failures_are_reported(app, home, command, message):
    use_agent(home, *command)
    app.call("/api/session", {})
    assert message in app.wait_for_session("failed")["detail"]
    assert app.call("/api/exercises/lease-is-free/run", {"code": RIGHT})[1]["status"] == "accepted", "practice still works"


def test_a_second_start_on_the_same_port_disturbs_nothing(app, home):
    use_agent(home, sys.executable, "-c", "import time; time.sleep(60)")
    app.call("/api/session", {})
    app.wait_for_session("running")
    second = subprocess.run([sys.executable, "-m", "codeprobe", "serve", "--port", str(app.port)], capture_output=True, text=True, timeout=30)
    assert second.returncode, "the port is taken"
    assert "Traceback" not in second.stderr and str(app.port) in second.stderr
    assert app.call("/api/session")[1]["session"]["status"] == "running", "the first one still works on it"
    app.call("/api/session/cancel", {})


def test_two_requests_at_once_start_one_agent(app, home):
    use_agent(home, sys.executable, "-c", "import time; time.sleep(60)")
    with ThreadPoolExecutor(4) as pool:
        assert {status for status, _ in pool.map(lambda _: app.call("/api/session", {}), range(4))} == {200}
    assert len(list((home / "work").iterdir())) == 1
    with store.db() as con:
        assert con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1
    app.call("/api/session/cancel", {})


def test_cancel_stops_the_agent(app, home):
    use_agent(home, "/bin/sh", "-c", "sleep 98765")
    app.call("/api/session", {})
    app.wait_for_session("running")
    app.call("/api/session/cancel", {})
    time.sleep(0.5)
    assert app.call("/api/session")[1]["session"]["status"] == "cancelled"
    assert not subprocess.run(["pgrep", "-f", "sleep 98765"], capture_output=True).stdout


def test_mcp_server(lease):
    def ask(*messages):
        lines = "".join((m if isinstance(m, str) else json.dumps({"jsonrpc": "2.0", **m})) + "\n" for m in messages)
        done = subprocess.run([sys.executable, "-m", "codeprobe", "mcp"], input=lines, capture_output=True, text=True, timeout=60)
        return [json.loads(line) for line in done.stdout.splitlines()]

    def tool(name, **arguments):
        return {"id": name, "method": "tools/call", "params": {"name": name, "arguments": arguments}}

    store.open_session()
    broken = lease | {"hints": []}
    replies = ask(
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {"method": "notifications/initialized"}, {"id": 2, "method": "tools/list"},
        tool("get_brief"), "garbage", {"id": 3, "method": "no/such"}, tool("nonsense"), tool("validate_exercise"), tool("validate_exercise", exercise=broken),
        tool("publish_exercise", exercise=lease, reason="gap"), tool("get_history"), tool("export_exercise", id="ghost"))
    assert [r["id"] for r in replies] == [1, 2, "get_brief", None, 3, "nonsense", "validate_exercise", "validate_exercise", "publish_exercise", "get_history", "export_exercise"]
    assert len(replies[1]["result"]["tools"]) == 15
    assert "demo" in replies[2]["result"]["content"][0]["text"]
    assert "error" in replies[3] and replies[4]["error"]["code"] == -32601
    assert replies[5]["result"]["isError"] and replies[6]["result"]["isError"] and replies[10]["result"]["isError"]
    assert json.loads(replies[7]["result"]["content"][0]["text"])["ok"] is False
    published = json.loads(replies[8]["result"]["content"][0]["text"])
    assert published["published"] and published["answered_session"]
    assert store.session()["exercise_id"] == lease["id"]
