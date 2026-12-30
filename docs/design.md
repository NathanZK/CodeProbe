# Design

## Shape

```
coding agent ──CLI / MCP / inbox file──▶ validate + publish ──▶ ~/.codeprobe/exercises/*.json
     ▲                                        │                          │
     └── brief: evidence, ranking ◀── history.db ◀── grade ◀── web app ◀─┘
                                                  │
                                   host: cases, expected values, verdict
                                                  │ one step at a time, inputs only
                                   Seatbelt process: support code + submission
```

One Python package, one runtime dependency (`jsonschema`), SQLite, JSON files. The browser assets are served as they are: no build step.

| File | Job |
|---|---|
| `sandbox.py` | starts the sandbox, explores interleavings, compares, limits |
| `shim.py` | runs inside the sandbox |
| `exercises.py` | schema, provenance, validation, publishing, inbox |
| `mutation.py` | small changes to a reference solution that the cases must reject |
| `learning.py`, `topics.json` | evidence, ranking, brief, coverage, topics, similar problems |
| `store.py` | sources, exercises, attempts, sessions |
| `server.py`, `static/` | web app |
| `cli.py`, `mcp.py` | the two faces of the agent contract |
| `agent.py` | starts a configured command; knows no agent |

## Decisions

**Build the judge instead of reusing one.** Judge0 depends on an older `isolate` that needs cgroup v1 and a privileged container
([write-up](https://hashnode.com/posts/running-judge0-in-cgroup-v1/684d6e434657549874bbd46a)). Piston needs Docker and, in its all-in-one form, `--privileged`
([repository](https://github.com/coryvirok/piston)). Both run a program and compare output; neither controls interleavings, and neither has
a solving interface. [offline-leetcode](https://github.com/alexespinoza28/offline-leetcode) is a VS Code extension,
[acodeaday](https://github.com/engineeringwithtemi/acodeaday) has a fixed problem set and needs Judge0, and
[learn-mcp](https://glama.ai/mcp/servers/abp2204/learn-mcp) targets generic algorithm practice. This was judged from listings and
documentation; none of them was installed. Monaco, marked and DOMPurify are reused.

**Seatbelt instead of Docker.** It is part of macOS, starts in about 40 ms, and needs no daemon. `sandbox-exec` is marked deprecated but is
still what coding agents on macOS use. Without it CodeProbe refuses to run code.

**Tests are data, not code.** The host feeds inputs and compares answers, so expected values never enter the process that runs the submission.
It also means that an imported exercise contains no code that runs outside the sandbox. The price: answers must be JSON, and exercises with many
right answers must define one or list them.

**Concurrency through a scheduler we control.** Submissions are `async`; support code marks where another task may run. The host replays a case
under every order of those points, or 200 depth-first plus 200 sampled with a fixed seed. Time is virtual.

**Standard library server instead of FastAPI and React.** About fifteen local routes and three screens did not justify either.

**MCP is optional but earns its place.** An agent that runs commands in its own Seatbelt sandbox cannot start ours inside it. Its MCP server
runs outside, so Codex works with `--sandbox read-only`. It is about 100 lines over the same functions as the CLI.

**The app enforces what matters; the guide explains the rest.** A guide alone did not stop a weaker agent from publishing a one-line exercise
or assigning a solved one. Both are now refused by code.

**The learner browses by topic.** Areas say where something lives in a source, which helps an agent that looks for gaps. The same problem turns up in web requests, background jobs and move analysis;
a learner wants those together, under a name that can be looked up. The names come from one list. How it was made, and why similar problems are chosen and not calculated, is in [topics.md](topics.md).

**A book is a source like a repository.** It has a row in the same table and a concept map; its exercises cite references instead of files. There is no importer: the agent reads, and CodeProbe
checks what can be checked without the network. See [sources.md](sources.md).

**What is said about a problem can change; the problem cannot.** Topics, similar problems, lesson and references can be added to a published exercise with `annotate`. Statement, cases and solution stay as they were solved,
so old attempts keep their meaning. That is also how the exercises of formats 1 and 2 got theirs; they stay valid.
`correct` repairs a wrong sentence in the explanation, the takeaway or the abstraction. These open with the solution, so nobody solved against them. The old wording and the reason are kept in the exercise and shown,
because somebody may have learned the wrong sentence. A wrong statement, case or solution cannot be repaired this way: that is a new exercise, or an explicit `--replace`.

**A next exercise without an agent.** `next_up` ranks published exercises with the same evidence the agent gets: failed first, then due for review, then solved with help, then new.
New ones start easy; medium comes after two easy ones, hard after two medium ones, solved with or without help. An exercise solved with help comes back after a day, not at once: a pass right after reading the solution shows memory. The thresholds are a guess. The agent stays the better chooser, because it can write what is missing.

**A harder version is an ordinary exercise with one mark.** `variant_of` says which problem it belongs to, `adds` what changed in the world, and `harder` that the earlier solution
no longer works. Validation runs the original's reference on the new cases and refuses if it passes. There are no levels, series or progression objects, and most exercises have no harder version.
The app shows it as *Title II* beside its own title. That number is worked out from the chain of originals each time and stored nowhere.
The reasons are in [progressive-difficulty.md](progressive-difficulty.md).

**A request for a harder version is a practice session about an exercise.** While a session is open, its `exercise_id` names the exercise it is about; the answer replaces it. "There is none" is an answer too,
and the reason is kept in the exercise. No table or column was added.

**Whoever writes an exercise settles whether it goes further.** It is published first, then judged. `publish` answers with that open step, but an exercise without a decision is valid: forcing one would invite invented harder versions.

**Help is evidence, not a key.** It says how one exercise went. It never decides which other exercise is shown, can be opened or asked for.

**Only the first concept of an exercise is judged.** A failure does not say which of several tagged concepts was the problem.

**A race returns what it returned.** Results of overlapping calls are copied when each call ends. Before, an object that changed later could turn a wrong answer into a right one.

**Areas are labels on the concept map, not a curriculum.** An area has a domain, folders, a note and whether it was explored. Its key in saved maps is `topics`, the older name. Coverage is computed
from that and the repository each time, so nothing has to be kept in step. The order of practice still follows from evidence and prerequisites.

**Tests are traced to rules.** Since exercise format 2 every rule has a name, hidden cases say which rules they cover, and wrong solutions which they break.
Validation refuses a rule without a case and a mistake that the cases of its rule accept. A minimum number of cases alone says little.

**Importing only adds.** Publishing several files never changes an exercise that is already there, and files are created in one step that fails if the name exists. Your history refers to
the text you solved. Replacing takes an explicit `--replace` for one exercise. A concept map that is saved again adds to the saved one, for the same reason. An import does not answer an open practice session.

**Mutation testing at publishing.** At least 80 % of the small changes must be rejected, and removing any statement except an early exit must be noticed. The limit is not 100 % because
some changes make no difference; good earlier exercises were as low as 82 %. It finds weak cases, not rules that nobody wrote down, and not
other wrong designs: of 36 exercises that had passed it, attackers found a defect in 33. So the guide asks for an attacker and a blind reader before publishing.

## Security model

Protected: your files, processes and network from submissions; expected values and later cases from submissions; reference solutions, and hidden cases not yet
reached, from the browser; the local server from other websites (loopback only, `Host` and `Origin` checks, JSON only, CSP, sanitised Markdown).

Accepted limits:

- A submission shows hidden cases in full up to its first failure, so repeated submitting reveals them one by one and hardcoding becomes
  possible. It still counts as unaided. Your own test cases show what the reference solution returns for any input.
- A submission shares its interpreter with the shim, so it can forge replies. It still has to produce the right values, which it does not know.
- A submission necessarily sees the inputs it is called with, and could signal them through what is visible, such as pass or fail. That only
  spoils your own exercise.
- macOS has no hard memory limit for a process. The host polls every 10 ms and kills. A submission that deliberately parks pages in Mach memory
  entries evades the count until it is killed (a few seconds); ordinary allocation does not.
- The configured agent runs with the permissions its own command line gives it. CodeProbe does not sandbox it.
- Anyone who can read `~/.codeprobe` can read hidden cases, including you and your agent.

## Limits of grading

- Only checkpoints in support code and `asyncio` waits are explored. Shared state in your own code without an `await` is atomic here, unlike with
  real threads. Threads are refused.
- A race that is larger than its budget is sampled, and the result says so.
- Steps after a race cannot depend on which outcome occurred.
- macOS only.
