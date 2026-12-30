# Topics and similar problems

## Words

| Word | Meaning |
|---|---|
| **Topic** | a name a person could search for, the same for all sources: *Leases*, *Pagination*. The list is [codeprobe/topics.json](../codeprobe/topics.json) |
| **Concept** | one mechanism in one source, with the failure it prevents. It lives in the source's concept map and drives evidence and review |
| **Area** | a part of one source: a module, a chapter |

"Pattern" and "skill" are not levels of their own. A pattern with an established name is a topic; what somebody can do shows in their history.

## How others do it

| Source | What was used |
|---|---|
| LeetCode (looked at in a browser, without an account) | a flat list of topics with counts; several per problem; each opens a list; on the problem page topics, hints and similar questions are folded; similar questions are titles without a reason |
| [Exercism](https://exercism.org/docs/building/tracks/concept-exercises) | exercises name the concepts they teach and need |
| [Azure patterns](https://learn.microsoft.com/en-us/azure/architecture/patterns/), [microservices.io](https://microservices.io/patterns/index.html) | established names for system problems; one line for each |
| [Google SRE book](https://sre.google/sre-book/table-of-contents/) | names for reliability topics |

Codeforces and NeetCode could not be read properly and were not used.

## Decisions

**A fixed list instead of free words.** Before, each concept named an "idea" in its own words, and only the first concept's idea was shown. There were 22,
such as "One winner" or "Trying again": they named an outcome or a theme, nobody would search for them, and one label covered several skills. All were split or renamed.
The list is a file; a new topic is one entry, added when an exercise needs it. An empty topic is noise.

**A topic must be necessary.** Each names the rules of the exercise that cannot be met without it (`because`). That is what stops tags from decorating, and a learner sees it after the solution.

**Folded on the problem page, open everywhere else.** Choosing the approach is part of the problem. In mathematics, pupils who had to choose the method themselves
did better a month later ([Rohrer and Hartwig](https://www.unh.edu/teaching-learning-resource-hub/sites/default/files/media/2023-06/itow-spaced-and-interleaved-mathematics-practice-rohrer-hartwig.pdf)).
That a visible tag takes this choice away is our inference; nothing we read tested it on programming problems. One click opens the topics, and nothing depends on it.
The library table therefore has a topic filter but no topic column.

**Similar means the same reasoning, and says why.** Five kinds: the same idea elsewhere, the same idea with fewer cues, a neighbouring idea, a contrast, a combination.
The reason is visible before solving, so it says what to compare, never how to solve. A pair is stored once and shown on both sides. Nothing is calculated:
shared words or a shared topic do not make two problems similar. *Try Every Choice* and *The Smallest Set of Tests* both sound like "try everything", but one lists the runs of an unknown program and the other looks for a minimum. That pair was rejected, like 17 others.

**Similar is not harder.** A harder version is the same problem in a harder world and stands under *Go further*. A similar problem is another problem. The two never overlap; validation refuses it.

## Known weaknesses

- One agent assigned the topics of the 98 exercises in the author's library; four others then judged the 208 assignments and 45 of the pairs. They called one pair clearly wrong (it joined an exercise with its own variation) and about 20 entries debatable. Three pairs were dropped, four got another kind, four a new sentence because the old one gave away the idea, and two exercises a further topic. The other debatable ones stayed.
- Algorithms are thinly covered: the sources are backend systems.
- "Fewer cues" is hard to judge without solving both.
