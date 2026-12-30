import json
import os
import subprocess
import time

import pytest

from codeprobe import sandbox


def exercise(code_calls=1, **more):
    return {"entry": {"kind": "function", "name": "f"}, "time_limit_s": 1,
            "tests": {"public": [{"name": "public", "args": [1], "expect": 1}], "hidden": [{"name": "hidden", "args": [2], "expect": 424242}]}, **more}


def probe(body, **more):
    """Run attack code inside f() and return what it managed to return."""
    code = "def f(x):\n" + "\n".join("    " + line for line in body.splitlines())
    return sandbox.run_case(exercise(**more), code, {"name": "probe", "args": [0], "expect": "never"})


def got(result):
    return result["rows"][0].get("got")


def test_right_and_wrong_answers():
    ok = sandbox.grade(exercise(), "def f(x): return 1 if x == 1 else 424242", hidden=True)
    assert (ok["status"], ok["passed"]) == ("accepted", 2)
    bad = sandbox.grade(exercise(), "def f(x): return 1", hidden=True)
    assert (bad["status"], bad["passed"]) == ("wrong_answer", 1)
    assert sandbox.grade(exercise(), "def f(x): return 1", hidden=False)["status"] == "accepted"


def test_grading_is_deterministic():
    code = "def f(x): return list({'a', 'b', 'c', 'dd', 'ee'}) + [__import__('random').random()]"
    runs = {json.dumps(got(sandbox.run_case(exercise(), code, {"name": "n", "args": [0]}))) for _ in range(4)}
    assert len(runs) == 1


@pytest.mark.parametrize("body", [
    f"return open('{os.path.abspath(sandbox.__file__)}').read()",
    "return open('/etc/passwd').read()",
    "import os; return os.listdir(os.path.expanduser('~'))",
    f"import os; return os.listdir('{os.path.expanduser('~')}')",
    "import os; return os.listdir('/Users')",
    "return open('/tmp/codeprobe-escape', 'w').write('x')",
    "return open('/private/var/tmp/codeprobe-escape', 'w').write('x')",
    "import subprocess; return subprocess.check_output(['/bin/ls', '/']).decode()",
    "import os; return os.fork()",
    "import os; os.execv('/bin/ls', ['ls', '/'])",
    "import os; return os.posix_spawn('/bin/ls', ['ls'], {})",
    "import socket; socket.create_connection(('1.1.1.1', 53), 1); return 'net'",
    "import socket; socket.create_connection(('127.0.0.1', 8321), 1); return 'net'",
    "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen(); return 'bound'",
    "import os; os.kill(os.getppid(), 0); return 'signalled'",
])
def test_attacks_on_the_host_are_refused(body):
    result = probe(body)
    assert result["status"] == "error", result
    assert "PermissionError" in result["error"]["types"] or "OSError" in result["error"]["types"], result


def test_a_shell_command_cannot_run():
    assert probe("import os; return os.system('echo hi > /tmp/codeprobe-escape')")["status"] != "pass"
    assert not os.path.exists("/tmp/codeprobe-escape")


def test_no_secrets_in_the_environment(monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "secret-value")
    assert "secret-value" not in json.dumps(got(probe("import os; return dict(os.environ)")))


def test_expected_values_and_other_cases_never_reach_the_process():
    """Search every object and the raw memory of every frame for the expected value or later inputs."""
    code = """
import gc, sys
def f(x):
    seen = []
    frame = sys._getframe()
    while frame:
        seen.append(repr(frame.f_locals)); seen.append(repr({k: v for k, v in frame.f_globals.items()}))
        frame = frame.f_back
    for o in gc.get_objects():
        try: seen.append(repr(o))
        except Exception: pass
    return [w for w in ('SECRET_EXPECTED', 'SECRET_LATER', 'SECRET_OTHER', 'SECRET_NAME') if any(''.join(w.split()) in s.replace(w_marker, '') for s in seen)]
w_marker = "('SECRET_EXPECTED', 'SECRET_LATER', 'SECRET_OTHER', 'SECRET_NAME')"
"""
    # The words above are in the submission itself, so look for a suffix only the host knows.
    code = code.replace("''.join(w.split())", "w + '_' + str(6 * 7)")
    ex = exercise()
    ex["tests"]["hidden"] = [{"name": "other", "args": ["SECRET_OTHER_42"], "expect": 1}]
    case = {"name": "SECRET_NAME_42", "steps": [{"call": "f", "args": [0], "expect": "SECRET_EXPECTED_42"}, {"call": "f", "args": ["SECRET_LATER_42"], "expect": 1}]}
    result = sandbox.run_case(ex, code, case)
    assert got(result) == []


def test_other_processes_are_invisible():
    """Their arguments and environment may hold secrets."""
    other = subprocess.Popen(["/bin/sleep", "20"], env={"CANARY": "sk-canary"})
    try:
        seen = got(probe(f"""
import ctypes
c = ctypes.CDLL(None)
mib, size, buf = (ctypes.c_int * 3)(1, 49, {other.pid}), ctypes.c_size_t(100000), ctypes.create_string_buffer(100000)
code = c.sysctl(mib, 3, buf, ctypes.byref(size), None, 0)
return [code, b'sk-canary' in buf.raw, c.proc_listallpids((ctypes.c_int * 5000)(), 20000), c.proc_pidpath({other.pid}, ctypes.create_string_buffer(4096), 4096)]"""))
    finally:
        other.kill()
    assert seen == [-1, False, 0, 0]


def test_race_expectations_are_not_sent():
    sent = []
    original = sandbox.Process.ask

    class Spy(sandbox.Process):
        def ask(self, message):
            sent.append(json.dumps(message))
            return original(self, message)

    case = {"name": "r", "steps": [{"race": {"a": {"call": "f", "args": [1]}, "b": {"call": "f", "args": [2]}}, "expect_any": [{"a": "EXPECTED", "b": "EXPECTED"}]}]}
    real, sandbox.Process = sandbox.Process, Spy
    try:
        sandbox.run_case(exercise(), "def f(x): return x", case)
    finally:
        sandbox.Process = real
    assert len(sent) > 3 and "EXPECTED" not in "".join(sent) and "expect" not in "".join(sent)


def test_hidden_results_reveal_no_inputs():
    tries = ["def f(x):\n    print('LEAK', x)\n    return x", "def f(x): raise ValueError(f'LEAK {x}')", "def f(x): raise type(f'LEAK{x}', (Exception,), {})()",
             "def f(x):\n    e = SyntaxError()\n    e.lineno = 424242\n    raise e"]
    for code in tries:
        two = exercise()
        two["tests"]["hidden"] += [{"name": "later", "args": [3], "expect": 424242}]
        hidden = sandbox.grade(two, code, hidden=True)["cases"][-1]
        assert hidden["hidden"] and "LEAK" not in json.dumps(hidden) and "424242" not in json.dumps(hidden)
        assert not {"rows", "stdout", "trace"} & set(hidden)


@pytest.mark.parametrize("body, status", [
    ("while True: pass", "timeout"),
    ("import time; time.sleep(60)", "timeout"),
    ("import signal; signal.signal(signal.SIGXCPU, signal.SIG_IGN)\nwhile True: pass", "timeout"),
    ("return len([0] * 10**9)", "memory_limit"),
    ("a = []\nwhile True: a.append(bytearray(10**6))", "memory_limit"),
    ("return 'x' * 5_000_000", "output_limit"),
    ("import os; os._exit(0)", "crashed"),
    ("import ctypes; ctypes.string_at(0)", "crashed"),
    ("import sys; sys.exit(0)", "error"),
    ("return f(x)", "error"),
    ("return {1, 2}", "error"),
    ("return float('nan')", "error"),
    ("import asyncio\nasync def g(): await asyncio.Future()\nreturn g()", "deadlock"),
])
def test_exhaustion_and_abnormal_ends(body, status):
    started = time.monotonic()
    result = probe(body)
    assert result["status"] == status, result
    assert time.monotonic() - started < 6


def test_flooding_output_is_capped():
    result = probe("for _ in range(10**5): print('y' * 100)\nreturn 1")
    assert result["status"] == "wrong_answer" and len(result["stdout"]) <= 10_000


def test_thread_flood_is_contained():
    result = probe("import threading, time\nfor _ in range(10**5): threading.Thread(target=time.sleep, args=(30,)).start()")
    assert result["status"] in ("error", "timeout", "memory_limit", "crashed")


@pytest.mark.parametrize("forged", ["not json", "[]", '{"value": 1', "[" * 200_000, '{"raised": 5}', '{"raised": {"types": 3}}', '{"done": 7, "pending": "x"}'])
def test_forged_protocol_replies_do_not_break_the_host(forged):
    """The submission can find the reply pipe. Nonsense on it must end the case, not the app."""
    code = f"import os\ndef f(x):\n    for fd in range(3, 12):\n        try: os.write(fd, {forged!r}.encode() + b'\\n')\n        except OSError: pass\n    return x"
    for case in ({"name": "n", "args": [1], "expect": 99}, {"name": "r", "steps": [{"race": {"a": {"call": "f", "args": [1]}, "b": {"call": "f", "args": [1]}}, "expect_any": [{"a": 99, "b": 99}]}]}):
        assert sandbox.run_case(exercise(), code, case)["status"] != "pass"


def test_no_process_survives():
    probe("import time; time.sleep(60)")
    assert "cpu_s" not in subprocess.run(["pgrep", "-fl", "sandbox-exec"], capture_output=True, text=True).stdout


def test_refuses_to_run_without_isolation(monkeypatch):
    monkeypatch.setattr(sandbox, "SANDBOX_EXEC", "/nonexistent")
    with pytest.raises(sandbox.SandboxError):
        probe("return 1")


def test_a_broken_sandbox_is_not_a_wrong_answer(monkeypatch):
    monkeypatch.setattr(sandbox, "PROFILE", "(version 1)(nonsense)")
    with pytest.raises(sandbox.SandboxError, match="failed to start"):
        probe("return 1")


@pytest.mark.parametrize("want, value, same", [
    (1, True, False), (0, False, False), (None, False, False), (0.3, 0.1 + 0.2, True), (1, 1.0, True), ([1, 2], [1, 2, 3], False),
    ({"a": [1]}, {"a": [1]}, True), ("1", 1, False), (10**17, 10**17 + 1, False), ([], {}, False)])
def test_equal(want, value, same):
    assert sandbox.equal(want, value) is same


# --- time and interleavings -------------------------------------------------------------------

def test_virtual_time_is_exact_and_instant():
    code = "import asyncio\nfrom codeprobe import now\nasync def f(x):\n    await asyncio.sleep(3600)\n    return now()"
    started = time.monotonic()
    result = sandbox.run_case(exercise(), code, {"name": "n", "steps": [{"advance": 10}, {"call": "f", "args": [1], "expect": 3610}]})
    assert result["status"] == "pass" and time.monotonic() - started < 2


def test_lost_update_is_found_only_by_interleaving(counter):
    from conftest import ADD_LOST_UPDATE
    result = sandbox.grade(counter, ADD_LOST_UPDATE, hidden=True)
    failed = [c["name"] for c in result["cases"] if c["status"] != "pass"]
    assert failed == ["two at once", "two different amounts", "three at once"]
    trace = result["cases"][1]["trace"]
    assert trace.index("t1:read") < trace.index("t0:write") or trace.index("t0:read") < trace.index("t1:write")


def test_all_interleavings_are_explored():
    """Two tasks with three steps each (start + two checkpoints) interleave in C(6,3) = 20 ways."""
    code = "from codeprobe import checkpoint\nasync def f(x):\n    await checkpoint('a')\n    await checkpoint('b')\n    return x"
    case = {"name": "r", "steps": [{"race": {"a": {"call": "f", "args": [1]}, "b": {"call": "f", "args": [2]}}, "expect_any": [{"a": 1, "b": 2}]}]}
    assert sandbox.run_case(exercise(), code, case)["interleavings"] == {"explored": 20, "exhaustive": True}
    assert sandbox.run_case(exercise(), code, {**case, "max_schedules": 5})["interleavings"] == {"explored": 10, "exhaustive": False}


def test_lock_order_deadlock_is_found():
    code = """
import asyncio
from codeprobe import checkpoint
class S:
    def __init__(self): self.x, self.y = asyncio.Lock(), asyncio.Lock()
    async def go(self, flip):
        first, second = (self.y, self.x) if flip else (self.x, self.y)
        async with first:
            await checkpoint('holding one')
            async with second: return True
"""
    ex = exercise() | {"entry": {"kind": "class", "name": "S"}}
    race = {"race": {"a": {"call": "go", "args": [False]}, "b": {"call": "go", "args": [True]}}, "expect_any": [{"a": True, "b": True}]}
    assert sandbox.run_case(ex, code, {"name": "r", "steps": [race]})["status"] == "deadlock"
    ordered = code.replace("(self.y, self.x) if flip else (self.x, self.y)", "self.x, self.y")
    assert sandbox.run_case(ex, ordered, {"name": "r", "steps": [race]})["status"] == "pass"


def test_task_names_can_be_reused():
    """Found in review: a second race with the same names was graded on the first one's results."""
    code = "class S:\n    free = 2\n    async def take(self):\n        self.free -= 1\n        return self.free >= 0\n    def main(self): return 'old'"
    ex = exercise() | {"entry": {"kind": "class", "name": "S"}}
    race = {"race": {"a": {"call": "take"}, "main": {"call": "take"}}, "expect_any": [{"a": True, "main": True}]}
    result = sandbox.run_case(ex, code, {"name": "r", "steps": [{"call": "main", "expect": "old"}, race, race]})
    assert result["status"] == "wrong_answer" and result["rows"][2]["got"] == {"a": False, "main": False}


@pytest.mark.parametrize("body, want", [
    ("    async with asyncio.TaskGroup() as g:\n        a, b = g.create_task(step(1)), g.create_task(step(2))\n    return [a.result(), b.result()]", [1, 2]),
    ("    return await asyncio.gather(step(1), step(2))", [1, 2]),
    ("    try: await asyncio.wait_for(asyncio.sleep(9), 3)\n    except TimeoutError: return now()", 3),
    ("    async with asyncio.timeout(5): return await step(7)", 7),
    ("    s, log = asyncio.Semaphore(1), []\n    async def use(n):\n        async with s: log.append(await step(n))\n    await asyncio.gather(use(1), use(2))\n    return log", [1, 2]),
    ("    t = asyncio.create_task(step(1))\n    await asyncio.sleep(0)\n    t.cancel()\n    return [isinstance(r, asyncio.CancelledError) for r in await asyncio.gather(t, return_exceptions=True)]", [True]),
    ("    closed = []\n    async def gen():\n        try:\n            yield 1\n        finally: closed.append(await step('closed'))\n    async for _ in gen(): break\n    await asyncio.sleep(1)\n    return closed", ["closed"]),
])
def test_asyncio_behaves_as_usual(body, want):
    code = "import asyncio\nfrom codeprobe import checkpoint, now\nasync def step(n):\n    await checkpoint('s')\n    return n\nasync def f(x):\n" + body
    result = sandbox.run_case(exercise(), code, {"name": "n", "args": [1], "expect": want})
    assert result["status"] == "pass", result


def test_threads_are_refused_clearly():
    result = probe("import asyncio, time\nasync def g(): return await asyncio.to_thread(time.sleep, 0.05)\nreturn g()")
    assert result["status"] == "error" and "threads are not supported" in result["error"]["message"]


def test_a_copy_of_the_solution_shares_nothing_with_it():
    ex = exercise(support_code="from codeprobe import solution_copy\ndef elsewhere():\n    return solution_copy().add()\n")
    code = "from support import elsewhere\nseen = []\ndef add():\n    seen.append(1)\n    return len(seen)\ndef f(x):\n    return [add(), elsewhere(), elsewhere(), add()]\n"
    assert got(sandbox.run_case(ex, code, {"name": "c", "args": [0], "expect": 0})) == [1, 1, 1, 2]


def test_a_copy_of_the_solution_can_store_its_own_classes():
    """Found in review: pickle looked for the class in the first copy, so a correct program was refused."""
    ex = exercise(support_code="from codeprobe import solution_copy\ndef elsewhere():\n    return solution_copy().save()\n")
    code = "import pickle\nfrom dataclasses import dataclass\nfrom support import elsewhere\n@dataclass\nclass Row:\n    n: int\ndef save():\n    return pickle.loads(pickle.dumps(Row(3))).n\ndef f(x):\n    return [save(), elsewhere()]\n"
    assert got(sandbox.run_case(ex, code, {"name": "c", "args": [0], "expect": 0})) == [3, 3]


def test_state_does_not_leak_between_cases_or_interleavings():
    code = "calls = []\ndef f(x):\n    calls.append(x)\n    return len(calls)"
    case = {"name": "r", "steps": [{"race": {"a": {"call": "f", "args": [1]}, "b": {"call": "f", "args": [2]}}, "expect_any": [{"a": 1, "b": 2}, {"a": 2, "b": 1}]}]}
    result = sandbox.run_case(exercise(), code, case)
    assert result["status"] == "pass" and result["interleavings"]["explored"] == 2


def test_a_result_is_taken_when_the_call_returns():
    """Found in review: an early return of a dict that was filled in later passed as the final answer."""
    code = '''
import asyncio
shared = {"ready": False}
async def go(first):
    if first:
        await asyncio.sleep(5)
        shared["ready"] = True
    return shared
'''
    ex = {"entry": {"kind": "function", "name": "go"}, "support_code": ""}
    race = {"race": {"a": {"call": "go", "args": [True]}, "b": {"call": "go", "args": [False]}}, "expect_any": [{"a": {"ready": True}, "b": {"ready": True}}]}
    result = sandbox.run_case(ex, code, {"name": "r", "steps": [race]})
    assert result["status"] == "wrong_answer"
    assert result["rows"][0]["got"] == {"a": {"ready": True}, "b": {"ready": False}}
