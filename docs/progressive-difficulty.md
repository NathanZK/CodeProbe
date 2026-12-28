# Harder versions of the same problem

2026-12-29. A problem can go on in a harder world, if there is one worth doing. Whoever writes an exercise settles that.

Marks: **Seen** = read or run. **Reported** = somebody else's result. **Judgement** = ours, may be wrong.

## The model

An exercise is a harder version of another if **one thing about its world changed, so that the earlier solution no longer works**.

| Field | Says | New? |
|---|---|---|
| `variant_of` | which problem it grew out of | no |
| `adds` | what changed, as the learner reads it before starting | no |
| `harder: true` | the earlier solution no longer works | **yes** |
| `no_harder` | why this problem needs none | **yes** |

It is an ordinary exercise in every other way: own statement, rules, cases, reference, difficulty and provenance. The original is not touched.
A harder version can have a harder version. There are no levels, series, limits or progress bars.

**What the learner sees**

1. Every exercise ends with *Go further with this problem*: its harder version and what changes, or that the problem is complete as it is. A different problem stands beside it after solving.
2. In the harder version the change comes first. *Start from my solution* puts their own accepted code into the editor, if there is any.
3. Older exercises may have no decision yet. *Ask for a harder version* gets one.

**Nothing has to be earned.** A harder version is an exercise of its own, with its own attempts, help and result. It can be opened, and asked for, before solving the original, after solving it alone or after solving it with help.
The first page only puts things in order: the original before its harder version, and once that is solved, a different problem before the harder version. Help does not change this.
Help keeps its meaning for the exercise it was used on: that one comes back for another try, and its concept counts as *solved with help*.

**Evidence.** A harder version can add to what the original showed, never take it away. It counts for the concept only if it went at least as well: after an unaided solve, an unaided pass counts; after a solve with help, any pass does.
Failures are in the history and change nothing else. If the harder version is mainly about *another* concept, it is judged there like any exercise.

## Part of writing every exercise

An agent that writes an exercise also settles whether the problem goes further. Nobody has to ask.

1. Write, validate and **publish the original**. The user can start.
2. Judge it, by the table in the guide.
3. Publish the harder version, or say why the problem is complete: `no-harder <id> --reason "..."`.

| Question | Decision | Why |
|---|---|---|
| Before or after the original is published? | after | Its solution and cases are final, so there is something to judge. A weak or failed harder version cannot delay or damage it. And nobody is tempted to hold a rule back for part two |
| How is it made the default? | the prompts and the guide say so, and `publish` answers with the open step as `next` | Any agent sees that, also one that skims the guide |
| Is a missing decision an error? | no | An exercise is valid without one. Forcing an answer would invite invented harder versions |
| Where does the reason live? | in the exercise, as `no_harder`; for a harder version in `adds` and at the start of its `explanation` | It travels with the file. The browser gets it once the solution is open, because it may name the approach |
| How far? | one step per run | Otherwise every II asks for a III that nobody has tried II for |
| Duplicates? | validation names a harder version that exists already; the guide asks to look at the library first | Two are allowed, if two different things about the world change |

There is no target number, and both endings are called good answers wherever the agent reads about them.

## Numbered families

LeetCode's *Course Schedule II* says at a glance which problem it continues. Our tag "harder version" did not say of what, and lists sorted by level tear the two apart.
So a harder version carries the name of its family: *Waiting for Several Files* has the label **Who Waits for Whom? II**.

| Question | Decision | Why |
|---|---|---|
| Who assigns it? | the app, from `variant_of` and `harder` | An authored number can be wrong, clash, or point to an exercise that was deleted. No field was added |
| Number as the title? | no, a label beside the title | The own title says what is new, and history, agents and files keep one name for one exercise |
| Is the original renamed to "I"? | no | It would change for people who solved it, only because something else was added. *Course Schedule* carries no "I" either |
| Two harder versions of one original | both are II | The number counts steps from the original, so adding an exercise never renumbers another. The titles tell them apart |
| Other variants: sideways, easier, debugging | no number | They do not continue the problem |
| No harder version | nothing is shown | No gaps, no "I of 1", no empty place to fill |
| The original was deleted | "harder version", as before | There is no family to name |

On LeetCode a higher number need not be harder: *Course Schedule II* asks for another output, *III* is another problem. Here the number appears only where `harder` was accepted, so it says one thing:
the solution before it no longer works. It does not say that the level rises; that has its own label.

## The assumptions

| Assumption | Verdict | Why |
|---|---|---|
| Learners should be able to go on with the same problem | **kept, as an offer** | Your own correct solution becoming wrong shows why a mechanism exists. Judgement: we know of no controlled study of exercises that grow this way |
| ... rather than always moving on | **changed** | One growing problem is still one example. [Comparing two different cases](https://deepblue.lib.umich.edu/items/196ea13e-fb69-4a74-a6f9-864c81aed465) helps people carry an idea over (reported). So a different problem always stands beside it, and "same idea" no longer lists versions of the same problem |
| A harder version grows best from what the first one simplified | **kept** | All four examples do. The repository gives the mechanism, not necessarily the harder situation |
| Every question can have one | **rejected** | "None" is an answer with a reason |
| It is prepared together with the question | **kept, after first being rejected** | We feared series that nobody wants. The answer to that is an honest "complete", not waiting for a request |
| The learner must solve the first one alone | **rejected** | Help says something about that exercise, not about who may try the next one. An earlier version of this change hid the offer until then |
| Harder means more rules | **rejected** | The test is whether the earlier *idea* fails. More branches are only longer |
| It must have a higher label | **rejected** | Only a lower one is refused |
| It can teach a concept the first did not need | **kept** | Its main concept may differ |

From the earlier audit (*Deepening and transferring engineering concepts*) we kept the three relationships, the filter for candidates and the evidence fix. We dropped:

- **Carrying every rule id of the original over, or refusing.** It checks names, not meaning, and pushes authors towards longer exercises.
- **At most three steps, and one per original.** There is no evidence for any number.
- **"The repository must give a reason" as a condition.** The world may change in ways this repository never met.
- **A third choice after solving, "builds on this".** The ranking already uses prerequisites.
- **Its estimate that 12 of 22 examples should end.** *Which Team Owns This File?* was one of them, and we agreed. An agent that did not know this found a good harder version. Such lists are guesses until somebody tries.

**What would show learning rather than familiarity?** An unaided solve of a *different* exercise with the same idea, days later. Passing the harder version ten minutes after the original shows that they could rethink
this problem, no more. CodeProbe records the facts for both and makes no claim beyond them.

## LeetCode

The linked problem pages were opened in a browser on 2026-12-29 without an account. House Robber on a line and LRU Cache are named from general knowledge and were not opened. The comparison is our judgement.

| CodeProbe | LeetCode | What we take from it |
|---|---|---|
| *Who Waits for Whom?*: requests arrive one at a time; refuse the one that closes a circle | [Course Schedule](https://leetcode.com/problems/course-schedule/) (Medium): is there a circle in a finished graph? [II](https://leetcode.com/problems/course-schedule-ii/) (Medium): return the order. [III](https://leetcode.com/problems/course-schedule-iii/) (Hard): most courses before their deadlines | I to II changes the output; the same method solves both. III has no prerequisites at all: another problem with the same name. **Neither is a harder version in our sense** |
| *Stay Inside the Folder*: decode, resolve, refuse what leaves | [Simplify Path](https://leetcode.com/problems/simplify-path/) (Medium): the canonical form of a path as text | Same core. The path is pure text there, with no links. Links are what makes the text misleading, so that is our harder version |
| *Which Team Owns This File?*: the longest claim wins | [Remove Sub-Folders](https://leetcode.com/problems/remove-sub-folders-from-the-filesystem/) (Medium): keep the outermost folders | Same trap with similar names, other question. Computed once in both; ours becomes harder when the claims change while it runs |
| *The Smallest Set of Tests* | [Smallest Sufficient Team](https://leetcode.com/problems/smallest-sufficient-team/) (Hard) | Nearly the same problem, down to the limit of 60. LeetCode has no next step for it that we know of |
| none | House Robber on a line, in [a circle](https://leetcode.com/problems/house-robber-ii/), on [a tree](https://leetcode.com/problems/house-robber-iii/) (the last two Medium) | **The best model.** One sentence about the world changes, the earlier solution fails, its idea survives as a part. The label does not move between them |
| none | LRU to [LFU Cache](https://leetcode.com/problems/lfu-cache/) (Hard) | Same interface, one rule changed, the old structure no longer enough |
| *Messages Return After a Lease* | [Design Hit Counter](https://leetcode.com/problems/design-hit-counter/) | Behind a subscription. A copy elsewhere (reported) ends with a follow-up question about scale: said in one line, never tested |

**Taken over:** change one thing and say it in one sentence; keep the interface where possible; let the old solution survive as a part.

**Different on purpose:**

- LeetCode's numbers mix real extensions with other problems of the same name. Here the claim is tested: the original's reference runs on the new cases, and a version that it passes is refused.
- LeetCode links "similar questions" to everybody. Here the page says what changes in the next one, and failing it costs nothing.
- Follow-up questions are not graded there. Here the next question is a full exercise or it does not exist.
- Limits are raised there to force a better algorithm. Here bigger numbers count only if the idea breaks. Most of our changes are about the world: links, several waits, a crash between two changes.

## How a harder version is found and checked

The agent does the finding, following [the guide](../codeprobe/guide.md): collect what the original assumed, left out or relied on, carry its solution into the changed world, keep a candidate only if the central idea fails.

CodeProbe refuses a harder version if

- the original is not published, or `adds` is missing,
- the original's reference passes every case,
- it is labelled easier than the original,
- or it fails any check that every exercise must pass.

The report lists the cases that reject the earlier solution. If the interface changed, that comparison says nothing; then there is a warning, and the guide asks for the earlier design among the wrong solutions.
**Whether the change is worth it cannot be checked by code.** That needs a reader and an attacker, as for any exercise.

## Alternatives

| | Buys | Costs | |
|---|---|---|---|
| Change nothing, use `variant_of` | nothing to build | it also means easier, sideways and debugging versions, so nothing can be offered, checked or protected | no |
| Work it out from labels and rule ids | no field | *harder* by accident; no way to tell the author what is wrong | no |
| **One mark** | offer, check, evidence | one optional field; older copies of CodeProbe refuse such files | **chosen** |
| Types for deeper, related and transfer | explicit links | the last two are already in the concept map, and copies drift | no |
| Series with levels | a visible path | order, gaps and ends to manage; asks to be filled | no |

A request for a harder version uses the practice session as it is: its `exercise_id` was empty while a session was open, and now names the exercise it is about. No table, column, service or dependency was added.

The model names nothing about algorithms or concurrency. It needs only a world that can change and cases that notice. Where the engine has no such cases, such as real networks or kernels, there will be few harder versions.

## Evidence

2026-12-29, macOS, scratch data folders. Everything was solved, attacked and reviewed by AI agents (Sonnet, and the author). **No human learner has tried a harder version**, so nothing here shows that people learn more from them.

### The examples

| Original | Harder version | What changes | Earlier solution |
|---|---|---|---|
| *Who Waits for Whom?* (medium) | *Waiting for Several Files* (hard) | a waiting task may go on asking | passes 7 of 21 cases |
| *Stay Inside the Folder* (easy) | *Inside the Folder, Links Included* (medium) | there are links | other interface; adapted by hand 23 of 29 |
| *Never Half a File* (medium) | *All the Notes or None* (hard) | several files must change together, and the power can fail at any step | other interface; adapted by hand 10 of 15 |
| *Which Team Owns This File?* (easy) | *Teams Keep Moving Folders* (hard) | claims change while the numbers are read | other interface; adapted by hand 14 of 15, too slow |
| *The Smallest Set of Tests* (hard) | **none** | run times, faults noticed twice, shared setups and more tests were considered | each only widens what the solution already keeps |

The author wrote the first three. The last two rows are answers of separate agents that got only the prompt the app shows for *Ask for a harder version*. The last one judged by reasoning and timed no variant.

### Checks

| Check | Result |
|---|---|
| Validation of the four | all pass. Small faults planted in the reference: 43/43, 44/45, 21/21 and 46/46 noticed. The one left changes nothing |
| Blind solving of the first three, from the statement only | accepted at the first try; tempting simpler designs refused |
| Attack on the first three | no reference was wrong and no correct design was refused, but **14 wrong programs were accepted**. Cases were added and two promises made precise (at most 200 tasks and files, names never empty). What is still wrong under the final statement is refused. The new cases were not attacked again |
| Reference of the fourth against brute force | 135,674 random histories agree. It was not solved blind or attacked |
| All 16 examples into an empty library at once | added, none refused |
| Independent review of the code | found that deleting an original during a request blocked every later request. Fixed, with a test |

### In the running app

Done in a browser with the real server, sandbox and database:

1. Solved *Who Waits for Whom?*; the harder version and a different problem were offered.
2. *Start from my solution*, submitted unchanged: refused, 7 of 19 cases at that time. The original stayed solved, the concept stayed *solved alone* with the same review date, and the first page suggested a different problem.
3. Pressed *Ask for a harder version* on *Which Team Owns This File?*. An agent published one, and the page showed it with its reason. Solved it with a solution other than the reference: 15 of 15.
4. Did the same for *The Smallest Set of Tests*. The agent answered that there is none; the reason is on the first page and at the exercise, beside a different problem.

*Which Team Owns This File?* and *The Smallest Set of Tests* were solved through the HTTP interface, not by typing. The agents were given the prompt by hand; **the shipped Claude Code and Codex adapters were not started for this kind of request**.

### Agents that were not asked for it

Three Sonnet agents got the app's ordinary prompt for a practice session, each with an empty library for one repository. All three published the original first and then settled it, without another request.
They were not told what was being tested, but two of their reports mention this requirement, so they may have known of it. Three runs show that the workflow carries it, not how often it happens.

| Repository | Original | Settled | Our reading |
|---|---|---|---|
| CodeProbe | *The Clock That Waits for You* (easy) | complete: repeating or many more timers keep the same loop | convincing |
| ChessProbe | *The Answer Sent Twice* (easy) | *A Point for Every Answer* (medium): each answer now also earns a point in another record, and calls can fail | strong: the insert that solved the first one is what now loses the point |
| simple-mq | *A Queue With Limited Room* (easy) | *Processes That Die Midway* (medium): a process can be killed between two calls | good for whoever counted places; mostly solved already for whoever used numbered places |

Both pairs passed every check. They were read by us, not solved blind or attacked, and are not among the examples. The runs took 1.5 to 4 minutes; the two with a harder version used 10 to 25 % more tokens than the one without.

Of the 22 exercises that existed before, five are judged. The other 17 have no decision, and we did not guess: the app says so and offers to ask.

## Limits

- Validation runs only the original's *reference* on the new cases. Another correct design for the original may already pass. The guide asks authors to think of those.

- Whether a change is worth it is an agent's opinion. Three of five agents found a harder version. That is far too few for a rate, and agents may lean towards producing something.
- If the interface changes, CodeProbe cannot run the earlier solution on the new cases. It warns, and the author must add the earlier design as a wrong solution.
- *Hard* is the author's label. The blind solver thought two of them were medium.
- Older copies of CodeProbe refuse files with `harder` or `no_harder`.

## Not built

Levels, authored series and progress bars; hiding or locking harder versions; a separate system for writing them; automatic judging of whether one is worthwhile; links for "related" and "transfer"; a check that rule names carry over; a mastery score.
