# Rules

These rules are part of an edition. They are fixed before an edition is frozen, and they don't change while it is current.

## Who we are

This survey is made by the authors of two of the systems in it, Bela and Verin. That is a conflict of interest, and we can't
remove it, only make it visible: every problem, adapter, answer, and verdict is in this repository, and anyone can repeat a
run with one command. Our systems get no rule of their own. Where a rule or a problem seems to favor them, please
[open an issue](https://github.com/Sharom-Labs/computer-algebra-survey/issues).

We use the survey to make Bela and Verin better. Every problem is public, and we repair what the survey finds in our two
systems. So over time, their results show what has been repaired, not how they would do on problems they have never met.
What we offer in return is breadth: as many real problems, from as many sources, as we can collect. The same problems are
there for the authors of every other system.

## Problems

- A problem comes from something a person wrote: a question, a message, a notebook, a script, a test, or a textbook.
  We write it down in the survey's own form and link to the original. We don't copy the original's text. Its license, if it
  states one, and a hash of the converted part are in the record.
- Each problem has a permanent id, which is never used for another problem. `since` names its first edition. A problem that
  is withdrawn keeps its file, with `until` and the reason.
- If the author's way makes the problem harder than it is, the record has that way and a better one. They are run and
  reported separately, because they measure different things: how much help a clumsy question gets, and what a system can do.
- Programs found on the internet are never run.

## Running

- Every way runs in a fresh process, with at most 60 seconds of processor time, 3.5 GB of memory, and 1,500 seconds in all.
- An adapter calls a system the way its documentation recommends, with the assumptions that the problem states. It may not
  contain anything that is made for a particular problem.
- A result file names the edition and its hash, the system's exact version, the adapter's hash, the kind of machine, and the date.

## Judging

Answers are never compared as text. The checker puts solutions into the equations, differentiates antiderivatives, puts
functions into differential equations, multiplies inverses back, and compares values and regions. It uses 40 digits, at up to
12 points that satisfy the assumptions, and at the special values that a problem lists.

| Verdict | Meaning |
|---|---|
| right | Agrees at every point. This is strong evidence, not a proof. If the full set of solutions isn't known, the verdict says that completeness wasn't checked. |
| as asked | Right for the question as the author put it, which isn't the one that was meant. |
| generic | Right except at special values, which the answer doesn't mention. |
| incomplete | Every solution given is one, but some are missing. |
| wrong | There is a point that shows it, and the verdict names it. |
| undecided | The checker can't tell. |
| no answer | Returned unevaluated, unsolved, not simplified, not offered, or stopped with an error. |
| too slow | Reached a limit. |

"There is no solution", "there is no limit", and "no formula was found" are right answers where they are true.

## Reporting

- Results are shown per topic. There is no overall winner. If topics are ever averaged, each one counts the same.
- Results of different editions are never put into one table.
- A hand-picked collection is not a sample. Until an edition is drawn at random, its counts are not success rates, and every
  page that shows them says so.

## Editions

An edition is named by year and number, such as 2027.1. Freezing it fixes the problems, the schema, the checker, and these
rules, with one hash over all of them (`python3 survey.py hash`). Before that it is a draft, and anything may change.

After a freeze, corrections go into the next edition. There is one exception: if a verdict was wrong, we publish a dated
correction that says what was wrong, and recalculate the stored answers openly. Adapters can be corrected at any time, because
each result names the adapter it was made with.

## Objections

Authors and users of any system can correct its adapter, or contest a problem, a verdict, or a label, with an issue or a pull
request. We answer in public. If we disagree, the objection stays linked from the problem. A correct objection is applied
even if it makes our own systems look worse.
