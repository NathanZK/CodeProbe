"""Local web app: static files plus a small JSON API. Binds to loopback only."""
import ast
import json
import mimetypes
import re
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import agent, exercises, learning, sandbox, store, testcases

ROOT = Path(__file__).resolve().parent
NODE = ROOT.parent / "node_modules"
STATIC = {
    "/static/": ROOT / "static",
    "/vendor/monaco/": NODE / "monaco-editor" / "min",
    "/vendor/marked/": NODE / "marked",
    "/vendor/dompurify/": NODE / "dompurify" / "dist",
}
MAX_BODY = 1_000_000
CSP = ("default-src 'self'; script-src 'self'; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; font-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


def public_exercise(ex):
    """What the browser may see: never hidden cases, the solution, wrong solutions or unrevealed hints."""
    used = store.help_used(ex["id"])
    shown = max((h["n"] for h in used if h["kind"] == "hint"), default=0)
    keep = ("id", "title", "task", "difficulty", "concepts", "learning_objectives", "statement", "constraints", "entry", "starter_code",
            "variant_of", "harder", "adds", "generated_by", "time_limit_s", "memory_mb")
    everything = learning.submissions()
    subs = [s for s in everything if s["exercise_id"] == ex["id"]]
    # The author's notes explain the mechanism, so they open with the solution.
    origin = {**ex["provenance"], "abstraction": None, "sources": [{"file": s["file"], "symbol": s["symbol"]} for s in ex["provenance"]["sources"]]}
    # Names for the input fields of a function exercise, taken from the signature the user already sees.
    params = next(([a.arg for a in n.args.args] for n in ast.parse(ex["starter_code"]).body
                   if ex["entry"]["kind"] == "function" and getattr(n, "name", None) == ex["entry"]["name"]), [])
    original = None
    if ex.get("harder") and store.exercise_path(ex["variant_of"]).exists():
        before = [s for s in everything if s["exercise_id"] == ex["variant_of"]]
        original = {"id": ex["variant_of"], "title": store.exercise(ex["variant_of"])["title"], "status": learning.exercise_status(before),
                    "code": next((s["code"] for s in reversed(before) if s["accepted"]), None)}
    solution_open = any(h["kind"] == "solution" for h in used) or any(s["accepted"] for s in subs)
    further = learning.further(ex)
    if further["none"] and not solution_open:
        further["none"] = True  # there is a reason, but it may name the approach
    return {**{k: ex[k] for k in keep if k in ex}, "original": original, "numbered": learning.numbered(ex, {e["id"]: e for e in store.exercises()}), "further": further, "params": params, "provenance": origin, "support_code": ex.get("support_code", ""), "concurrent": ex.get("concurrent", False),
            "examples": ex["tests"]["public"], "hidden_count": len(ex["tests"]["hidden"]),
            "hints": ex["hints"][:shown], "hint_count": len(ex["hints"]), "status": learning.exercise_status(subs),
            "solution_open": solution_open}


def session_view():
    cfg = agent.config()
    session = store.session()
    if session and session["exercise_id"] and not store.exercise_path(session["exercise_id"]).exists():
        session = None  # the user deleted that exercise
    asked = store.exercise(session["exercise_id"]) if session and session["exercise_id"] and session["status"] != "ready" else None
    return {"session": session, "agent": cfg["name"] if cfg else None, "prompt": agent.session_prompt(session), "harder_than": asked and asked["title"], "inbox": exercises.inbox_files(),
            "inbox_path": str(store.home() / "inbox")}


def new_session(body):
    if not store.repos():
        raise store.UserError("Connect a repository first.")
    base = body.get("harder_than")
    if base is not None:
        store.exercise(str(base))  # it has to exist
    if session_view()["session"] is None:
        cancel_session({})  # an open request about a deleted exercise is not shown, so nobody could cancel it
    current = store.open_session(base)
    if current["exercise_id"] != base:
        raise store.UserError("Another request is already open. Cancel it first, or wait for its exercise.")
    if current["status"] == "waiting":
        agent.start(current)
    return session_view()


def cancel_session(body):
    current = store.session()
    if current:
        store.update_session(current["id"], "cancelled")
        agent.stop(current["id"])
    return session_view()


def attempt(exercise_id, body, kind):
    ex, code, elapsed = store.exercise(exercise_id), body.get("code"), body.get("elapsed_s", 0)
    if not isinstance(code, str) or len(code) > 200_000 or any("\ud800" <= c <= "\udfff" for c in code):
        raise store.UserError("code must be a string of at most 200,000 valid characters")
    if isinstance(elapsed, bool) or not isinstance(elapsed, int) or not 0 <= elapsed < 10**7:
        raise store.UserError("elapsed_s must be a whole number of seconds")
    if kind == "run":  # practice only: nothing is recorded
        picked = testcases.parse_all(ex, body["cases"], revealed(exercise_id)) if "cases" in body else None
        return sandbox.grade(ex, code, hidden=False, picked=picked)
    attempt_id = store.start_attempt(exercise_id, kind, code, elapsed)
    try:
        result = sandbox.grade(ex, code, hidden=True)
    except BaseException:
        store.finish_attempt(attempt_id, {"status": "interrupted", "cases": []})
        raise
    store.finish_attempt(attempt_id, result)
    return {"attempt": attempt_id, **with_case(ex, sandbox.visible(result)), **({"after": after(ex)} if result["status"] == "accepted" else {})}


def after(ex):
    """What to take along from a solved exercise, and where to go."""
    found = learning.library()
    by_id = {e["id"]: e for e in found}
    # Harder versions of one problem are offered as that. "Next" and "same idea" mean a different problem.
    root = {i: [i, *learning.originals(e, by_id)][-1] for i, e in by_id.items()}
    family = {i for i in root if root[i] == root[ex["id"]]}
    following = learning.next_up(family)
    idea = next(e["idea"] for e in found if e["id"] == ex["id"])
    skip = family | {following and following["exercise"]["id"]}
    return {"objectives": ex["learning_objectives"], "takeaway": ex.get("takeaway"), "next": following, "idea": idea,
            "related": [e for e in found if idea and e["idea"] == idea and e["id"] not in skip][:3]}


def hint(exercise_id, body):
    ex = store.exercise(exercise_id)
    shown = len(public_exercise(ex)["hints"])
    if shown < len(ex["hints"]):
        store.add_help(exercise_id, "hint", shown + 1)
    return {"hints": ex["hints"][:shown + 1]}


def solution(exercise_id, body):
    ex = store.exercise(exercise_id)
    if not public_exercise(ex)["solution_open"]:
        store.add_help(exercise_id, "solution")
    return {"code": ex["reference_solution"], "explanation": ex["explanation"], "takeaway": ex.get("takeaway"), "requirements": ex.get("requirements", []), "provenance": ex["provenance"]}


def with_case(ex, result):
    """Give each shown, failing hidden case its whole input and the rules it checks. Rows stop at the first wrong step, and older submissions stored none."""
    rules = {r["id"]: r["text"] for r in ex.get("requirements", [])}
    hidden = {c["name"]: c for c in ex["tests"]["hidden"]}
    for c in (result or {}).get("cases", []):
        if c["status"] != "pass" and c.get("hidden") and c["name"] in hidden:
            case = hidden[c["name"]]
            if any(r["step"] != s for r, s in zip(c.get("rows", []), sandbox.steps_of(ex, case))):
                continue  # the exercise was replaced: this is another case now
            c.update(rows=c.get("rows", []), init=case.get("init", []), steps=sandbox.steps_of(ex, case),
                     rules=[rules[r] for r in case.get("covers", []) if r in rules])
    return result


def submissions_of(exercise_id, limit=50):
    """Stored submissions as the browser may see them."""
    found = store.attempts(exercise_id, kind="submit", limit=limit)
    for a in found:
        a["result"] = sandbox.visible(a["result"])
    return found


def revealed(exercise_id):
    """Names of the hidden cases a submission has already shown."""
    return {c["name"] for a in submissions_of(exercise_id, limit=-1) for c in (a["result"] or {}).get("cases", []) if c.get("hidden")}


def past_attempts(exercise_id, body):
    ex, found = store.exercise(exercise_id), submissions_of(exercise_id)
    for a in found:
        with_case(ex, a["result"])
    return [{k: a[k] for k in ("id", "status", "code", "elapsed_s", "created", "result")} for a in found]


def progress(body):
    """Failed case names would reveal hidden cases the user has not reached; agents get them through the brief."""
    concepts, history = learning.recommend(learning.evidence()), learning.history()
    mine = {}
    for e in learning.library():
        mine.setdefault((e["repo"], e["concepts"][0]), []).append(e)
    for c in concepts:
        del c["facts"]["cases_failed_repeatedly"]
        c["exercises"] = mine.get((c["repo"], c["concept"]), [])
    for a in history:
        del a["failed_cases"]
    return {"concepts": concepts, "history": history}


def topics(body):
    """The library by topic. Summaries and source notes describe the mechanism, so only names are shown."""
    found = learning.coverage()
    for r in found:
        r["prompt"] = agent.prompt(agent.EXTEND, repo=r["repo"])
        for t in r["topics"]:
            t["concepts"] = [{k: c[k] for k in ("id", "name", "idea", "prerequisites", "no_exercise", "exercises", "also_in") if k in c} for c in t["concepts"]]
    return found


ID = r"/api/exercises/([a-z0-9-]+)"
ROUTES = [
    ("GET", r"/api/exercises", lambda b: learning.library()),
    ("GET", ID, lambda i, b: public_exercise(store.exercise(i))),
    ("GET", ID + "/attempts", past_attempts),
    ("POST", ID + "/run", lambda i, b: attempt(i, b, "run")),
    ("POST", ID + "/submit", lambda i, b: attempt(i, b, "submit")),
    ("POST", ID + "/hint", hint),
    ("POST", ID + "/solution", solution),
    ("GET", r"/api/progress", progress),
    ("GET", r"/api/topics", topics),
    ("GET", r"/api/next", lambda b: learning.next_up()),
    ("GET", r"/api/session", lambda b: session_view()),
    ("POST", r"/api/session", new_session),
    ("POST", r"/api/session/cancel", cancel_session),
    # The full report names hidden cases and quotes the reference, so the browser gets only the outcome.
    ("POST", r"/api/inbox", lambda b: [{k: r[k] for k in ("file", "published", "errors") if k in r} for r in exercises.import_inbox()]),
    ("GET", r"/api/repos", lambda b: [{k: r.get(k) for k in ("name", "path", "head", "problem", "commits_since_analysis")}
                                      | {"concepts": len((r["concept_map"] or {}).get("concepts", []))} for r in store.repos()]),
    ("POST", r"/api/repos", lambda b: {"connected": store.add_repo(str(b.get("path", "")))}),
]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, status, body, content_type="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def trusted(self):
        """Other websites must not drive this server: refuse foreign Host (DNS rebinding) and Origin (CSRF)."""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or origin in {f"http://{h}" for h in hosts})

    def do_GET(self):
        self.dispatch("GET", {})

    def do_POST(self):
        self.close_connection = True  # a refused body is never read, so do not reuse the connection
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.reply(415, {"error": "Send application/json"})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= MAX_BODY:
                return self.reply(413, {"error": "Request too large"})
            body = json.loads(self.rfile.read(size) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self.reply(400, {"error": "Invalid JSON"})
        self.dispatch("POST", body)

    def dispatch(self, method, body):
        if not self.trusted():
            return self.reply(403, {"error": "Forbidden"})
        path = self.path.split("?")[0]
        try:
            for verb, pattern, fn in ROUTES:
                match = re.fullmatch(pattern, path)
                if verb == method and match:
                    return self.reply(200, fn(*match.groups(), body))
            if method == "GET":
                return self.static(path)
            self.reply(404, {"error": "Not found"})
        except store.UserError as e:
            self.reply(400, {"error": str(e)})
        except sandbox.SandboxError as e:
            self.reply(503, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass  # the browser went away; the attempt is already stored
        except Exception as e:
            print(f"{method} {path}: {type(e).__name__}: {e}", file=sys.stderr)
            self.reply(500, {"error": f"Internal error: {type(e).__name__}"})

    def static(self, path):
        if path == "/":
            path = "/static/index.html"
        for prefix, root in STATIC.items():
            if path.startswith(prefix):
                target = (root / path[len(prefix):]).resolve()
                if target.is_file() and target.is_relative_to(root.resolve()):
                    return self.reply(200, target.read_bytes(), mimetypes.guess_type(target.name)[0] or "application/octet-stream")
        self.reply(404, {"error": "Not found"})


def serve(port):
    if not (NODE / "monaco-editor").exists():
        raise store.UserError("Browser assets are missing. Run: make setup")
    store.recover()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=server.shutdown).start())
    print(f"CodeProbe is running at http://localhost:{server.server_address[1]}  (data: {store.home()})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        agent.stop_all()
        server.server_close()
