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
| The library by topic, with the concept map | `codeprobe coverage [repo]` | `get_coverage` |
| Save a concept map | `codeprobe concepts map.json` | `save_concepts` |
| Check an exercise | `codeprobe validate ex.json` | `validate_exercise` |
| Publish an exercise | `codeprobe publish ex.json --reason "..."` | `publish_exercise` |
| Use an existing exercise | `codeprobe assign <id> --reason "..."` | `assign_exercise` |
| Settle that no harder version is worth doing | `codeprobe no-harder <id> --reason "..."` | `no_harder_version` |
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
6. A new exercise is finished when it is settled whether it goes further. Publish it first, so the user can start. Then follow *A harder version*, which ends
   with a second exercise or with `no-harder` and a reason. This is part of writing every exercise; do not ask the user about it. An assigned exercise needs nothing.

If the brief's session names an `exercise_id` while it is open, the user wants a harder version of that exercise: follow *A harder version* instead.

Familiarity is not ability: code the user wrote or merged proves nothing. Only `solved unaided` does.

## Concept map

Read the real code, not just the README. A concept is a mechanism this repository depends on, with the failure it prevents:
"visibility timeout: a dequeued message comes back if its consumer dies", not "queues". Then read the commits: a fix for a race,
a stale read or a lost update proves that the failure really happened here, and tests and design documents say which rules matter. Give each one its
sources (file and symbol), an importance from 1 to 3, and its prerequisites within the map. List every place that uses it,
because frequency counts. Name the general `idea` behind it in a few plain words ("One winner", "Doing it once"). The user browses by idea, across
repositories, so reuse a name from `coverage` when one fits. If a concept makes no good exercise, say why in `no_exercise`. When you update a map, start from the one in `coverage` and keep the ids of concepts that still exist.

First list the **topics**: the areas of the repository, grouped by engineering `domain`, with the `paths` they live in. Include the areas you
did not read, with `explored: "no"`; that is how the user and the next agent see what is missing. `coverage` counts the code files under each
topic and lists the code that no topic claims. For one practice session, exploring one or two topics is enough.

There is no target number of concepts. For each topic look at the code, its tests, its constraints and migrations, its comments about past
incidents, and what it does when something fails. For every candidate decide which of these it is:

| Candidate | What to do |
|---|---|
| A different failure, invariant or decision | a new concept |
| The same mechanism in another place or language | another source of the existing concept |
| The same mechanism with a rule that changes the solution | the same concept; later an exercise with `variant_of` and `adds` |
| The same rule with other names or numbers | nothing |

The test: would someone who solved the first one still have to work something out? If not, it is not new.

## Extending a library

When the user asks for more exercises instead of a practice session:

1. Read `coverage`. Work on topics that are not explored, then on concepts without an exercise, most important first.
2. Explore a topic, save the map, then write exercises for it. Validate each one, repair it, publish it, settle whether it goes further, and go on to the next.
   A map you save adds to the saved one; `concepts --replace` also drops what is missing from it.
3. A second exercise on a concept needs `variant_of` and `adds`: the behaviour it requires that the first does not. CodeProbe refuses it otherwise.
4. Skip concepts that make no good exercise, such as a formula, a configuration or a framework feature. Say why in the concept's `no_exercise`.
5. Stop when what is left would repeat what is there. Report what you published, what you dropped and why, and what is still unexplored.

## A harder version

Every exercise is judged once: does its problem go further? A harder version changes **one thing about its world, so that the solution to the original
no longer works** and one must think again. It is a new exercise with its own statement, cases and reference; the original stays as it is.

You judge after publishing the original, when its solution, cases and explanation are final. **Never weaken or cut an original to leave room for a second one**, and
never move a rule out of it. If a rule belongs to the problem, it belongs into the original.

There are two good endings, and no number of either to reach:

- **It goes further.** Write and publish the harder version, steps 1 to 3. `adds` says what changes; begin its `explanation` with why the solution to the original no longer works.
- **It is complete.** Many problems are, at every difficulty. Run `no-harder` with the reason. The user reads it once the solution is open: say what you considered and why
  it would only be more of the same, in two or three sentences. You may name the approach.

`answered_session` is false at this point, because the original has already answered the session.
If a harder version turns out weak while you write it, stop and settle on `no-harder`. The original is already published and loses nothing.
Before you write one, look at the library: if another exercise already asks for the same thing, name that one in the reason instead of writing it again.
Go one step only. Do not judge the harder version again in the same run; somebody can ask for more after trying it.

**1. Collect candidates.** What did the original assume or leave out?

- Its `constraints` and the promises in the statement: "one at a time", "only one program", "no links". What if one of them no longer holds?
- The end of its `explanation` ("still missing for production") and `provenance.abstraction`: what was taken away from the real code?
- The source and its history: what does the real code handle here that the exercise does not?
- What the reference solution relies on, even if nobody said it: that there is only one way to follow, that a step cannot be interrupted, that everything fits into memory.

The harder situation does not have to exist in the repository. `provenance` still names where the mechanism comes from; say in `abstraction` what you added.

**2. Judge each candidate.** Take the original's reference solution and carry it into the new world, honestly.

| What happens | Verdict |
|---|---|
| Its central idea fails, and somebody has to find out why | a harder version |
| One more branch, field or check repairs it, or one more thing to remember in the same search | only longer. Drop it |
| It still works, with bigger numbers or another output | the same exercise. Drop it |
| An old rule has to go, such as "exact" for "fast enough" | a different problem. Perhaps an ordinary new exercise |
| The cases cannot show the difference, or the new rule cannot be stated plainly | drop it |

Think of the other correct designs for the original, too: a change that only defeats the reference is no step for whoever chose another one.
Take the one with the most to work out, not the one with the most rules. An exercise that is harder because it is longer is a worse exercise.

**3. Write it.** Export the original first. Set `variant_of`, `"harder": true` and `adds`.

- `adds` is what the user reads before starting: the change in the world, in one or two sentences. "A task that waits may now go on asking for other files", not "you need a graph search".
- The statement stands alone and repeats the old rules that still hold. State the new rule as openly as the old ones; a surprise in a hidden case is a fault.
- Keep the names and the interface if you can. The app offers the user their own earlier code to start from, and validation runs the original's reference on your cases:
  it must fail, and `earlier_solution.rejected_by` should name the cases about the new situation. If the interface has to change, put the earlier design, adapted to it, among the `wrong_solutions`. Validation then warns that it could not
  compare the two; that is expected.
- Give it a title of its own that names the new situation, without a number. The app adds "Title II" by itself, from `variant_of` and `harder`.
- The main concept can be another one than the original's, if that is what is now hard.
- `difficulty` follows the same definitions as for any exercise, not the distance from the original. Two mediums in a row are fine.

In your last message say in one sentence why the problem goes further, or why it is complete.

## What makes a good exercise

- **Grounded.** It isolates a mechanism, decision or failure found in the source. Someone who knows the repository should
  recognise it. If it could have been written without reading the repository, it is the wrong exercise.
- **Self-contained.** The statement never requires knowing the repository. Drop the framework, database and network; keep the
  rule that makes the problem hard.
- **An implementation task.** The user writes a function or class from scratch, in 10 to 60 lines. No quizzes or reviews.
  Or a debugging task, `"task": "fix"`: the starter is a complete program with one realistic fault. It passes the public cases and fails a hidden one.
  Describe the symptom as a user would report it, never the place or the cause.
- **Worth the time.** At least 10 minutes of thought for easy, 20 for medium. One comparison or one formula is not an exercise: put the
  rule into the behaviour around it. Not "is this message visible?", but "a queue where unacknowledged messages come back".
- **Precise.** Every behaviour that a hidden case checks is stated in the statement or constraints, including ties, limits,
  boundary instants (`<` or `<=`), ordering and which exception is raised. Hidden cases test care, not guessing.
  This includes returned values: if a case expects token `1`, the statement says that tokens are 1, 2, 3 in order.
  It also includes repetition: say what happens when the same call comes twice, or before anything else has happened.
- **Honest in difficulty.** easy: one idea, 10 to 20 minutes. medium: two ideas that interact, or one with an edge that is not obvious, 20 to 40.
  hard: several interacting rules, overlapping calls that can interrupt each other in several places, or an algorithm that is not obvious.
- **On a path.** Give an idea an easy exercise before its hard one. A concept with only a hard exercise is closed to most learners.
- **Varied.** For a variation, set `variant_of` and `adds`, and change what must be reasoned about, not names and numbers.

Do not name the trap in the statement, the title or the learning objectives. Concept ids, source files and symbols are also visible
before solving; source notes, the abstraction and the explanation open with the solution. State the required behaviour; let the user discover what breaks it.
Describe what a caller observes, not how to get it. If the statement or the methods already say what to store and what to compare,
the user only transcribes it: give the rule a purpose and let the user find the mechanism. "Later callers never get a summary that
misses a finished change" is an exercise; "keep the result only if its version equals the current version" is its answer.
Before you validate, read your statement as the user will. If each sentence turns into one line of the solution ("insert, then read, then
raise if the owner differs"), there is nothing to work out: widen it to the behaviour around that rule, such as retries, overlap or
recovery, and describe only outcomes.
If calls overlap or a process can die, say who runs what: how many instances exist, what they share, and what is lost in a crash. Then test exactly
that. Memory in an object that the statement calls one of several processes must not be enough to pass: in at least one race, let one of the calls be the
other process, by calling the shared store directly with `on`. In three of our exercises a lock inside the object passed every case.
Each public case has an `explanation`: which rule makes the result what it is. Do not repeat the result.
Except for a debugging task, starter code has signatures and docstrings only. Hints go from a question to nearly the approach, never code.

## Requirements, cases and mistakes

Write the `requirements` before the cases: every rule a solution must obey, as something a caller can observe. Then:

- each hidden case names the requirements it `covers`;
- each wrong solution names the ones it `breaks`, and a hidden case covering each of them must reject it;
- every requirement needs both. A rule that you cannot break in a plausible way is not a rule of this exercise.

The number of cases says nothing by itself. For each requirement go through this list and add what applies: the normal case; the exact boundary and
both sides of it; empty, missing and zero inputs; the same call twice; calls in another order; a call in every state, also after the end;
failure half-way, then a retry; two keys that must not affect each other; the caller changing a list it passed in or got back; overlapping
calls; inputs that a shortcut gets right by luck, such as sorted ones.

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

1. The schema, format version 2; every requirement is covered and broken; unique case names; no hidden case that repeats a public one.
2. Provenance: repository, commit, files and symbols exist; concepts are in the concept map. `symbol` must occur literally in the file.
3. `reference_solution` passes every case, twice, and is not trivial (at least 10 statements, without `def` and `class` lines).
4. `starter_code` loads and does not pass.
5. Every wrong solution loads, passes at least one case, and is rejected by a hidden case. Write the mistakes a good engineer would
   really make. They are what proves that the tests test something.
6. Every statement of the reference (except `return`, `break` and `continue`) is needed: CodeProbe removes them one at a time, and some case must fail. A report about
   this means a missing case (often the empty or initial state, or calling something twice), an unstated rule, or redundant code.
   Each method is also called first on a new object, which must not hit state that was never set up.
   It also moves boundaries, swaps operators, changes constants, fixes conditions to true or false and drops locks. Below 80 % rejected the
   exercise is refused. Above it, `mutation.survivors` lists what no case noticed: add a case, or make sure the change makes no difference.
7. Concurrent exercises: a race case exists, and some wrong solution is caught only by race cases.

### After solving

- `takeaway`: two or three sentences that still help in another codebase. The rule, and how to recognise a place that needs it. Not a summary of the exercise.
- `explanation`: first the tempting solution and the exact sequence in which it fails, step by step. Then why the solution works, another design and
  its price, and what production still needs. Run the failing sequence before you describe it; a wrong claim here teaches something false.
- How the repository does it goes into `provenance.abstraction`, not here. Someone who never saw the repository must be able to follow the explanation.

### Before you publish

Validation shows that an exercise is consistent, not that it is good. In CodeProbe's own library, 33 of 36 valid exercises had a demonstrable defect.
You know the solution, so you cannot judge your own text. If you can start a subagent, start two that have not seen the source; otherwise play both roles
after writing everything else:

1. **A reader** gets only what the user sees. It lists every open question and every sentence it read twice, then solves the exercise. Each question is a
   gap in the text, and each failure is either a real mistake or your fault.
2. **An attacker** gets everything. It writes the wrong solutions a hurried engineer would write, and a correct one with another design. A wrong one that
   passes needs a new case and goes into `wrong_solutions`. A correct one that fails means a case checks something the statement does not say.

## A complete exercise

The depth to aim for at medium: a few rules that interact, a tempting wrong design, and every rule checked. The repository here is invented.

```json
{
 "schema_version": 2,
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
 "requirements": [
  {"id": "limit", "text": "Granted costs within any window never exceed the limit"},
  {"id": "expiry", "text": "A grant stops counting exactly one window after it was made"},
  {"id": "refusal-is-free", "text": "A refused or invalid call changes nothing"}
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
    "explanation": "The first two costs add up to exactly the limit of 3, so nothing is left for the third.",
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
    "explanation": "The grant made at 0 still counts at 5. At 11 more than one window has passed, so it no longer does.",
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
    "covers": ["expiry"],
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
    "covers": ["limit", "expiry"],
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
    "covers": ["refusal-is-free"],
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
    "covers": ["refusal-is-free"],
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
    "covers": ["limit"],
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
 "takeaway": "A limit per period needs the times of the events, not only a counter. A counter that is reset at fixed times allows twice the limit around each reset. Look for this wherever a quota has a period: logins, mails, API calls.",
 "explanation": "Tempting: a counter that starts again every `window` seconds. With limit 2 and window 10, two grants at 9 and two at 10 all pass, so four are granted within one second.\n\nGrants leave the window in the order they arrived, so a queue of `(time, cost)` is enough: drop what expired, compare, record. Only a grant changes state.\n\nAnother way: a token bucket needs two numbers instead of a queue, but it limits an average rate, not every window.\n\nStill missing for production: several processes that share one budget, and a clock that can jump.",
 "wrong_solutions": [
  {
   "why": "Counts a grant one instant too long",
   "breaks": ["expiry"],
   "code": "from collections import deque\n\n\nclass RetryBudget:\n    def __init__(self, limit, window):\n        self.limit, self.window = limit, window\n        self.spent = deque()\n\n    def try_spend(self, now, cost):\n        if cost < 1:\n            raise ValueError(\"cost must be positive\")\n        while self.spent and self.spent[0][0] < now - self.window:\n            self.spent.popleft()\n        if sum(c for _, c in self.spent) + cost > self.limit:\n            return False\n        self.spent.append((now, cost))\n        return True\n"
  },
  {
   "why": "Uses a fixed window that resets all at once, so two bursts fit around the reset",
   "breaks": ["limit"],
   "code": "class RetryBudget:\n    def __init__(self, limit, window):\n        self.limit, self.window = limit, window\n        self.start, self.used = 0, 0\n\n    def try_spend(self, now, cost):\n        if cost < 1:\n            raise ValueError\n        if now >= self.start + self.window:\n            self.start, self.used = now, 0\n        if self.used + cost > self.limit:\n            return False\n        self.used += cost\n        return True\n"
  },
  {
   "why": "Records the cost before deciding, so refusals use up budget",
   "breaks": ["refusal-is-free"],
   "code": "from collections import deque\n\n\nclass RetryBudget:\n    def __init__(self, limit, window):\n        self.limit, self.window = limit, window\n        self.spent = deque()\n\n    def try_spend(self, now, cost):\n        if cost < 1:\n            raise ValueError(\"cost must be positive\")\n        while self.spent and self.spent[0][0] <= now - self.window:\n            self.spent.popleft()\n        self.spent.append((now, cost))\n        return sum(c for _, c in self.spent) <= self.limit\n"
  }
 ],
 "generated_by": "your agent name",
 "provenance": {
  "repo": "name-from-brief",
  "commit": "full-sha-of-head-from-brief",
  "sources": [
   {
    "file": "src/Retry.kt",
    "symbol": "RetryPolicy",
    "note": "acquire() refuses when the window is spent"
   }
  ],
  "abstraction": "Keeps the sliding window and the rule that refusals are free. The circuit breaker, metrics and thread safety are gone. In the repository, `RetryPolicy.acquire` does this with a ring buffer."
 }
}
```
