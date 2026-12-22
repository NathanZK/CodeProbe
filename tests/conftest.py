"""Real components throughout: real sandbox, real SQLite, real git repository, real HTTP."""
import copy
import subprocess

import pytest

from codeprobe import exercises, store

KOTLIN = """class LeaseTable {
    fun claimNext(now: Long): Lease? = rows.firstOrNull { it.visibleAt <= now }
    fun saveIfVersion(id: String, expected: Int, value: String): Boolean = TODO()
}
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEPROBE_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


@pytest.fixture
def repo(home, tmp_path):
    """A connected Kotlin repository with a concept map."""
    path = tmp_path / "demo"
    path.mkdir()
    (path / "Lease.kt").write_text(KOTLIN)
    git = ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-qm", "init"], check=True)
    store.add_repo(str(path))
    sha = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    source = [{"file": "Lease.kt", "symbol": "claimNext"}]
    summary = "A lease is free again once its time is over."
    exercises.save_concepts({"repo": "demo", "commit": sha, "concepts": [
        {"id": "lease-expiry", "name": "Lease expiry", "summary": summary, "importance": 2, "prerequisites": [], "sources": source},
        {"id": "stale-write", "name": "Stale write", "summary": summary, "importance": 3, "prerequisites": ["lease-expiry"],
         "sources": [{"file": "Lease.kt", "symbol": "saveIfVersion"}]},
    ]})
    return {"name": "demo", "commit": sha, "path": path}


LEASE = {
    "schema_version": 1, "id": "lease-is-free", "title": "Is the Lease Free?", "difficulty": "easy", "concepts": ["lease-expiry"],
    "learning_objectives": ["Treat the expiry instant consistently"], "statement": "Decide whether a job's lease is free. " * 10, "constraints": ["0 <= now"],
    "entry": {"kind": "function", "name": "is_free"}, "starter_code": "def is_free(leased_until, now):\n    ...\n",
    "hints": ["What does a missing lease mean?", "Who owns the job at the exact second of expiry?"],
    "tests": {
        "public": [{"name": "no lease", "args": [None, 5], "expect": True}, {"name": "active lease", "args": [10, 5], "expect": False}],
        "hidden": [
            {"name": "the exact expiry instant", "args": [10, 10], "expect": True, "edge": True, "feedback": "The boundary instant is wrong."},
            {"name": "long expired", "args": [10, 99], "expect": True}, {"name": "one second before expiry", "args": [10, 9], "expect": False, "edge": True},
            {"name": "lease that ends at zero", "args": [0, 0], "expect": True, "edge": True}, {"name": "no lease at time zero", "args": [None, 0], "expect": True}]},
    "reference_solution": """def is_free(leased_until, now):
    free = True
    has_lease = leased_until is not None
    if has_lease:
        expires = leased_until
        remaining = expires - now
        held = remaining > 0
        if held:
            free = False
    answer = free
    return answer
""",
    "explanation": "The lease is over at the expiry instant. " * 5,
    "wrong_solutions": [
        {"why": "Treats the expiry instant as still leased", "code": "def is_free(u, now):\n    return u is None or u < now\n"},
        {"why": "Releases the lease one second late", "code": "def is_free(u, now):\n    return not u or u <= now - 1\n"}],
    "provenance": {"abstraction": "Keeps the expiry comparison; the row lock and the table are gone."},
}


@pytest.fixture
def lease(repo):
    ex = copy.deepcopy(LEASE)
    ex["provenance"] |= {"repo": repo["name"], "commit": repo["commit"], "sources": [{"file": "Lease.kt", "symbol": "claimNext", "note": "Free at the expiry instant"}]}
    return ex


SUPPORT = '''
from codeprobe import checkpoint

class Stale(Exception):
    pass

class Store:
    """compare_and_set is atomic; read and write are separate trips to the database."""
    def __init__(self, value):
        self.value, self.version = value, 0
    async def read(self):
        await checkpoint("read")
        return self.value, self.version
    async def write(self, value):
        await checkpoint("write")
        self.value, self.version = value, self.version + 1
    async def compare_and_set(self, value, version):
        await checkpoint("cas")
        if self.version != version:
            raise Stale()
        self.value, self.version = value, version + 1
    def peek(self):
        return self.value
'''
ADD_RIGHT = '''
from support import Stale
async def add(store, n):
    while True:
        value, version = await store.read()
        try:
            await store.compare_and_set(value + n, version)
            return None
        except Stale:
            pass
'''
ADD_LOST_UPDATE = "async def add(store, n):\n    value, _ = await store.read()\n    await store.write(value + n)\n"
ADD_IGNORES_N = "async def add(store, n):\n    value, v = await store.read()\n    await store.compare_and_set(value + 1, v)\n"


@pytest.fixture
def counter(lease):
    """A concurrent exercise: lost updates through two separate callers."""
    def alone(name, n, **more):
        return {"name": name, "steps": [{"call": "add", "args": [{"$new": "Store", "args": [1], "$as": "db"}, n]}, {"on": "db", "call": "peek", "expect": 1 + n}], **more}

    def race(name, *amounts):
        calls = {f"t{i}": {"call": "add", "args": [{"$ref": "db"}, n]} for i, n in enumerate(amounts)}
        first = {"call": "add", "args": [{"$new": "Store", "args": [0], "$as": "db"}, 0]}
        return {"name": name, "steps": [first, {"race": calls, "expect_any": [dict.fromkeys(calls)]}, {"on": "db", "call": "peek", "expect": sum(amounts)}]}

    return lease | {
        "id": "shared-counter", "concurrent": True, "support_code": SUPPORT, "entry": {"kind": "function", "name": "add"}, "concepts": ["stale-write"],
        "starter_code": "async def add(store, n):\n    ...\n", "reference_solution": ADD_RIGHT,
        "wrong_solutions": [{"why": "Read then write loses updates", "code": ADD_LOST_UPDATE}, {"why": "Ignores the amount to add", "code": ADD_IGNORES_N}],
        "tests": {"public": [alone("adds once", 1), race("two at once", 1, 1)],
                  "hidden": [alone("adds five", 5), alone("adds zero", 0, edge=True), alone("adds a negative", -4), race("two different amounts", 2, 5), race("three at once", 1, 2, 3)]},
    }


@pytest.fixture
def small_ok(monkeypatch):
    """Lets a test use an exercise below the size limit, which has its own test."""
    monkeypatch.setattr(exercises, "MIN_STATEMENTS", 0)
