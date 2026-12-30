# Verification

Run on 2026-12-20, macOS, Python 3.13. The end-to-end runs used a scratch data folder, with API key variables unset.
All answers were submitted by the developer (an AI agent) to test the app. They say nothing about your ability, and none are in `~/.codeprobe`.

## Start commands

```bash
make setup
```

```bash
make run
```

Also done from a clean copy of the project: `make setup` succeeded, the server started with an empty environment (`env -i`), and an imported
exercise accepted its reference solution, 12/12.

## Automated tests

`uv run pytest -q`: **298 passed** on 2026-12-30, in eight parts at the same time. `test_no_process_survives` looks at the whole computer, so it ran alone afterwards. They use the real sandbox, SQLite, git, HTTP server and processes. The Python suite does not
cover the browser code.

| Area | Covered |
|---|---|
| Isolation | file, network, process, fork and signal access refused; secrets in the environment not visible; no sandbox means no run |
| Limits | infinite loop, ignored CPU signal, memory, output flood, threads, crash of the interpreter |
| Cheating | forged replies; expected values never sent into the sandbox |
| Validation | over 27 kinds of invalid exercise rejected; malformed files |
| Persistence | restart; server killed during grading leaves the attempt as `interrupted` |
| Server | foreign `Host` and `Origin`, path traversal, bad requests |
| Agents | missing, crashing, silent and cancelled agent; CLI; MCP; inbox; import and export |

Two tests were checked by putting the bug back: leaking expected values, and reusing a stale race result. Each test then failed.

## End to end

A later and stricter run on a larger repository is in [acceptance-chessprobe.md](acceptance-chessprobe.md). This one came first.

Repository: `simple-mq` (Kotlin), commit `d10a2c2`. It was only read; `git status` was clean afterwards.

| Session | Agent | Result |
|---|---|---|
| 1 | Claude Code, CLI | mapped 9 concepts, wrote *Keep the Queue's Count Honest* (medium, concurrent) |
| 2 | Codex, MCP | read the 8/10 result, assigned the same exercise again and named the failed areas |
| 3 | Codex, MCP | **wrong choice:** assigned the exercise that had just been solved |
| 4 | Codex, MCP | **poor exercise:** a one-line function |
| 5 | Codex, MCP | wrote *Messages Return After a Lease* (easy); its first draft failed validation and it repaired it |
| 6 | Claude Code, CLI | read the 6/8 result on Codex's exercise, wrote a smaller variation on the failed rule |
| 9 | Claude Code, CLI, shipped adapter with the full program path | after the variation was solved, moved on to *When to Give Up on a Message* (medium) |

Sessions 7 and 8 were interface checks. After 3 and 4, the app itself refuses solved or just-failed exercises and trivial solutions.

### Generation output

Validation of the exercise from session 9:

```
schema
provenance: every file and symbol exists at the commit
reference solution passes all 18 cases, twice
starter code loads and does not pass
all 8 wrong solutions are rejected by hidden cases
```

Reason given in session 6:

> Your last submission on the visibility timeout passed 6 of 8 cases; the two failures were both about which message a poll should receive when
> several are waiting. This smaller variation practises only that decision […]

Three generated exercises and the concept map are in [examples/simple-mq](../examples/simple-mq).

### Submissions, as stored in `history.db`

| # | Exercise | Action | Result | Passed |
|---|---|---|---|---|
| 1–5 | bounded-queue-slot-accounting | run, submit | load_error | 0 |
| 6 | bounded-queue-slot-accounting | run | accepted | 3/3 |
| 7 | bounded-queue-slot-accounting | submit | **wrong_answer** | 8/10 |
| 8 | bounded-queue-slot-accounting | submit | **accepted** | 10/10 |
| 9 | messages-return-after-lease | run | accepted | 2/2 |
| 10 | messages-return-after-lease | submit | **wrong_answer** | 6/8 |
| 11 | bounded-queue-slot-accounting | run | wrong_answer (race shown with its event order) | 2/3 |
| 12 | bounded-queue-slot-accounting | run | timeout (infinite loop) | 0/3 |
| 13 | replay-batch-polls | submit | **accepted** | 12/12 |

1–8 were typed in the browser editor. 1–5 failed because the test automation typed faster than the editor indents; at 60 ms per key it
indented correctly 8 times out of 8. 9, 10 and 13 went through the HTTP API, and 13 is the reference solution. The history survived several
server restarts and drove sessions 2, 6 and 9.

## Interoperability

| | Claude Code 2.1.353 | Codex 0.179.0-alpha.5.1 |
|---|---|---|
| Interface | CLI | MCP, in Codex's read-only sandbox |
| Wrote a published exercise | yes | yes |
| Used history created with the other agent | yes | yes |
| API key | none, existing sign-in | none, existing sign-in |

Copilot CLI was tried and refused by its account policy. It was not tested.

## Independent review

A second agent attacked the sandbox and grader. Fixed: stale results when race task names repeat, other processes' arguments being readable,
a channel through error line numbers, and unclear thread errors. Not fixed: the memory limit evasion described in [design.md](design.md).

## Found late

- The library page stopped refreshing if the server restarted on a data folder without sessions. Fixed, then checked in the browser with a
  simulated response.

## Sources, topics, similar problems and lessons

Run on 2026-12-29 and 30. Attempts were made on a copy of the library, by agents.

**One exercise from every kind of source** went all the way: read, map, write, validate, solve blind, attack, repair, publish, attempt in the browser.
The starter code was refused and a solution written without seeing the reference was accepted in each.

| Source | Exercise attempted in the browser |
|---|---|
| CodeProbe | *Did the Tests Notice?* |
| ChessProbe | *The Short Queue* |
| a book, *Site Reliability Engineering* | *Counted Since It Started* |
| an article, on Figma's multiplayer editing | *Your Change Stays Put* |
| a topic without a given source, distributed locking | *A Lock on Most of Five* |

**Validation is not enough.** All 11 new exercises had passed it. Then two agents solved them without the reference and two attacked them:

- The attackers got about 27 wrong designs accepted, and a few correct ones refused. A lock in a module variable passed in two exercises, because the "second server" shared the module.
  `solution_copy()` in the sandbox now gives support code a separate copy.
- One blind solver proved that a statement contradicted its own size limit.
- After the repair every attack was run again.

**The repaired cases were attacked a second time**, by agents that had not written them: 143 new designs, and the 146 of the first round again.

- 53 wrong designs were still accepted. 14 were contrived, such as code that fails only for numbers above 1000; the other 39 were real gaps. One of the first round had come back.
- One correct design was refused, because a statement did not say when a stored result counts. The statement says it now.
- All real gaps got cases, and the mistakes behind them became wrong solutions. All designs were then run once more against the repaired versions. What still passes is correct, allowed by the statement, or contrived.
- There was no third round. New cases can have gaps that nobody has looked for.

**Every documented statement was compared with its source.** For the exercises in [examples/](../examples) and those made from the same sources, that was 247 statements: 218 said what the source says, 25 said more than it does,
3 were marked wrongly and 1 was wrong. The usual fault was a cited page followed by the author's own conclusion. All 29 are repaired. A part of a lesson can now carry the author's addition separately (`own`), and the app shows it as such.

**Explanations were checked by running them:** the numbers, orders and failures they describe, for 58 exercises in about 175 runs. 8 findings, in older exercises too. Those are corrected with `correct`, which keeps and shows the old wording.

**Similar problems:** the reason for a link is shown at both exercises. 10 were written from one side, with "here" or "the second", and 4 of those said the opposite of what is true on the other page. They are reworded, and validation warns about such words.

**Everything published still judges correctly.** Every reference and wrong solution in the library used here was judged again with the changed sandbox. No wrong one passed.
One reference, *One Search per Position*, needs 7 of its 10 seconds and timed out while five judges ran at once; alone it passed 4 of 4. It was as slow before.

**Existing data.** Each update ran on copies first, then on the library, with a backup beside it. A script compared both sides and would have stopped at any other difference: old exercises differ from the backup only in notes and open corrections,
and all attempts, help and sessions are equal. The new exercises were replaced by their repaired versions; nobody had attempted them.
The 39 examples publish into an empty library.

**Going back** was tried on a copy: stop CodeProbe, move `~/.codeprobe` away, put the backup in its place. All files are equal and the version before this one runs on them. Attempts made after the backup are lost.

**After the merge, once more on a copy of the updated library,** through the app's own interface: every exercise opens, has a topic, and gives away nothing of its lesson before the solution opens. Every similar problem appears at both exercises,
and every file, commit and link that a solution names can be opened. For one exercise from each kind of source the starter code was refused and an independently written design accepted.

**The notes beside the links** of the six exercises from reading sources ("what one finds there") were compared with the pages: all 14 pages answer, and all notes hold. One link leads to a German translation, because the English address now shows another article; the exercise says so.

**A last review of the merged code**, by an agent that had not written it, proved ten defects. Fixed, each with a test:

- Two corrections, annotations or concept maps saved at the same moment both reported success, and one was lost (20 of 20 tries). They now wait for each other.
- A new concept map could point a saved reference to another address. That is refused now, unless the complete map is replaced.
- Publishing an exercise again with another lesson said "published" and kept the old lesson. It says so now. So does `--replace` when notes or corrections get lost.
- A correct solution that pickles its own class was refused in the copy that `solution_copy` makes.
- A similar problem could be named twice, and a correction could change nothing or leave a temporary file behind.

Not changed: if an exercise is linked as similar first and published as the harder version later, the app hides the link, and the next `annotate` of the original asks to remove it. An object that a solution puts into a shared store comes back as the same object, unless the store of the exercise copies it.

**In the browser:** topic pages, filter, similar problems, Solution and Source tab, a harder version whose original was not solved, keyboard focus, phone width, light and dark. No console errors.

**With the version before this one** the updated library opens, but exercises from reading sources and its Topics page fail, and exercises that use `solution_copy` cannot be judged.

## Not verified

- Whether the lessons, topics and similar problems help anybody learn. Nobody but agents has used them.
- Any repository other than `simple-mq`, ChessProbe and CodeProbe itself, and any agent other than these two.
- Whether exercises stay good and varied over weeks. A day of sessions cannot show that.
- The installed `SKILL.md` path, and the adapters with a bare `claude` or `codex` on the `PATH` (full paths were used).
- macOS versions other than this one. Other systems are not supported.

## Open security concerns

- Deliberate code can evade the memory limit for a few seconds, until it is killed.
- `sandbox-exec` is deprecated by Apple. If it disappears, CodeProbe refuses to run code.
- The agent you configure is not sandboxed by CodeProbe; its own permissions apply.
- Hidden cases and solutions are plain files in `~/.codeprobe`.

## Harder versions

What was run for harder versions of an exercise, and what was not, is in [progressive-difficulty.md](progressive-difficulty.md#evidence).
