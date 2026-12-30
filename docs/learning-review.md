# Does CodeProbe help somebody learn?

Reviewed and changed on 2026-12-23. **Short answer: the exercises are measurably clearer, fairer and harder to cheat than before. Whether a person becomes a better
engineer with them is not shown.** No person has used this version. All readers, solvers and attackers were AI agents.

## What was wrong, and what changed

| Finding | How it was found | Now |
|---|---|---|
| 33 of 36 exercises had a demonstrated defect, though all had passed validation | two independent attackers | repaired, see below |
| The judge could accept a wrong program: an object returned from an overlapping call could still change before it was compared | attacker | results are copied when the call ends |
| Two statements contradicted their own hidden cases | attacker, blind solver | corrected |
| Passing was a dead end, and explanations described code the learner cannot open | all reviewers | a takeaway, a solution to compare with, a next exercise, others with the same idea. Repository details moved to *Source* |
| The failing case was below the passed ones and did not say which rule was broken | product review | it comes first, with the rule in words. A failing example shows its explanation |
| Without an agent, nothing said where to start | product review | a suggestion with a reason. The first is always easy, without overlapping calls |
| Related exercises had unrelated names in three repositories | curriculum review | 16 ideas in plain words, across repositories; replaced since by [topics](topics.md) |
| One failure marked every tagged concept as weak | learner review | only the main concept is judged |
| Everything was written from scratch | curriculum review | two debugging exercises; four other new ones, two of them easier ways in |
| Labels were off | solvers, educator | about a third changed. With the new ones: 30 easy, 49 medium, 12 hard |

**Why ChessProbe gave only seven exercises:** one practice session makes one exercise, and nobody had asked for a library.

The exercises from CodeProbe itself, and the first ones from ChessProbe and simple-mq, are in [examples/](../examples). The library used here holds more, which are kept locally.

## Evidence

### Clarity and learning value

An educator agent scored exercises with [the rubric](exercise-quality.md), 1 to 5. The same 14 exercises, before and after:

| | Before | After |
|---|---|---|
| Clear on first read | 3.4 | 4.1 |
| Fair | 3.9 | 4.9 |
| Examples help | 2.9 | 4.1 |
| Right thing is hard | 4.1 | 4.0 |
| Honest level | 4.1 | 4.1 |
| **Not given away** | **3.5** | **3.3** |
| Failure teaches | 3.1 | 3.9 |
| Worth it afterwards | 2.8 | 4.7 |

It knew which version was which, so the gain may be flattering. By the lowest row, which is what counts, 6 of 14 were at 2 or below before and 2 afterwards; over all 41 it was 7, and none reached 5.
Four of those seven were then reworded, and *not given away*, the row that got worse, was addressed in three statements. **The scores were not taken again.**
Three of them are still mostly rules to transcribe.

### Hidden cases

| Round | Exercises attacked | Accept a wrong program | Central idea broken |
|---|---|---|---|
| 1, before the repair | 36 | 33 had a defect of some kind | not counted |
| 2, after the repair | 23 | 21 | 6 |
| 3, the other ones and one new | 20 | 20 | 8 |

Every demonstrated case that breaks a stated rule was added, and all programs were run again: they are rejected. The exceptions were checked: some are correct programs of
another design, compared with the reference on random inputs or by reading; a few differ only in ways that the statement leaves open or that overlapping calls cannot show.
Hidden cases went from 441 in 36 exercises to 618 in 42, wrong solutions from 256 to 425.

**Then 49 new exercises were written and attacked once**, by four agents who had not written them, each solving first with only what the web page shows.

| | |
|---|---|
| Accepted at the first blind submission | 44 of 48; one more was not blind |
| Reasons for the four failures | the statement allowed the solver's reading, each time |
| With at least one demonstrated defect | 43 of 49, mostly a missing case |
| Reference solution wrong, crashing within the limits, or against its own statement | 3 |
| Correct design rejected | 5 |
| Level changed | 3: one up to medium, two down from hard |

The new cases and sentences were added. Then every program of that round ran again. All programs that had shown a defect are rejected now, except those under *Known gaps*, and except where the statement now excludes the input.
The new cases themselves have not been attacked.

**Conclusion: the suites are much stronger, but not complete.** A fresh attacker found something in nearly every exercise, each time. A fourth one probably would too.
Mutation testing had rejected 83 to 100 % of small changes all the while. It checks the reference design, not other designs.

### A later check of the newest exercises

Done on 2026-12-30, after two earlier rounds on the same 11 exercises.

| | |
|---|---|
| Programs of the two earlier rounds, run again | 289, every verdict as before |
| New wrong programs from a third attacker | 94, of which 59 were accepted |
| Of those, mistakes somebody might really make | 31; the others break only on inputs made up to break them |
| New hidden cases | 32, in all 11 exercises |
| Accepted now, of the 31 | one: it raises an error for a release that was never asked for, and the task does not say what should happen then |
| Unfair to a correct program | 1: a lock had to be released twice, and the task did not say so. It does now |

So the prediction above held: a third attacker again found something in every one of them.

**Notes and their sources.** Two agents compared every sourced passage with what the source says. In more than half of all exercises a passage under a source also held the author's own words:
how the pattern maps to the exercise, what it costs, what to use instead. True, but not what the source says. These sentences are now shown apart, as the author's. A few details were simply wrong and are corrected:
an author, a title, an obsolete standard, three statements about how a repository does it. The guide names these slips.

### Solving

Five blind solver agents, who saw only what the web page shows, worked on the exercises. Before the repair 35 of 36 were accepted at the first submission; the failure was a wrong test. After it, 26 of 26.
They also submitted tempting mistakes on purpose; every program that really was wrong was refused.
This shows that the texts are sufficient. It says nothing about difficulty for people: these solvers are too strong, and never tired or discouraged.
Three of the 36 were not fully blind, because the solver saw the solution first.

### In the browser

Done by hand: first visit, reading, an empty submission, a tempting mistake, its feedback, the correction, the pass, the takeaway, the next suggestion, Topics and Progress; a debugging exercise up to its failure report; phone width, dark mode, no console errors.
Found and fixed: words broken in tables on a phone, a decisive line of code cut off in the editor, a path of suggestions that became hard too early.

## Decisions

- **Easier hints were not added.** The one study read found no effect. **Points, streaks and speed** were left out: they measure motivation, not ability. Sources in [learning-research.md](learning-research.md).
- **No fixed list of topics.** It would not fit the next repository.
- **The guide now asks for a blind reader and an attacker** before publishing. In this review they found what validation cannot.
- **Validation warns when all overlapping calls use one object.** In three exercises about several processes, a lock inside the object had passed.
- No new dependency, service or model call.

## Facts, assumptions, open questions

**Assumed, not measured:** two solved exercises are enough for the next level; reviews after 3, 6 and 12 days; the minutes behind easy, medium and hard; that people browse by topic.

**Known gaps**

- One exercise about a shared refresh accepts a program in which an old load clears the slot of a newer one. A race starts all calls at the same moment, so no case can show it.
- *A Clock You Can Move* accepts a program that searches all alarms for each ring.
- *Read What Somebody Typed* and a few others accept programs that are only slow on inputs near the limits.
- The new exercises were not scored with the rubric.
- *The Index and the Import* accepts one program that breaks its first rule. The grader cannot see which of two overlapping calls started first.
- Six older exercises have no named rules, so a failure shows the symptom but not the rule.
- Explanations follow one pattern. One is good; ten in a row are monotonous.
- Writing tests is not an exercise type yet.
- Debugging exercises are short enough to solve by reading, without reproducing the fault.

**Only people can answer**

1. Do three to five engineers understand each statement at first reading, and where do they stop?
2. How long do they take, and do the levels fit?
3. After a failure, do they know what to do next, or do they guess?
4. A week later, do they recognise the idea in code they have not seen? **This is the real question.** A small test: one exercise, then a pull request with the same fault in another setting, next to somebody who did not do the exercise.

The history already records submissions, time and help, so 2 and part of 3 come from normal use.
