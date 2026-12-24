# What we learned from LeetCode, TenX and studies

Read on 2026-12-23. **Seen** = looked at directly. **Reported** = somebody's account or an abstract. **Reading** = our interpretation.
**So** = what CodeProbe does with it.

## LeetCode

Pages opened without an account: [LRU Cache](https://leetcode.com/problems/lru-cache/), [Two Sum editorial](https://leetcode.com/problems/two-sum/editorial/),
[Print in Order](https://leetcode.com/problems/print-in-order/), [Design Bounded Blocking Queue](https://leetcode.com/problems/design-bounded-blocking-queue/),
[LeetCode 75](https://leetcode.com/studyplan/leetcode-75/). The problem list, the help centre and two forum threads refused automated access. Running, submitting and
progress need an account, so **their failure display, submission history and progress pages were not seen**.

| Seen | Reading | So |
|---|---|---|
| LRU Cache: one bullet per method, each giving effect, return value and the missing case ("otherwise return -1") | the contract can be looked up while coding; no rereading of prose | statements give each method its own bullet |
| Its example narrates the state after every call: `cache is {1=1, 3=3}` | the example teaches the rule; it does not only confirm a result | every example needs an explanation; now enforced |
| Two Sum editorial: three approaches, each with idea, code and cost | comparing approaches is the lesson, not the final code | explanations name the tempting alternatives and what they cost |
| Similar questions with difficulty, under the problem | the next step is offered where the reader is | next step after solving |
| LeetCode 75: 21 named groups, mostly easy before medium | an order removes a decision | a suggested path |
| Print in Order: a commenter says people wrongly start threads themselves; another cannot see the functions they must call; another asks why 36 cases for 6 orders | even a tiny concurrency task fails when the *harness* is unclear | say who runs things at the same time and what the learner must not do |
| Bounded Blocking Queue is behind a subscription | | |
| "75 Online", weekly ranking, badge, acceptance rate, companies | motivation and interview signals; tell nothing about one person's ability | not copied |

Criticism (**reported**): a [challenge author](https://dev.to/mosbat/how-to-not-create-leetcode-challenges-5650) calls poor descriptions with too few examples the worst fault, because correct
work is rewritten after hidden cases reveal an unstated rule, and asks that difficulty come from the problem and not from guessing. Search extracts of forum posts add examples that contradict
the text and unreliable difficulty labels. These are anecdotes.

**Not suitable for CodeProbe:** speed as a goal, rankings, company tags, streaks, percentile runtimes, premium hints, and a syllabus of algorithm patterns.

## Studies

| Reported | Limits | So |
|---|---|---|
| [Hao et al. 2019](https://arxiv.org/pdf/1906.08937): knowing only which test failed did not help enough and may invite guessing; written hints on top of expected/actual showed no effect | read in part; 46 students in one course, five pages | show input, expected, actual **and the rule**; do not invest in more hints |
| [Weinman et al. 2021](https://acelab.berkeley.edu/wp-content/papercite-data/pdf/parsons-chi2021.pdf): completing partly blank code taught patterns better than writing code, and general code writing about as well | read in part; 237 beginners | different forms of work teach different things; writing from scratch is not the only one |
| [Denny et al. 2019](https://doi.org/10.1145/3364510.3366170) and earlier work: novices misread the task, start coding, then cannot use the feedback; solving a test case by hand first helped | search extracts only; beginners | examples that can be worked through before coding |
| Spacing helps in several STEM courses, results differ by course; interleaving is sometimes neutral or negative ([review of nine courses](https://link.springer.com/article/10.1186/s40594-024-00468-5)) | search extracts only | keep spaced reviews; the exact gaps (3, 6, 12 … days) are a guess, not a finding |

No study we found shows that exercises of this kind improve real engineering work. That remains the open question.

## TenX

Material read: briefs and rubrics for week 2, the Sim Hours authoring and grading guides, the harness repository's README, claims and results, the postmortem of the first
Larkspur run and the results of the second. One learner's evidence, partly written by AI tools. Nothing there was changed.

| Seen | Reading | So |
|---|---|---|
| Wednesday's client is solved completely in the brief, with ten worked cases and one followed step by step; Friday's client is new | the strongest idea: worked case first, transfer second, and only transfer proves something | variations count only if something must be worked out again; "where else" in every explanation |
| Rubric rows describe 1, 3 and 5 and name the evidence. A 5 often needs "say what would prevent the miss, and why that would work" | explaining a miss is part of the skill | rubric in [exercise-quality.md](exercise-quality.md); feedback names the broken rule |
| Checks are kept from the builder, and planted bugs show whether checks are weak | same idea as our hidden cases and wrong solutions | kept |
| The authoring guide starts with "what should the solver be able to do afterwards?" | objective before content | first question in our guide |
| Exactly-once effects, unknown outcomes, approvals, change while live, untrusted text | concepts worth practising; several are in the library already | |
| Run 1: all 54 deliveries failed because one stray `n` in line 232 made the app unimportable. Run 2: lost messages from relay failures, unknown response format | effort went to the platform instead of policy or idempotency | small, local, instant exercises; a load error never counts against a concept |
| Both runs scored 55 where the run without an app scored 46, although the first one answered no delivery with the app | a total hides whether anything was learnt | no total score; evidence per concept |
| The debrief said requirements "2,3,5,6,7 not disclosed" without their text | a number without the rule cannot be learnt from | show the broken rule in words |
| Three runs of one scenario | few, expensive attempts discourage experiments | unlimited attempts; only the evidence of help is recorded |

The weak point of TenX for learning was not its difficulty but that the learner often could not tell *which* idea had failed. CodeProbe had the same fault in smaller form.
