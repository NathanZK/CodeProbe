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

`uv run pytest -q`: **235 passed** on 2026-12-29, in seven parts at the same time. `test_no_process_survives` looks at the whole computer, so it ran alone afterwards. They use the real sandbox, SQLite, git, HTTP server and processes. The Python suite does not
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

## Not verified

- Any repository other than `simple-mq`, ChessProbe, CodeProbe itself and one large private one, and any agent other than these two.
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
