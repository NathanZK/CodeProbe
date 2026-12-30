"""Persistence: exercises as JSON files, everything that happened as rows in SQLite."""
import fcntl
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
import urllib.parse
from contextlib import contextmanager
from pathlib import Path

DAY = 86_400
CODE = re.compile(r"\.(c|cc|cpp|cs|ex|go|java|jsx?|cjs|mjs|kts?|php|py|rb|rs|scala|sql|swift|tsx?|vue)$")
TEST = re.compile(r"(^|/)(tests?|__tests__|specs?|e2e|fixtures?)/|(^|/)test_|[._-](test|spec)s?\.|Tests?\.\w+$")

TABLES = """
CREATE TABLE IF NOT EXISTS repos (name TEXT PRIMARY KEY, path TEXT NOT NULL, added REAL NOT NULL, concepts TEXT);
CREATE TABLE IF NOT EXISTS attempts (
  id INTEGER PRIMARY KEY, exercise_id TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('run', 'submit')),
  code TEXT NOT NULL, status TEXT NOT NULL, result TEXT, elapsed_s INTEGER, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS attempts_by_exercise ON attempts (exercise_id, created);
CREATE TABLE IF NOT EXISTS help (exercise_id TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('hint', 'solution')), n INTEGER, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY, created REAL NOT NULL, status TEXT NOT NULL, detail TEXT, exercise_id TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS mutation (exercise_id TEXT PRIMARY KEY, rejected INTEGER NOT NULL, total INTEGER NOT NULL);
"""


class UserError(Exception):
    """A problem the caller can fix; shown as is."""


def home():
    return Path(os.environ.get("CODEPROBE_HOME") or Path.home() / ".codeprobe")


@contextmanager
def db():
    home().mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(home() / "history.db", timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(TABLES)
    try:
        with con:
            yield con
    finally:
        con.close()


held = threading.local()


@contextmanager
def locked():
    """One at a time, also among processes, for whoever reads something, changes it and writes it back. May be nested."""
    if getattr(held, "yes", False):
        yield
        return
    home().mkdir(parents=True, exist_ok=True)
    with open(home() / ".lock", "w") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        held.yes = True
        try:
            yield
        finally:
            held.yes = False


def write_atomic(path, text, times=None):
    data = text.encode()  # first, so that text that cannot be written leaves no file behind
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_bytes(data)
    if times:
        os.utime(tmp, ns=times)
    tmp.replace(path)


# --- repositories ---------------------------------------------------------------------------

def git(path, *args):
    done = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, errors="replace")
    if done.returncode:
        raise UserError(f"git {args[0]} failed in {path}: {done.stderr.strip()}")
    return done.stdout


def add_repo(path):
    if not path.strip():
        raise UserError("Give the path of a local git repository")
    root = Path(git(Path(path).expanduser().resolve(), "rev-parse", "--show-toplevel").strip())
    git(root, "rev-parse", "HEAD")  # provenance needs at least one commit
    with db() as con:
        row = con.execute("SELECT path FROM repos WHERE name = ?", (root.name,)).fetchone()
        if row and row["path"] != str(root):
            raise UserError(f"A different source named {root.name} is already connected: {row['path'] or 'a book, article or topic'}")
        con.execute("INSERT OR IGNORE INTO repos (name, path, added) VALUES (?, ?, ?)", (root.name, str(root), time.time()))
    return root.name


def repos():
    """Connected repositories, and the books, articles and topics whose concept map was saved. Only a repository has a path."""
    with db() as con:
        rows = con.execute("SELECT * FROM repos ORDER BY added").fetchall()
    found = []
    for row in rows:
        repo = {"name": row["name"], "path": row["path"], "concept_map": json.loads(row["concepts"]) if row["concepts"] else None}
        repo["kind"] = (repo["concept_map"] or {}).get("kind", "repository")
        if not row["path"]:  # git would take an empty path for the current folder
            found.append(repo)
            continue
        try:
            repo["head"] = git(row["path"], "rev-parse", "HEAD").strip()
            if repo["concept_map"]:
                behind = git(row["path"], "rev-list", "--count", f"{repo['concept_map']['commit']}..HEAD")
                repo["commits_since_analysis"] = int(behind)
        except (UserError, OSError) as e:
            repo["problem"] = str(e)
        found.append(repo)
    return found


def repo(name):
    found = next((r for r in repos() if r["name"] == name), None)
    if not found:
        raise UserError(f"Repository {name!r} is not connected. Run: codeprobe repo <path>")
    return found


def commits(name, path=None, show=None):
    """The history of a repository: the newest 400 commits, of one file if `path` is given, or one commit with its diff."""
    root = repo(name)["path"]
    if not root:
        raise UserError(f"{name} is not a repository, so it has no commits")
    if show:
        if not re.fullmatch("[0-9a-f]{4,40}", show):  # also keeps options such as --output away from git
            raise UserError("show takes the hash of a commit")
        return git(root, "show", "--no-ext-diff", "--no-textconv", "--stat", "--patch", "--format=%H %as%n%B", show)[:60_000]
    return git(root, "log", "-400", "--no-merges", "--format=%h %as %s", "--", *([path] if path else [])).splitlines()


def code_files(root, commit):
    """Source files at a commit, without tests."""
    paths = git(root, "ls-tree", "-r", "--name-only", "-z", commit).split("\0")
    return [p for p in paths if CODE.search(p) and not TEST.search(p)]


def save_concepts(concept_map):
    """A repository is connected before. A book, article or topic exists from its first map on, without a path."""
    with db() as con:
        con.execute("INSERT INTO repos (name, path, added, concepts) VALUES (?, '', ?, ?) ON CONFLICT (name) DO UPDATE SET concepts = excluded.concepts",
                    (concept_map["repo"], time.time(), json.dumps(concept_map)))


def source_text(root, commit, file, symbol):
    """One file at a commit, the line that most likely defines the symbol, and where the file is on GitHub, if the repository came from there."""
    text = git(root, "show", f"{commit}:{file}")[:300_000]
    lines, name = text.splitlines(), re.escape(symbol)
    defines = re.compile(rf"\b(def|class|fun|func|function|interface|object|type|const|let|val|var|enum|TABLE|INDEX)\b[^=(]*(?<!\w){name}(?!\w)")
    mentions = re.compile(rf"(?<!\w){name}(?!\w)")
    line = next((i for pattern in (defines, mentions) for i, row in enumerate(lines, 1) if pattern.search(row)), 1)
    return {"text": text, "line": line, "url": github(root, f"blob/{commit}/{file}#L{line}")}


def github(root, rest):
    try:
        found = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(\.git)?$", git(root, "remote", "get-url", "origin").strip())
    except UserError:
        return None
    return f"https://github.com/{found[1]}/{urllib.parse.quote(rest, safe='/#')}" if found else None


# --- exercises ------------------------------------------------------------------------------

def exercise_path(exercise_id):
    if not exercise_id.replace("-", "").isalnum():
        raise UserError("Invalid exercise id")
    return home() / "exercises" / f"{exercise_id}.json"


def exercise(exercise_id):
    try:
        return json.loads(exercise_path(exercise_id).read_text())
    except FileNotFoundError:
        raise UserError(f"No published exercise {exercise_id!r}") from None


def exercises():
    return [json.loads(p.read_text()) for p in sorted((home() / "exercises").glob("[!.]*.json"), key=lambda p: p.stat().st_mtime)]


def save_mutation(exercise_id, rejected, total):
    with db() as con:
        con.execute("INSERT OR REPLACE INTO mutation VALUES (?, ?, ?)", (exercise_id, rejected, total))


def mutation_scores():
    with db() as con:
        return {r["exercise_id"]: [r["rejected"], r["total"]] for r in con.execute("SELECT * FROM mutation")}


# --- attempts -------------------------------------------------------------------------------

def start_attempt(exercise_id, kind, code, elapsed_s):
    with db() as con:
        return con.execute(
            "INSERT INTO attempts (exercise_id, kind, code, status, elapsed_s, created) VALUES (?, ?, ?, 'running', ?, ?)",
            (exercise_id, kind, code, elapsed_s, time.time())).lastrowid


def finish_attempt(attempt_id, result):
    with db() as con:
        con.execute("UPDATE attempts SET status = ?, result = ? WHERE id = ?", (result["status"], json.dumps(result), attempt_id))


def recover():
    """Called at startup: whatever was in flight when the app stopped did not finish."""
    with db() as con:
        con.execute("UPDATE attempts SET status = 'interrupted' WHERE status = 'running'")
        con.execute("UPDATE sessions SET status = 'failed', detail = 'The app stopped while the agent was working.' WHERE status = 'running'")


def attempts(exercise_id=None, kind=None, limit=200):
    sql, args = "SELECT * FROM attempts WHERE 1", []
    if exercise_id:
        sql, args = sql + " AND exercise_id = ?", [*args, exercise_id]
    if kind:
        sql, args = sql + " AND kind = ?", [*args, kind]
    with db() as con:
        rows = con.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
    return [{**dict(r), "result": json.loads(r["result"]) if r["result"] else None} for r in rows]


def add_help(exercise_id, kind, n=None):
    with db() as con:
        con.execute("INSERT INTO help VALUES (?, ?, ?, ?)", (exercise_id, kind, n, time.time()))


def help_used(exercise_id=None):
    with db() as con:
        rows = con.execute("SELECT * FROM help WHERE ?1 IS NULL OR exercise_id = ?1 ORDER BY at", (exercise_id,)).fetchall()
    return [dict(r) for r in rows]


# --- practice sessions ----------------------------------------------------------------------

def session():
    """The latest request for an exercise, or None."""
    with db() as con:
        row = con.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def open_session(exercise_id=None):
    """Ask for an exercise. With an id, for a harder version of that one; the answer then replaces the id."""
    current = session()
    if current and current["status"] in ("waiting", "running"):
        return current
    with db() as con:
        con.execute("INSERT INTO sessions (created, status, exercise_id) VALUES (?, 'waiting', ?)", (time.time(), exercise_id))
    return session()


def update_session(session_id, status, detail=None):
    """Only an unanswered session changes state, so a late agent exit cannot undo an answer."""
    with db() as con:
        con.execute("UPDATE sessions SET status = ?, detail = ? WHERE id = ? AND status IN ('waiting', 'running')", (status, detail, session_id))


def answer_session(exercise_id, reason):
    """Point the open session, if there is one, at the exercise to practise. A request for a harder version takes nothing else."""
    ex = exercise(exercise_id)
    with db() as con:
        return con.execute("UPDATE sessions SET status = 'ready', exercise_id = ?, reason = ?, detail = NULL WHERE status IN ('waiting', 'running') "
                           "AND (exercise_id IS NULL OR exercise_id = ?)", (exercise_id, reason, ex["variant_of"] if ex.get("harder") else None)).rowcount > 0


@locked()
def annotate(exercise_id, notes):
    """Add what is said about an exercise and is not part of the problem. It belongs to the exercise, so it travels with it."""
    ex, path = exercise(exercise_id), exercise_path(exercise_id)
    published = path.stat()
    write_atomic(path, json.dumps({**ex, **notes}, indent=2, ensure_ascii=False),
                 times=(published.st_atime_ns, published.st_mtime_ns))  # the library is in the order of publishing


def save_no_harder(exercise_id, reason):
    """Tells whether it also answered an open request."""
    annotate(exercise_id, {"no_harder": reason})
    with db() as con:
        return con.execute("UPDATE sessions SET status = 'none', reason = ?, detail = NULL WHERE status IN ('waiting', 'running') AND exercise_id = ?",
                           (reason, exercise_id)).rowcount > 0
