# From source to concepts: audit, and why Graphify is not used

Done on 2026-12-29 with ChessProbe `66f8a39` and CodeProbe `9655c22`. *Seen* means read or run, *inferred* means concluded.

## Why ChessProbe gave few concepts

It did not, for its size: 23 concepts on 366 code files is 6.3 per 100 files. But the map was incomplete.
A second reader wrote 72 candidates from the source before opening the saved map:

| Outcome | Candidates |
|---|---|
| Already in the map | 24 |
| A variant of a mapped concept | 10 |
| Missed; merged into **16 new concepts** | 22 |
| Rejected: product detail, one rule, not testable here | 16 |

So 23 becomes 39. Concepts are lost between code and map (16 of 39), hardly between map and exercise (2).

What is known about the cause:

- The strongest misses are about **two parts together**: rows inserted in different orders by two imports, a mark set after the read it protects,
  a slot held while waiting, a full queue in front of saved work, browser data that outlives a change of user. Seen.
- They are not in unread corners. 8 of the 16 cite a file that the map already cited. Seen.
- The first map had exactly 15 concepts, and the guide of that time said "expect 5 to 15". The limit probably stopped the search. Inferred; the session's transcript was not available.
- The map had no areas, so coverage could not show what was never looked at. Seen. It explains only part of the misses.

In CodeProbe 4 concepts were missing. That reading was not blind: the map had been seen.

A third reader then checked the 16 against the code: 9 were right as written. One overlapped an older concept, one said that a bad clock reading discards the game when it discards only its move times,
and five were too broad or slightly wrong in their wording. Seven summaries are corrected; none was dropped.

The same agent wrote and judged the candidates. This is a second opinion, not the truth: the first map also had four concepts that the second reader overlooked.

## What was changed

- The guide asks what happens **between** the parts, after the parts have been read. That paragraph was written after seeing the misses, so it was tested on code it was not made for:
  two fresh agents mapped the same unmapped service, one with it and one without. The first found about a fifth more; roughly three of the additional concepts
  are interactions between parts, and most others are small operational rules. One run each: a hint, not proof. The paragraph costs nothing, so it stays.
- The maps of ChessProbe and CodeProbe were extended and given areas.
- No new field, relation or tool. Relations beyond `prerequisites` would not have shown any of the misses.

## Graphify

[Graphify](https://github.com/safishamsi/graphify) 0.9.100 builds a graph of a repository's symbols with tree-sitter. It ran here without a model, with the network
denied: ChessProbe in 10.9 s (10,445 nodes), CodeProbe in 1.4 s (751). Its optional labels need a model and an API key; they were not tested.

Yardstick: the 16 missed concepts and 8 known ones. Ten neutral questions were written before any output was read.

| Instrument | Missed (16) | Known (8) |
|---|---|---|
| Graphify: a symbol of the concept among the 50 best-connected nodes | 0 | 0 |
| Graphify: named in the answers to ten questions | 5 | 3 |
| `grep` for words about locking and failure: file in the first 30 | 9 | 7 |
| `git log`: file in the 30 with most fix commits | 4 | 2 |

The rows do not measure exactly the same thing: Graphify is counted by symbol, the other two by file. By file, Graphify's ten answers reach 12 and 7, but they name about 250 files.

**Decision: not integrated.** The best-connected nodes are entities and plumbing. A path between the two halves of a concept says "A calls B", not what goes wrong.
The code still has to be read, and then the graph adds a dependency and a second thing to keep up to date. An agent that wants it can run it by itself.
Not tested: an agent that steers it with follow-up questions, and the model-made labels.

Two home-made rankings were tried on the same yardstick and dropped too: uncited files by size, fixes and keywords (2 of the first 20 held a new concept),
and files changed together in fixes (3 of the first 20 pairs).

## Where concepts are lost

Done on 2026-12-30, after the maps had been extended.

- **Between code and map**, as before. Of the 16 missed concepts 13 have a file that no concept cited, so reading more would have helped; 3 sit entirely in files that were cited, so counting files cannot show them.
- **Listing the largest uncited files of each area does not help.** Five for each area would have led to 6 of the 16; five random ones lead to 5.3 on average. With ten it is 12 against 8.9, for 119 files. It was not built.
- **A second reader without the map does help.** The step was repeated on another source, in areas marked `partly`, and again found concepts that the map lacked. It is now in the guide.
- **It helped once more with areas marked unread or `partly`.** A reader without the maps listed 199 candidates for ChessProbe and CodeProbe. Nearly all were known already or too small; 9 and 5 became new concepts after their code had been checked.
- **Nobody was told about unread areas.** They were only in `coverage`, while an agent in a practice session reads the brief. The brief names them now.
- **Between map and exercise** little is lost: a concept without an exercise nearly always says why.

## What stays open

- Algorithms that stand alone (a ranking, a derived duration) are found only by reading.
- No count shows a rule that was missed inside a file already cited.
- `explored` is what the agent says about itself.
