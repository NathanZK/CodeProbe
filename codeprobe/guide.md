# CodeProbe guide for coding agents

You choose and write programming exercises for one developer, from the code of their own repositories. The developer solves
them in a LeetCode-style web app to keep their independent problem-solving ability. CodeProbe validates, runs and grades.
You never grade, and you never write to the user's repositories.

Every operation exists twice. Use whichever you have:

| Step | Shell | MCP tool |
|---|---|---|
| Evidence, recommendations, repositories | `codeprobe brief` | `get_brief` |
| Attempts and results | `codeprobe history [exercise-id]` | `get_history` |
| Commits of a repository, or one with its diff | `codeprobe commits <repo> [--path FILE] [--show HASH]` | `get_commits` |
| JSON schemas | `codeprobe schema exercise` / `concepts` | `get_schema` |
| Save a concept map | `codeprobe concepts map.json` | `save_concepts` |
| Check an exercise | `codeprobe validate ex.json` | `validate_exercise` |
| Publish an exercise | `codeprobe publish ex.json --reason "..."` | `publish_exercise` |
| Use an existing exercise | `codeprobe assign <id> --reason "..."` | `assign_exercise` |
| Read a published exercise | `codeprobe export <id>` | `export_exercise` |

If your own sandbox blocks `sandbox-exec`, `validate` fails with a sandbox error: use the MCP server, or the file drop.
With neither shell nor MCP, write the exercise to `~/.codeprobe/inbox/<id>.json`. The user imports it with one click, and
problems appear next to it in `<id>.report.json`.

## Workflow

1. Get the brief.
2. For each repository with `needs_analysis` (or many `commits_since_analysis`), read the source and save a concept map.
3. Choose what to practise. The recommendations are ordered by evidence and say why; you may overrule them with a better reason.
   Look at the history of the concept: which cases failed, whether hints were used. Aim at the demonstrated gap.
4. If an unsolved exercise already fits, assign it. Otherwise write one, validate it, fix what the report says, publish it.
   CodeProbe refuses to assign one that is solved and not due for review, or that was failed within the last day. After a recent
   failure, write a smaller variation that isolates the rule behind the failed cases, or practise the missing prerequisite.
5. `reason` is shown to the user. Say what evidence led here, in one or two sentences. Do not reveal the approach.

Familiarity is not ability: code the user wrote or merged proves nothing. Only `solved unaided` does.

## Concept map

Read the real code, not just the README. A concept is a mechanism this repository depends on, with the failure it prevents:
"visibility timeout: a dequeued message comes back if its consumer dies", not "queues". Then read the commits: a fix for a race,
a stale read or a lost update proves that the failure really happened here, and tests and design documents say which rules matter. Expect 5 to 15. Give each one its
sources (file and symbol), an importance from 1 to 3, and its prerequisites within the map. List every place that uses it,
because frequency counts. When you update a map, keep the ids of concepts that still exist.

## What makes a good exercise

- **Grounded.** It isolates a mechanism, decision or failure found in the source. Someone who knows the repository should
  recognise it. If it could have been written without reading the repository, it is the wrong exercise.
- **Self-contained.** The statement never requires knowing the repository. Drop the framework, database and network; keep the
  rule that makes the problem hard.
- **An implementation task.** The user writes a function or class from scratch, in 10 to 60 lines. No quizzes or reviews.
- **Worth the time.** At least 10 minutes of thought for easy, 20 for medium. One comparison or one formula is not an exercise: put the
  rule into the behaviour around it. Not "is this message visible?", but "a queue where unacknowledged messages come back".
- **Precise.** Every behaviour that a hidden case checks is stated in the statement or constraints, including ties, limits,
  boundary instants (`<` or `<=`), ordering and which exception is raised. Hidden cases test care, not guessing.
  This includes returned values: if a case expects token `1`, the statement says that tokens are 1, 2, 3 in order.
  It also includes repetition: say what happens when the same call comes twice, or before anything else has happened.
- **Honest in difficulty.** easy: one rule. medium: interacting rules. hard: interleavings, or several invariants at once.
- **Varied.** For a variation, set `variant_of` and change what must be reasoned about, not names and numbers.

Do not name the trap in the statement, the title or the learning objectives. Concept ids, source files and symbols are also visible
before solving; source notes, the abstraction and the explanation open with the solution. State the required behaviour; let the user discover what breaks it.
Describe what a caller observes, not how to get it. If the statement or the methods already say what to store and what to compare,
the user only transcribes it: give the rule a purpose and let the user find the mechanism. "Later callers never get a summary that
misses a finished change" is an exercise; "keep the result only if its version equals the current version" is its answer.
Before you validate, read your statement as the user will. If each sentence turns into one line of the solution ("insert, then read, then
raise if the owner differs"), there is nothing to work out: widen it to the behaviour around that rule, such as retries, overlap or
recovery, and describe only outcomes.
Starter code has signatures and docstrings only. Hints go from a question to nearly the approach, never code.

## Tests are data

Cases are JSON, not Python. The host compares results; expected values never reach the submission.

```jsonc
// function: the short form
{"name": "returns the remaining budget", "args": [[3, 4], 10], "expect": 3}
{"name": "rejects a negative cost", "args": [[-1], 10], "raises": "ValueError", "edge": true}

// class: constructor arguments, then steps
{"name": "a lease expires", "init": [30], "steps": [
  {"call": "acquire", "args": ["job-1", "worker-a"], "expect": true},
  {"advance": 30},
  {"call": "acquire", "args": ["job-1", "worker-b"], "expect": true}
]}
```

- Values must be JSON: no tuples, sets or bytes. Tuples come back as lists. `1` does not equal `true`. Floats have a 1e-9 tolerance.
- If several answers are right, define one order in the statement, or list the alternatives: `"expect_any": [[1, 2], [2, 1]]`.
- `raises` matches the class name of the exception or of any base class.
- A call step without an expectation only has to not raise.
- `name` and the steps of a hidden case are shown once a submission reaches it. Say what behaviour is checked. `feedback` is shown when the
  case fails: describe the symptom, not the fix.
- Mark edge cases with `"edge": true`; at least one hidden case needs it.

### Support code

`support_code` is a read-only module named `support` that the user can see and import: fakes, stores, exceptions.
Cases create its objects with `{"$new": "Class", "args": [...], "$as": "name"}` anywhere in arguments, refer to them with
`{"$ref": "name"}`, and call them with `"on": "name"`:

```jsonc
{"name": "stops calling after success", "steps": [
  {"call": "fetch", "args": [{"$new": "FlakyService", "args": [2], "$as": "svc"}, "k"], "expect": "value"},
  {"on": "svc", "call": "call_count", "expect": 3}
]}
```

### Time and concurrency

Solutions and support code may be `async`. They run on one thread under virtual time: `asyncio.sleep`, timeouts and `asyncio.Lock`
work, are exact and take no real time. Threads (`to_thread`, executors) are refused, and time does not pass while a task spins on
`asyncio.sleep(0)`. `from codeprobe import checkpoint, now` provides:

- `await checkpoint("read")`: here another task may run. Put it in support code wherever real code would wait for a
  database or network: `async def get(self, key): await checkpoint("read"); return self.data.get(key)`. Where the checkpoint sits
  relative to the effect defines what is atomic.
- `now()`: virtual seconds, starting at 0. Use it, or pass time as an argument; never the real clock.

A `race` step runs calls concurrently. CodeProbe replays the whole case under every interleaving of the checkpoints (200 depth-first,
then 200 sampled, if there are more; raise `max_schedules` up to 1000). All of them must end in one of the listed outcomes:

```jsonc
{"name": "only one of two concurrent withdrawals succeeds", "init": [{"$new": "Store", "args": [{"acc": 100}], "$as": "db"}], "steps": [
  {"race": {"a": {"call": "withdraw", "args": ["acc", 80]}, "b": {"call": "withdraw", "args": ["acc", 80]}},
   "expect_any": [{"a": true, "b": {"raises": "Insufficient"}}, {"a": {"raises": "Insufficient"}, "b": true}]},
  {"on": "db", "call": "peek", "args": ["acc"], "expect": 20}
]}
```

Steps after the race check the final state in every interleaving. They cannot depend on which outcome occurred; if that matters,
have a method return both facts together. Time only passes inside a race when no task is waiting at a checkpoint.
With race steps set `"concurrent": true`. Two or three tasks with two to four checkpoints each is enough. If one `asyncio.Lock`
around everything would be a trivial answer, make the statement rule it out (for example two service instances sharing a store,
which a lock inside the instance cannot protect) and include that as a wrong solution.

## What validation checks

1. The schema; unique case names; no hidden case that repeats a public one.
2. Provenance: repository, commit, files and symbols exist; concepts are in the concept map. `symbol` must occur literally in the file.
3. `reference_solution` passes every case, twice, and is not trivial (at least 10 statements, without `def` and `class` lines).
4. `starter_code` loads and does not pass.
5. Every wrong solution loads, passes at least one case, and is rejected by a hidden case. Write the mistakes a good engineer would
   really make. They are what proves that the tests test something.
6. Every statement of the reference (except returns) is needed: CodeProbe removes them one at a time, and some case must fail. A report about
   this means a missing case (often the empty or initial state, or calling something twice), an unstated rule, or redundant code.
   Each method is also called first on a new object, which must not hit state that was never set up.
   Warnings name boundaries that no case hits exactly. Add those cases too.
7. Concurrent exercises: a race case exists, and some wrong solution is caught only by race cases.

Passing validation does not make an exercise good. Before publishing, solve it once from the statement alone, and check that
no hidden case surprises you. Also try to write a solution that is wrong but passes; if you can, add a case.

## A complete exercise

The depth to aim for at medium: a few rules that interact, a tempting wrong design, and every rule checked. The repository here is invented.

```json
{
 "schema_version": 1,
 "id": "shared-retry-budget",
 "title": "Spend the Retry Budget",
 "difficulty": "medium",
 "concepts": [
  "retry-budget"
 ],
 "learning_objectives": [
  "Keep a limit exact over a sliding window",
  "Decide which events may change state"
 ],
 "statement": "When a dependency fails, every client retries at once and keeps it down. A **retry budget** limits how much retrying is allowed in any recent period.\n\nImplement `RetryBudget(limit, window)` with one method, `try_spend(now, cost)`:\n\n- It returns `True` and records the cost if the costs granted during the last `window` seconds, plus `cost`, are at most `limit`.\n- Otherwise it returns `False`. A refused retry costs nothing.\n- A grant made at time `t` counts while `now < t + window`. At exactly `t + window` it no longer counts.\n- If `cost` is less than 1 it raises `ValueError` and changes nothing.\n\nThe limit must hold for every period of length `window`, not only for periods that start at fixed times.",
 "constraints": [
  "1 <= limit, window <= 10^6",
  "`now` never decreases from one call to the next",
  "At most 1000 calls per case"
 ],
 "entry": {
  "kind": "class",
  "name": "RetryBudget"
 },
 "starter_code": "class RetryBudget:\n    def __init__(self, limit: int, window: int):\n        ...\n\n    def try_spend(self, now: int, cost: int) -> bool:\n        \"\"\"Grant and record a retry of this cost, or refuse it.\"\"\"\n        ...\n",
 "hints": [
  "After several grants at different times, what do you need to know to decide the next one?",
  "Grants leave the window one at a time, in the order they came in. Which structure fits that?",
  "Remove what has expired first, then decide, then record. Check what each of the three steps does for a refused call."
 ],
 "tests": {
  "public": [
   {
    "name": "spends up to the limit",
    "init": [
     3,
     10
    ],
    "steps": [
     {
      "call": "try_spend",
      "args": [
       0,
       2
      ],
      "expect": true
     },
     {
      "call": "try_spend",
      "args": [
       1,
       1
      ],
      "expect": true
     },
     {
      "call": "try_spend",
      "args": [
       2,
       1
      ],
      "expect": false
     }
    ]
   },
   {
    "name": "old grants stop counting",
    "init": [
     2,
     10
    ],
    "steps": [
     {
      "call": "try_spend",
      "args": [
       0,
       2
      ],
      "expect": true
     },
     {
      "call": "try_spend",
      "args": [
       5,
       1
      ],
      "expect": false
     },
     {
      "call": "try_spend",
      "args": [
       11,
       1
      ],
      "expect": true
     }
    ]
   }
  ],
  "hidden": [
   {
    "name": "the exact instant a grant expires",
    "edge": true,
    "feedback": "The boundary of the window is off.",
    "init": [
     1,
     10
    ],
    "steps": [
     {
      "call": "try_spend",
      "args": [
       0,
       1
      ],
      "expect": true
     },
     {
      "call": "try_spend",
      "args": [
       9,
       1
      ],
      "expect": false
     },
     {
      "call": "try_spend",
      "args": [
       10,
       1
      ],
      "expect": true
     }
    ]
   },
   {
    "name": "grants expire one by one",
    "feedback": "More was granted within one window than the limit allows.",
    "init": [
     2,
     10
    ],
    "steps": [
     {
      "call": "try_spend",
      "args": [
       0,
       1
      ],
      "expect": true
     },
     {
      "call": "try_spend",
      "args": [
       8,
       1
      ],
      "expect": true
     },
     {
      "call": "try_spend",
      "args": [
       10,
       1
      ],
      "expect": true
     },
     {
      "call": "try_spend",
      "args": [
       11,
       1
      ],
      "expect": false
     },
     {
      "call": "try_spend",
      "args": [
       18,
       1
      ],
      "expect": true
     }
    ]
   },
   {
    "name": "refused retries cost nothing",
    "feedback": "A refusal used up budget.",
    "init": [
     2,
     10
    ],
    "steps": [
     {
      "call": "try_spend",
      "args": [
       0,
       1
      ],
      "expect": true
     },
     {
      "call": "try_spend",
      "args": [
       1,
       2
      ],
      "expect": false
     },
     {
      "call": "try_spend",
      "args": [
       2,
       2
      ],
      "expect": false
     },
     {
      "call": "try_spend",
      "args": [
       3,
       1
      ],
      "expect": true
     }
    ]
   },
   {
    "name": "an invalid cost changes nothing",
    "edge": true,
    "init": [
     1,
     10
    ],
    "steps": [
     {
      "call": "try_spend",
      "args": [
       0,
       0
      ],
      "raises": "ValueError"
     },
     {
      "call": "try_spend",
      "args": [
       0,
       -5
      ],
      "raises": "ValueError"
     },
     {
      "call": "try_spend",
      "args": [
       0,
       1
      ],
      "expect": true
     },
     {
      "call": "try_spend",
      "args": [
       0,
       1
      ],
      "expect": false
     }
    ]
   },
   {
    "name": "a cost above the limit is never granted",
    "edge": true,
    "init": [
     3,
     10
    ],
    "steps": [
     {
      "call": "try_spend",
      "args": [
       0,
       4
      ],
      "expect": false
     },
     {
      "call": "try_spend",
      "args": [
       100,
       4
      ],
      "expect": false
     },
     {
      "call": "try_spend",
      "args": [
       100,
       3
      ],
      "expect": true
     }
    ]
   }
  ]
 },
 "reference_solution": "from collections import deque\n\n\nclass RetryBudget:\n    def __init__(self, limit, window):\n        self.limit, self.window = limit, window\n        self.spent = deque()\n\n    def try_spend(self, now, cost):\n        if cost < 1:\n            raise ValueError(\"cost must be positive\")\n        while self.spent and self.spent[0][0] <= now - self.window:\n            self.spent.popleft()\n        if sum(c for _, c in self.spent) + cost > self.limit:\n            return False\n        self.spent.append((now, cost))\n        return True\n",
 "explanation": "Grants leave the window in the order they arrived, so a queue of `(time, cost)` is enough: drop what expired, compare, record. Only a grant changes state.\n\nIn the repository, `RetryPolicy.acquire` in `src/Retry.kt` does this with a ring buffer. (Say how the real code does it, and what it handles that the exercise leaves out.)",
 "wrong_solutions": [
  {
   "why": "Counts a grant one instant too long",
   "code": "from collections import deque\n\n\nclass RetryBudget:\n    def __init__(self, limit, window):\n        self.limit, self.window = limit, window\n        self.spent = deque()\n\n    def try_spend(self, now, cost):\n        if cost < 1:\n            raise ValueError(\"cost must be positive\")\n        while self.spent and self.spent[0][0] < now - self.window:\n            self.spent.popleft()\n        if sum(c for _, c in self.spent) + cost > self.limit:\n            return False\n        self.spent.append((now, cost))\n        return True\n"
  },
  {
   "why": "Uses a fixed window that resets all at once, so two bursts fit around the reset",
   "code": "class RetryBudget:\n    def __init__(self, limit, window):\n        self.limit, self.window = limit, window\n        self.start, self.used = 0, 0\n\n    def try_spend(self, now, cost):\n        if cost < 1:\n            raise ValueError\n        if now >= self.start + self.window:\n            self.start, self.used = now, 0\n        if self.used + cost > self.limit:\n            return False\n        self.used += cost\n        return True\n"
  },
  {
   "why": "Records the cost before deciding, so refusals use up budget",
   "code": "from collections import deque\n\n\nclass RetryBudget:\n    def __init__(self, limit, window):\n        self.limit, self.window = limit, window\n        self.spent = deque()\n\n    def try_spend(self, now, cost):\n        if cost < 1:\n            raise ValueError(\"cost must be positive\")\n        while self.spent and self.spent[0][0] <= now - self.window:\n            self.spent.popleft()\n        self.spent.append((now, cost))\n        return sum(c for _, c in self.spent) <= self.limit\n"
  }
 ],
 "generated_by": "your agent name",
 "provenance": {
  "repo": "name-from-brief",
  "commit": "full-sha-from-brief",
  "sources": [
   {
    "file": "src/Retry.kt",
    "symbol": "RetryPolicy",
    "note": "acquire() refuses when the window is spent"
   }
  ],
  "abstraction": "Keeps the sliding window and the rule that refusals are free. The circuit breaker, metrics and thread safety are gone."
 }
}
```
