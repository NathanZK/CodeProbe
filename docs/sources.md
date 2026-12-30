# Exercises from any source, and where each statement comes from

## Two kinds of source

| | Repository | Reading source: a book, an article, a topic |
|---|---|---|
| Connected by | `repo PATH` | saving its concept map with `kind` and `references` |
| An exercise points to | file and symbol at a commit | an entry of `references`: title, link, place in the text |
| Checked by validation | file and symbol exist at the commit | the reference is one of the map's references. **Links are never opened by CodeProbe**, the agent has to |

A topic without a source is not a third mechanism. The agent finds good sources first, and the references say which ones.

## Workflow

1. **Ask.** *Topics → Study something else* takes a book, a link or a subject and gives a prompt for any agent. For a repository, connect it as before.
2. **Acquire.** The agent reads the source itself, not summaries of it, and notes what it could not read.
3. **Map.** Areas (modules, chapters) with an honest `explored`, then concepts with the failure each prevents.
4. **Select.** Judgement, organisation and trivia are not forced into code: the concept says `no_exercise` and why.
5. **Write** a self-contained problem. The source decides what is learned, never the form.
6. **Validate and attack.** The sandbox runs the reference, the wrong solutions and small mutations; a blind reader and an attacker look for what those cannot find.
7. **Publish.** The learner solves it like every other exercise. The source and the lesson open with the solution, solved or not.

## What a learner can trace

| Mark | Meaning |
|---|---|
| `requirements[].basis: source` | the rule is in the source |
| `inferred` | the author concluded it from the source |
| `introduced` | the author added it to make a problem with one judgeable answer |
| `provenance.introduced` | what else was added or simplified |
| `lesson.context[].basis: documented` | a source says so, and it is linked |
| `inferred` | concluded from linked sources |
| `plausible` | makes sense, not confirmed |
| `unknown` | looked for, not found |

`documented` and `inferred` need a source; validation refuses them without one. It cannot judge whether the source really says it. That is what the review of an exercise is for.

Text of a source is linked, not copied. A repository file is read from your disk at the stated commit, and only files that the exercise lists can be opened.
