# Acceptance test with ChessProbe

Run on 2026-12-20 against commit `66f8a3950905e47456b8d7162eabd8974ce8af3c` (Kotlin/Spring Boot backend, PostgreSQL, Stockfish, Next.js frontend;
960 commits). A write-protected clone was used, with API key variables unset. All answers were submitted by an AI agent to test the app, so they say
nothing about your ability, and none are in `~/.codeprobe`.

## Sessions

No session was given a topic. The main folder and the second folder have separate histories.

| Folder, session | Agent | Choice | Outcome |
|---|---|---|---|
| main 1 | Claude Code | no history: easy, a mechanism used in three places | *Who Holds This Job?* |
| main 2 | Claude Code | named the failed token cases, moved to an unpractised concept | *The Index and the Import* |
| main 3 | Codex | none | cancelled: the tester's attack submissions had polluted the history |
| main 4 | Codex | smaller variation of the failed exercise | **rejected in review:** statement gave the answer, missing cases |
| main 5 | Codex | same | *Keep the Late Index Out* (variation) |
| main 6 | Codex | everything solved: moved to an unpractised concept | **rejected in review:** seven statements dictated by the text |
| main 7 | Claude Code | saw that first submissions on both topics failed on overlap; same skill, new concept | *One Verdict per Move* |
| main 8 | Claude Code | most important unpractised concept | *Whose Turn at the Engine?* |
| second 1, 2 | Codex | stale responses, from the frontend and its fix commit | **both rejected in review:** unstated token values; crash on first call |
| second 3 | Codex | same concept | *Keep Results from the Current Request* |
| second 4 | Codex | previous one solved: moved on | *Cancel or Finish a Background Job* |

The four rejected exercises had passed the validation of that moment. Each led to a stricter rule (see Defects).

## Exercises

In [examples/chessprobe](../examples/chessprobe), with the merged concept map. All seven publish into an empty library.

| Exercise | Level | By | ChessProbe source | Blind solution | Mutants rejected |
|---|---|---|---|---|---|
| Who Holds This Job? | easy | Claude Code | `DerivedProcessingCoordinator`, `GameImportService` leases | 20/20 | 57/57 |
| The Index and the Import | medium | Claude Code | `DynamicSimilarityCache.invalidate`, `PositionSimilarityCache.getOrBuild` | 17/17 | 20/24, rest equivalent |
| Keep the Late Index Out (variation) | easy | Codex | `DynamicSimilarityCache.getOrBuild` | 7/7, three designs | 17/20, rest equivalent |
| One Verdict per Move | medium | Claude Code | `EngineAnalysisService.createOrAdoptAnalysis`, `completeMissingMoveEvaluations` | 21/21, two designs | 17/17 |
| Whose Turn at the Engine? | medium | Claude Code | `AccountAnalysisQueue.submit`, `jobSlots` | 18/18 | 49/49 |
| Keep Results from the Current Request | easy | Codex | `usePuzzleContinuation`, fix commit `d5253d9` | 8/8 | 18/18 |
| Cancel or Finish a Background Job | easy | Codex | `RecurringWeaknessDiscoveryService.markCancelled` | 7/7 | 27/28, rest equivalent |

*Blind solution*: written from the statement alone, before looking at the reference. *Mutants*: small changes to the reference (operators, constants,
removed statements); a survivor was read by hand and judged to behave the same. Both were done by the tester, not by the app.

## Submissions in the browser

Typed with real key events into the editor, main folder:

| # | Exercise | Action | Result |
|---|---|---|---|
| 1–3 | Who Holds This Job? | run 3/3, submit **15/20**, submit **20/20** | "A worker that had been replaced still changed the job." |
| 4–5 | The Index and the Import | run 3/3, submit **12/17** | "After both calls had returned, get still returned an index without the new game. Failed in interleaving 2." |
| 6–7 | Keep the Late Index Out | run 2/2, submit **7/7** | |
| 8 | The Index and the Import | submit **17/17** | after a four-line fix |
| 9–12 | One Verdict per Move | load_error twice, then run 3/3, submit **21/21** | "IndentationError: unexpected indent (solution.py, line 8)" |

The indentation errors were a misplaced click of the tester. They did not count as evidence against the concept, as intended.

## Attacks

- **17 malicious submissions** (files, network, shell, fork, reading expectations, forged verdicts, `os._exit`, loops, memory, output flood): none
  had an effect outside the sandbox, and only correct code was accepted. A stack and heap search from inside found no hidden case name, feedback or wrong solution.
- **20 corrupted exercise files** through the inbox, such as invented symbols and commits, path escapes, off-by-one references, weak hidden
  tests and a reference that reads your files: all rejected. Two unchanged controls were accepted.
- **Browser responses** before solving: no hidden steps, reference, wrong solutions, hints or source notes. Hidden case *names* appear after a submission, by design.
- **Server killed (`kill -9`) during grading**: database intact, the attempt is `interrupted`, statuses kept.

## Defects found and fixed

| Defect | Fix |
|---|---|
| Agents could not read commit history, so known bugs were invisible | `commits` command, `get_commits` tool; Codex then used a fix commit |
| The Source tab showed the author's notes before solving | notes open with the solution |
| A reference statement could be untested | validation removes each statement; some case must fail. Unhit boundaries are warnings |
| A reference could crash when a method was called first | each method is tried first on a new object |
| The size rule let a dictated seven-line task through | 10 statements, without `def` and `class` lines |
| The home page offered a deleted exercise | the session is dropped |
| Long repository and source paths overlapped or were cut off | they wrap |

The guide for agents now also asks for outcomes instead of steps, stated return values, and behaviour on repeated or first calls.

## Not shown

- No *hard* exercise was generated. The app suggested "hard" for the cache concept, but unpractised concepts ranked first.
- A statement that dictates a *long* solution still passes validation. Only the guide and your judgement catch that.
- Review after days or weeks: dates are calculated and tested, but no real time has passed.
- An infinite loop takes about 12 seconds to report on a 20-case exercise.
- Agents other than Claude Code 2.1.353 and the Codex in the ChatGPT app.
