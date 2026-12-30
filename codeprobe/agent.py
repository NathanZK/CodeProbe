"""Starts the user's chosen coding agent for a session. Knows nothing about any particular agent:
agent.json holds a command line. {prompt} becomes PROMPT, {python} this interpreter, and a {repos} argument all repository paths."""
import json
import os
import signal
import subprocess
import sys
import threading

from . import store

TIMEOUT_S = 30 * 60
PROMPT = (
    "The user asked for a practice session in CodeProbe and did not name a topic; choosing well is your job. "
    "First read the CodeProbe guide (`{cli} guide`, or the get_guide tool) and follow it: "
    "get the brief, analyse repositories that need it, pick what the evidence suggests, and then either assign an existing exercise "
    "or write and publish a new one. That is done when the publish or assign result says answered_session is true. "
    "After publishing a new one, finish it: decide whether the problem can go further, as the guide says. "
    "Never modify the user's repositories. Put working files in the current directory."
)
EXTEND = (
    "Extend the CodeProbe exercise library of the repository {repo}. First read the CodeProbe guide (`{cli} guide`, or the get_guide tool) "
    "and follow its section 'Extending a library'. Work through topics that are unexplored or have concepts without an exercise. "
    "For each new one, settle whether the problem goes further, as the guide says. "
    "Publish only exercises that teach something the library does not have yet; stop when you find no more, and say what you left out. "
    "Never modify the user's repositories. Put working files in the current directory."
)
STUDY = (
    "Research this for CodeProbe and turn it into exercises: {subject}\n"
    "It is a book, an article or only the name of a topic. First read the CodeProbe guide (`{cli} guide`, or the get_guide tool) "
    "and follow its section 'Books, articles and topics'. Open the sources themselves; a name or a summary is not knowledge. "
    "Save a concept map with every reference you opened, then write, validate and publish exercises for the concepts that make a good problem, "
    "and settle for each whether it goes further. A few good ones are enough; say what you left out. Put working files in the current directory."
)
HARDER = (
    "The user asks for a harder version of the CodeProbe exercise {exercise}. First read the CodeProbe guide "
    "(`{cli} guide`, or the get_guide tool) and follow its section 'A harder version'. If one change to its world makes a problem worth solving, write and publish it. "
    'If not, do not force one: run `{cli} no-harder {exercise} --reason "..."`, or call no_harder_version. '
    "You are done when a result says answered_session is true. Never modify the user's repositories. Put working files in the current directory."
)
_running = {}


def prompt(text=PROMPT, **values):
    return text.format(cli=f"{sys.executable} -m codeprobe", **values)


def session_prompt(session):
    asked = session and session["status"] in ("waiting", "running") and session["exercise_id"]
    return prompt(HARDER, exercise=asked) if asked else prompt()


def config():
    try:
        return json.loads((store.home() / "agent.json").read_text())
    except FileNotFoundError:
        return None


def start(session):
    """Run the agent in the background. Without a configured agent the session waits for one to connect."""
    cfg = config()
    if not cfg:
        return
    session_id = session["id"]
    work = store.home() / "work" / str(session_id)
    work.mkdir(parents=True, exist_ok=True)
    paths = [r["path"] for r in store.repos() if r["path"]]
    command = [part for a in cfg["command"] for part in
               (paths if a == "{repos}" else [a.replace("{prompt}", session_prompt(session)).replace("{python}", sys.executable)])]
    log = open(work / "agent.log", "wb")
    try:
        proc = subprocess.Popen(command, cwd=work, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    except OSError as e:
        log.close()
        store.update_session(session_id, "failed", f"Could not start {cfg['name']}: {e}")
        return
    store.update_session(session_id, "running", cfg["name"])
    _running[session_id] = proc

    def wait():
        try:
            code = proc.wait(TIMEOUT_S)
            problem = f"{cfg['name']} exited with code {code}" if code else f"{cfg['name']} finished without publishing an exercise"
        except subprocess.TimeoutExpired:
            stop(session_id)
            problem = f"{cfg['name']} took longer than {TIMEOUT_S // 60} minutes and was stopped"
        log.close()
        _running.pop(session_id, None)
        tail = (work / "agent.log").read_text(errors="replace")[-1500:]
        store.update_session(session_id, "failed", f"{problem}.\n\n{tail}")  # no effect if it was answered

    threading.Thread(target=wait, daemon=True).start()


def stop(session_id):
    proc = _running.get(session_id)
    if proc and proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def stop_all():
    for session_id in list(_running):
        stop(session_id)
