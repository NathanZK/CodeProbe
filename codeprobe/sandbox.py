"""Host side of execution: the only place where a submission is judged.

The submission runs in a separate, Seatbelt-confined Python process (see shim.py). This module
feeds it one step at a time and compares the answers here, so expected values never leave the host.
"""
import builtins
import ctypes
import json
import math
import random
import signal
import struct
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SANDBOX_EXEC = "/usr/bin/sandbox-exec"
PYTHON = Path(sys._base_executable).resolve()
SHIM = (Path(__file__).parent / "shim.py").read_text()
MAX_LINE = 1_000_000
DEFAULT_SCHEDULES = 200

# Deny everything, then allow only what CPython needs to start. No writes, network, fork or other programs.
# process-info is denied explicitly: "deny default" leaves other processes' arguments and environment readable.
PROFILE = f"""(version 1)
(deny default)
(allow process-exec (literal "{PYTHON}"))
(allow file-read* (literal "/") (subpath "{PYTHON.parent.parent}") (subpath "/usr/lib") (subpath "/System/Library")
  (subpath "/System/Volumes/Preboot/Cryptexes") (literal "/dev/null") (literal "/dev/urandom") (literal "/dev/random"))
(allow file-write-data (literal "/dev/null"))
(allow sysctl-read (sysctl-name-prefix "hw.") (sysctl-name-prefix "kern.os") (sysctl-name-prefix "vm.") (sysctl-name "kern.version")
  (sysctl-name "kern.hostname") (sysctl-name "kern.maxfilesperproc") (sysctl-name "kern.argmax") (sysctl-name "kern.usrstack64")
  (sysctl-name "kern.bootargs") (sysctl-name "security.mac.lockdown_mode_state"))
(deny process-info*)
(allow process-info* (target self))
(allow signal (target self))
"""

_grading = threading.Lock()  # one grading run at a time keeps time limits meaningful


class SandboxError(RuntimeError):
    """The sandbox itself could not run. Never reported as a wrong answer."""


class Stopped(Exception):
    """The submission process ended early: timeout, memory_limit, output_limit or crashed."""

    def __init__(self, status):
        self.status = status


def memory_used(pid):
    """Physical footprint in bytes. macOS does not enforce RLIMIT_AS, so the host polls instead."""
    buf = ctypes.create_string_buffer(512)
    if ctypes.CDLL(None).proc_pid_rusage(pid, 0, buf) != 0:
        return 0
    return struct.unpack_from("16s8Q", buf)[8]


class Process:
    def __init__(self, exercise, code):
        if sys.platform != "darwin" or not Path(SANDBOX_EXEC).exists():
            raise SandboxError("Submissions need macOS sandbox-exec; refusing to run code without isolation.")
        limit = exercise.get("time_limit_s", 2)
        self.wall_s = limit * 2 + 1  # CPU time is the real limit; wall time catches sleeping code
        self.max_bytes = exercise.get("memory_mb", 256) * 1024 * 1024
        self.stop_reason = None
        self.stdout = ""
        self.proc = subprocess.Popen(
            [SANDBOX_EXEC, "-p", PROFILE, str(PYTHON), "-s", "-S", "-B", "-P", "-c", SHIM],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd="/", env={"PYTHONHASHSEED": "0", "LC_ALL": "en_US.UTF-8"}, start_new_session=True,
        )
        self.watchdog = threading.Thread(target=self._watch, daemon=True)
        self.watchdog.start()
        try:
            self.ask({"code": code, "support": exercise.get("support_code", ""), "entry": exercise["entry"],
                      "cpu_s": math.ceil(limit), "wall_s": self.wall_s})
        except Stopped:
            detail = self.proc.stderr.read().decode(errors="replace").strip()
            self.close()
            raise SandboxError(f"The sandbox failed to start: {detail or 'no diagnostics'}") from None

    def _watch(self):
        deadline = time.monotonic() + self.wall_s
        while self.proc.poll() is None:
            if time.monotonic() > deadline:
                self.stop("timeout")
            elif memory_used(self.proc.pid) > self.max_bytes:
                self.stop("memory_limit")
            time.sleep(0.01)

    def stop(self, reason):
        self.stop_reason = self.stop_reason or reason
        self.proc.kill()

    def ask(self, message):
        """Send one message, return the reply. Anything unexpected from the child ends the case."""
        try:
            self.proc.stdin.write(json.dumps(message).encode() + b"\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass  # the read below reports why it died
        line = self.proc.stdout.readline(MAX_LINE)
        if not line:
            self.proc.wait()
            self.watchdog.join()
            by_cpu_limit = self.proc.returncode in (-signal.SIGXCPU, -signal.SIGALRM, -signal.SIGKILL)
            raise Stopped(self.stop_reason or ("timeout" if by_cpu_limit else "crashed"))
        try:
            reply = json.loads(line)
            if not isinstance(reply, dict):
                raise ValueError
        except (ValueError, RecursionError):
            self.stop("crashed")
            raise Stopped("output_limit" if len(line) >= MAX_LINE else "crashed") from None
        self.stdout += str(reply.pop("out", ""))[:10_000]
        if reply.get("output_limit"):
            raise Stopped("output_limit")
        return reply

    def close(self):
        self.proc.kill()
        self.proc.wait()
        for pipe in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            try:
                pipe.close()
            except BrokenPipeError:
                pass


def equal(want, got):
    """JSON equality, except True is not 1 and floats compare with a small tolerance."""
    if isinstance(want, bool) or isinstance(got, bool):
        return want is got
    if isinstance(want, (int, float)) and isinstance(got, (int, float)):
        if isinstance(want, int) and isinstance(got, int):
            return want == got
        return math.isclose(want, got, rel_tol=1e-9, abs_tol=1e-9)
    if isinstance(want, list) and isinstance(got, list):
        return len(want) == len(got) and all(map(equal, want, got))
    if isinstance(want, dict) and isinstance(got, dict):
        return want.keys() == got.keys() and all(equal(v, got[k]) for k, v in want.items())
    return type(want) is type(got) and want == got


def outcome_matches(want, reply):
    """`want` is an expected value, or {"raises": "ClassName"}."""
    if isinstance(want, dict) and set(want) == {"raises"}:
        return want["raises"] in reply.get("raised", {}).get("types", [])
    return "value" in reply and equal(want, reply["value"])


def acceptable(step):
    if "expect_any" in step:
        return step["expect_any"]
    return [{"raises": step["raises"]}] if "raises" in step else [step.get("expect")]


def checked(step):
    return any(k in step for k in ("expect", "expect_any", "raises"))


def steps_of(exercise, case):
    """Function cases may use the short form {args, expect}; everything else lists steps."""
    if "steps" in case:
        return case["steps"]
    return [{"call": exercise["entry"]["name"], **{k: v for k, v in case.items() if k in ("args", "expect", "expect_any", "raises")}}]


def request(step):
    """The part of a step the submission may see. Expectations must never be sent."""
    return {k: step[k] for k in ("call", "on", "args") if k in step}


class Failed(Exception):
    def __init__(self, status, error=None):
        self.status, self.error = status, error


def run_race(box, step, choose, trace):
    for name, call in step["race"].items():
        state = box.ask({"op": "spawn", "name": name, **request(call)})
        if "raised" in state:
            raise Failed("error", state["raised"])
    while True:
        done, pending = state.get("done", {}), state.get("pending", [])
        if "error" in state:
            raise Failed("error", state["error"])
        if all(name in done for name in step["race"]):
            return {name: done[name] for name in step["race"]}
        if pending:
            index = choose(len(pending))
            trace.append(str(pending[index]))
            state = box.ask({"op": "release", "index": index})
        else:
            state = box.ask({"op": "tick"})
            if not state.get("ticked"):
                raise Failed("deadlock")


def run_schedule(box, exercise, case, choose):
    """Play the case once against a fresh world. Returns (status, rows, trace, error)."""
    rows, trace = [], []
    try:
        loaded = box.ask({"op": "new"})
        if "raised" in loaded:
            return "load_error", rows, trace, loaded["raised"]
        built = box.ask({"op": "construct", "init": case.get("init", [])})
        if "raised" in built:
            return "error", rows, trace, built["raised"]
        for step in steps_of(exercise, case):
            row = {"step": step, "ok": False}
            rows.append(row)
            if "advance" in step:
                box.ask({"op": "advance", "seconds": step["advance"]})
                row["ok"] = True
                continue
            if "race" in step:
                done = run_race(box, step, choose, trace)
                row["got"] = {n: r["value"] if "value" in r else {"raises": r["raised"]["types"][0]} for n, r in done.items()}
                row["ok"] = any(want.keys() == done.keys() and all(outcome_matches(want[n], done[n]) for n in want)
                                for want in step["expect_any"])
                crashed = next((r["raised"] for r in done.values() if "raised" in r), None)
            else:
                reply = box.ask({"op": "call", **request(step)})
                if reply.get("deadlock"):
                    raise Failed("deadlock")
                if "error" in reply:
                    raise Failed("error", reply["error"])
                row["got"] = reply["value"] if "value" in reply else {"raises": reply["raised"]["types"][0]}
                crashed = reply.get("raised")
                row["ok"] = any(outcome_matches(w, reply) for w in acceptable(step)) if checked(step) else not crashed
            if case.get("record"):  # the reference solution is asked what it does, not judged
                row["ok"] = True
            if not row["ok"]:
                return ("error" if crashed else "wrong_answer"), rows, trace, crashed
    except Failed as f:
        return f.status, rows, trace, f.error
    except Stopped as s:
        return s.status, rows, trace, None
    except (KeyError, TypeError, AttributeError, IndexError, ValueError, RecursionError):
        return "crashed", rows, trace, None  # the submission forged a malformed reply
    return "pass", rows, trace, None


def run_case(exercise, code, case):
    """Run one case; a case containing a race is replayed under many interleavings."""
    started = time.monotonic()
    racing = any("race" in s for s in steps_of(exercise, case))
    budget = case.get("max_schedules", DEFAULT_SCHEDULES) if racing else 1
    box = Process(exercise, code)
    explored, exhaustive, prefix = 0, False, []
    try:
        while True:
            taken = []

            def choose(options):
                at = len(taken)
                pick = min(prefix[at], options - 1) if at < len(prefix) else 0
                taken.append((pick, options))
                return pick

            result = run_schedule(box, exercise, case, choose)
            explored += 1
            if result[0] != "pass":
                break
            while taken and taken[-1][0] + 1 >= taken[-1][1]:
                taken.pop()
            if not taken:
                exhaustive = True
                break
            if explored >= budget:
                break
            prefix = [pick for pick, _ in taken]
            prefix[-1] += 1
        if racing and not exhaustive and result[0] == "pass":
            # Depth-first search only varied the late decisions; sample whole schedules with a fixed seed too.
            rng = random.Random(0)
            for _ in range(budget):
                result = run_schedule(box, exercise, case, rng.randrange)
                explored += 1
                if result[0] != "pass":
                    break
    finally:
        box.close()
    status, rows, trace, error = result
    out = {"name": case["name"], "status": status, "rows": rows, "init": case.get("init", []), "stdout": box.stdout[:10_000],
           "ms": round((time.monotonic() - started) * 1000)}
    if not rows:  # it failed before the first step, so there is nothing else to show
        out["steps"] = steps_of(exercise, case)
    if error:
        out["error"] = error
    if case.get("feedback") and status != "pass":
        out["feedback"] = case["feedback"]
    if racing:
        out["interleavings"] = {"explored": explored, "exhaustive": exhaustive}
        out["trace"] = trace if status != "pass" else []
    return out


def redact(result, code):
    """What may be shown about a hidden case: its name, outcome and the author's feedback. No inputs or values."""
    shown = {k: result[k] for k in ("name", "status", "ms", "feedback", "interleavings") if k in result}
    if "error" in result:
        # The class name is chosen by the submission, so only standard names pass through.
        known = [t for t in result["error"]["types"] if isinstance(getattr(builtins, str(t), None), type)]
        line = result["error"].get("line")
        shown["error"] = {"types": known[:1], "message": "", "line": line if type(line) is int and 0 < line <= code.count("\n") + 1 else None}
    return {**shown, "hidden": True}


def created(value, found=None):
    """{variable name: support class} for every object the arguments create."""
    found = {} if found is None else found
    if isinstance(value, dict) and "$new" in value and "$as" in value:
        found[value["$as"]] = value["$new"]
    for v in value.values() if isinstance(value, dict) else value if isinstance(value, list) else []:
        created(v, found)
    return found


def custom_case(exercise, code, case):
    """Run a case the user typed: ask the reference solution what should happen, then judge the submission by that.

    Only the reference's return values and exception classes leave this function."""
    reference = run_case(exercise, exercise["reference_solution"], {**case, "record": True})
    every = exercise["tests"]["public"] + exercise["tests"]["hidden"]
    raised = {s["raises"] for c in every for s in steps_of(exercise, c) if "raises" in s}
    got = [r.get("got") for r in reference["rows"]]
    if reference["status"] != "pass" or any(isinstance(g, dict) and set(g) == {"raises"} and g["raises"] not in raised for g in got):
        return {"name": case["name"], "status": "invalid_case", "custom": True, "rows": [], "init": case.get("init", []), "ms": reference["ms"]}
    # A call is judged only where the exercise's own cases check it for one exact answer. Support objects are
    # known by their class, so the variable names the user picks do not matter.
    exact, loose = set(), set()
    for c in every:
        classes = created(c.get("init", []) + [s.get("args", []) for s in steps_of(exercise, c)])
        for s in steps_of(exercise, c):
            if "call" in s and checked(s):
                (loose if "expect_any" in s else exact).add((classes.get(s.get("on")), s["call"]))
    judged, classes = exact - loose, created(case.get("init", []) + [s.get("args", []) for s in case["steps"]])
    steps, unjudged = [], {}
    for index, (step, value) in enumerate(zip(case["steps"], got)):
        if "advance" not in step:
            if isinstance(value, dict) and set(value) == {"raises"}:
                step = {**step, "raises": value["raises"]}
            elif (classes.get(step.get("on")), step["call"]) in judged:
                step = {**step, "expect": value}
            else:
                unjudged[index] = value
        steps.append(step)
    result = run_case(exercise, code, {**case, "steps": steps})
    for index, value in unjudged.items():
        if index < len(result["rows"]):
            result["rows"][index]["reference"] = value
    return {**result, "custom": True}


def visible(result):
    """What the browser gets: public and custom cases, and hidden ones up to the first failure."""
    if not result or not result.get("cases"):
        return result
    first = next((i for i, c in enumerate(result["cases"]) if c["status"] != "pass"), None)
    if first is None:
        return result
    cases = [c for i, c in enumerate(result["cases"]) if i <= first or not c.get("hidden")]
    return {**result, "cases": cases, "first_failed": first + 1}


def grade(exercise, code, hidden, picked=None):
    """Run the public cases, or the ones picked for a run, plus hidden ones for a submission. Returns the result that is stored and shown."""
    public = picked or exercise["tests"]["public"]
    cases = public + (exercise["tests"]["hidden"] if hidden else [])

    def one(case):
        return (custom_case if case.get("typed") else run_case)(exercise, code, case)

    with _grading:
        first = one(cases[0])
        if first["status"] == "load_error":
            return {"status": "load_error", "passed": 0, "total": len(cases), "cases": [first]}
        with ThreadPoolExecutor(4) as pool:
            results = [first, *pool.map(one, cases[1:])]
        # A typed case the reference cannot run never loads the submission, so look past the first.
        broken = next((r for r in results if r["status"] == "load_error"), None)
        if broken:
            return {"status": "load_error", "passed": 0, "total": len(cases), "cases": [broken]}
    failing = next((r for r in results if r["status"] != "pass"), None)
    return {
        "status": failing["status"] if failing else "accepted",
        "passed": sum(r["status"] == "pass" for r in results),
        "total": len(results),
        # Hidden cases are stored and shown in full only up to the first failure; later ones keep just their outcome.
        "cases": [r if not hidden or i < len(public) else {**r, "hidden": True} if failing is None or i <= results.index(failing) else redact(r, code)
                  for i, r in enumerate(results)],
    }
