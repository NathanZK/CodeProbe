# CodeProbe

LeetCode-style practice with exercises derived from your own repositories. Any coding agent chooses and writes the exercises.
CodeProbe validates them, runs your Python in a sandbox, grades it, and keeps your history. It never calls a model and needs no API key.

## Start

Needs macOS, [uv](https://docs.astral.sh/uv/), Node (only to download the editor) and git.

```bash
make setup
```

```bash
make run
```

Open http://localhost:8321, connect a local git repository, and press **Start a practice session**.

The first page suggests what to do next and why. After you pass, you see what to take along, a solution to compare with, and the next exercise.
**Topics** groups the exercises by idea across your repositories; below that are the unexplored areas and a prompt with which any agent can extend the library.
After solving an exercise alone you can go further with the same problem: a *harder version* changes one thing about its world, so that your solution no longer works. It is labelled with the family it continues, such as *Who Waits for Whom? II*.
If there is none yet, ask for one. Your agent writes it, or says why this problem has none worth doing. A different problem is offered beside it.
Some exercises are tagged *debugging*: the program is there, and one fault has to be found.

## Connect a coding agent

There are four ways. All use the same exercise format, history, validation and publishing.

**Copy a prompt.** Without any configuration, a session shows a prompt. Paste it into any agent that can run shell commands.

**Let the app start the agent.** Choose an adapter once. An adapter is only a command line, so another agent needs no code.

```bash
uv run codeprobe agent integrations/codex/agent.json
```

```bash
uv run codeprobe agent integrations/claude-code/agent.json
```

If the program is not on your `PATH`, put its full path in the file first. The Codex inside the ChatGPT app is
`/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex`. Placeholders: `{prompt}`, `{python}`, `{repos}`.

**MCP**, for agents that prefer tools or whose own sandbox blocks ours. Command: `uv run --project /path/to/CodeProbe codeprobe mcp`.

**Files**, for agents with neither. They write `~/.codeprobe/inbox/<id>.json`; the app shows a *Validate and import* button.

To start from inside Claude Code instead, copy `integrations/claude-code/SKILL.md` to `~/.claude/skills/practice/` and run
`uv tool install --editable .` so that `codeprobe` is on the `PATH`.

The contract for agents is [codeprobe/guide.md](codeprobe/guide.md), also printed by `codeprobe guide`.

## Commands

`uv run codeprobe --help` lists them. Output is JSON.

| | |
|---|---|
| `brief` | evidence, ranked recommendations, repositories, exercises |
| `history [id]` | attempts and results |
| `repo [path]` | connect a repository, or list them |
| `commits REPO [--path FILE] [--show HASH]` | read a connected repository's history |
| `coverage [REPO]` | the library by topic: concepts, exercises, unexplored areas |
| `concepts FILE` | save a repository's concept map |
| `validate FILE`, `publish FILE...` | check an exercise; check and add one or many. What is already in your library stays as it is |
| `publish FILE --replace` | overwrite one published exercise, only when you ask for it. Its history stays |
| `assign ID --reason TEXT` | answer the session with an existing exercise |
| `no-harder ID --reason TEXT` | answer a request for a harder version: there is none worth doing |
| `export ID [-o FILE]` | write an exercise to share; import it elsewhere with `publish --unverified` |

## Ready-made exercises

[examples/](examples) has exercises made from CodeProbe itself, ChessProbe and simple-mq. Connect the repository, save its `concepts.map.json` with `concepts`,
then `publish` the files. Without the repository, use `publish --unverified`. Adding them never changes an exercise you already have.

Exercises made from your private repositories stay in `~/.codeprobe`; nothing puts them into this repository.

## Your data

Everything is in `~/.codeprobe` (or `$CODEPROBE_HOME`): `exercises/*.json` and `history.db`. Back up that folder to keep your history.
To drop an exercise you dislike, delete its file; its attempts then no longer count as evidence.

## Running and submitting

**Run** checks the cases in the Testcase tab, showing your output next to the expected one. They start as the examples (`Case 1`, `Case 2`, ...);
edit them, add a copy with `+`, delete one with the `×` on its tab, or reset. A case has one field per parameter, or, for a class, a list of
operations and a list of their arguments, as on LeetCode; the reference solution supplies the expected values.
Calls that overlap cannot be edited. A failed case, in the result or in Attempts, has **Add to test cases**. Nothing is recorded.

**Submit** also checks the hidden cases. You see them up to and including the first one that fails; later ones stay hidden.

## How evidence works

Only submissions count, and only for the main concept of an exercise. Code that does not load does not. A solve within 24 hours of a hint or the solution counts as *assisted*.
Once you solved an exercise alone, failing its harder version, or needing help with it, takes nothing away from that; solving it alone counts.
Help on the original within 24 hours also counts as help on its harder version. Unaided solves come back for review after 3, 6, 12, up to 60 days. There are no skill scores: the Progress page shows the facts and the rule
that ranks each concept. Passing hidden cases is evidence of practice, not proof of production correctness.

## More

- [docs/design.md](docs/design.md): decisions, alternatives, security model, limits
- [docs/progressive-difficulty.md](docs/progressive-difficulty.md): harder versions of the same problem: why, when, and what was tested
- [docs/verification.md](docs/verification.md): what was run, and what was not
- [docs/acceptance-chessprobe.md](docs/acceptance-chessprobe.md): a full run on a large real repository
- [docs/learning-review.md](docs/learning-review.md): how good the exercises are for learning, what reviews found, what only people can tell
- [docs/exercise-quality.md](docs/exercise-quality.md): the rubric
- `make test`: the test suite, about 2 minutes, no mocks of the sandbox, database or server
