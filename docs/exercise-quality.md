# Exercise-quality rubric

Validation says that an exercise is consistent and its tests discriminate. It says nothing about whether a person can understand it or learns from it.
This rubric covers that. Score each row 1, 3 or 5; **the lowest row counts, not the average**: a beautiful explanation does not repair an unclear statement.

| Row | 1 | 3 | 5 | Evidence that counts |
|---|---|---|---|---|
| **Clear on first read** | the reader cannot say what to build | clear after rereading; one rule needs guessing | one read gives the situation, the task and every method's contract | a reader without the source restates it, and lists every question they had |
| **Fair** | a hidden case checks something unstated, or a correct design fails | everything is stated, but one rule is easy to miss for the wrong reason (buried, only in a constraint) | every failure can be traced to a sentence the learner could have applied | blind solutions: was a failure a mistake in reasoning or a gap in the text? |
| **Examples help** | they contradict or only show the trivial case | consistent, but the reader must work out why | each shows a rule in action and says why the result is so | can the reader predict each result from the text, and does the note add something? |
| **Right thing is hard** | the time goes to decoding or syntax | the concept decides, with side rules that cost time | the only real difficulty is the concept | what did solvers spend their time on? |
| **Honest level** | off by a level | arguable | fits the definition in the guide | attempts and mistakes of several solvers |
| **Not given away** | the text or a hint dictates the solution | one part is transcription | only behaviour is described | does each sentence turn into one line of code? |
| **Failure teaches** | "wrong answer" | shows the case | shows the case, the broken rule in words, and where the state went wrong | read the feedback of a real wrong submission: is the next step clear? |
| **Worth it afterwards** | only code | says why it works | why, what goes wrong otherwise, the alternatives and their price, and how to recognise it elsewhere | can the reader name another place where the idea applies? |

A 1 anywhere: do not publish. A 3 in *clear* or *fair*: repair first, because every other row depends on them.

The rows "clear", "fair" and "failure teaches" cannot be scored by the author. They need somebody who has not seen the solution. An AI reader finds
gaps and contradictions; it does not get tired, bored or discouraged, so it proves little about how the exercise feels.
