# Rules

These rules are part of an edition. They are fixed before an edition is frozen, and they don't change while it is current.

## Who we are

This survey is made by the authors of two of the systems in it, sympy-Bela and Verin. That is a conflict of interest, and we can't
remove it, only make it visible: every problem, adapter, answer, and judgment is in this repository, and anyone can repeat a
run with one command. Our systems get no rule of their own. Where a rule or a problem seems to favor them, please
[open an issue](https://github.com/Sharom-Labs/Computer-Algebra-Survey/issues).

We use the survey to make sympy-Bela and Verin better. Every problem is public, and we repair what the survey finds in our two
systems. So over time, their results show what has been repaired, not how they would do on problems they have never met.
What we offer in return is breadth: as many real problems, from as many sources, as we can collect. The same problems are
there for the authors of every other system.

## Problems

- A problem comes from something a person wrote: a question, a message, a notebook, a script, a test, or a textbook.
  We write it down in the survey's own form and link to the original. We don't copy the original's text. Its license, if it
  states one, and a hash of the converted part are in the record.
- Each problem has a number, such as 2.3.17: area, topic, and problem. The last part is unique in the whole survey, is never used
  for another problem, and is enough to find it. The numbers of areas and topics may still move while an edition is a draft, and
  become permanent when it is frozen; the last part never changes. `since` names its first edition. A problem that
  is withdrawn keeps its file, with `until` and the reason.
- If the author's way makes the problem harder than it is, the record has that way and a better one. They are run and
  reported separately, because they measure different things: how much help a clumsy question gets, and what a system can do.
- Programs found on the internet are never run.

- Each problem has one origin (real world, textbook, contrived, or existing test collection) and one main topic. These two are
  independent of each other. `schema/sections.json` is the table of both.

## Running

- Every way runs with at most 60 seconds of processor time and 3.5 GB of memory. For the problems that programs converted (10000 and
  up), the limit is 20 seconds, except for practical features. Of the 2,362 right answers of three systems to the first 1,125 problems,
  8 took longer than that. Starting a system isn't counted. Waiting isn't counted either; only a run that takes more than 1,500 seconds on the clock is stopped.
- Every way runs in a process of its own. A system whose start takes long may use one process for up to 25 ways, if its adapter
  removes all definitions and clears the caches between them. Then a wrong answer, or none, is repeated in a process of its own,
  and only that one is recorded. This is open to every system; now only Mathematica uses it.
- A run that reaches a limit is repeated once, and only the second one is recorded.
- We publish no times. Times will come only from a run made for that purpose, on a machine that does nothing else, with
  release builds of every system.
- An adapter calls a system the way its documentation recommends, with the assumptions that the problem states. It may not
  contain anything that is made for a particular problem.
- A result file names the edition and its hash, the system's exact version, and the kind of machine; each answer names the adapter's
  hash and the date. In a draft, answers from an older version of an adapter may stand. Before an edition is frozen, every
  problem is run again with the final adapters.

## Judging

Answers are never compared as text. The checker puts solutions into the equations, differentiates antiderivatives, puts
functions into differential equations, multiplies inverses back, and compares values and regions. It uses 40 digits, at up to
12 points that satisfy the assumptions, and at the special values that a problem lists.

An answer can be right in one respect and not in another, so each question about it has its own field.

| Field | What it says |
|---|---|
| outcome | answered; partly answered (a part was left undone); says it can't; returned unchanged; error raised; crashed; time limit; memory limit; not offered, which is the system's, and only if its documentation confirms it; not supported yet, which is ours. A statement that there is no solution or no limit is an answer. |
| correct | yes; no, with the point that shows it; undecided, if the checker can't tell. "Yes" is strong evidence, not a proof. |
| complete | every result; some missing, with one that is missing; not known. |
| conditions | all stated; dropped, with the value where the answer fails; stated but wrong; needlessly narrow, with a point that is left out although the answer holds there; none needed. |
| form | Only counts: the size next to the smallest right form we know, parts left undone, functions beyond the expected ones, root objects, complex numbers in a real answer, and how many of 16 digits are left when the formula is evaluated as it stands. We don't rate the form. |
| claims | What the system itself says: warnings, conditions, or that the answer may not be all. A wrong answer without any of these is counted separately. |
| notes | The reason for each of the above. |

"Dropped" isn't the same as "not correct": the answer holds in general, but not at a special value that it doesn't mention; or
a solution of an equation solves it only for a part of the values of the symbols, and the answer doesn't say for which. What
solves it nowhere is not correct. If the unknowns are integers (or have a sign), and a formula with free parameters solves the
equations, but gives allowed values only for some of the parameters without saying so, that is a dropped condition too; a value
without parameters that isn't allowed is not correct.
The same holds for equations that contain no unknown: a solution that is right only where they hold, and doesn't say so, has dropped a
condition. If they can never hold, it is not correct.
It is always shown. If a system says that there is no solution, and there is one for ordinary values, that is not correct. If there is one
only for special values of the parameters, and the answer doesn't say so, that is a dropped condition.

Size is the number of numbers, symbols, and functions in an expression.

A refusal is never wrong, for any system: a system that declines a question which has an answer "says it can't". Where the question
has no answer, such as a length plus a time, the refusal is right. Code or a numeric function that still contains a function which the
target language doesn't have "says it can't" too.

A numeric function or generated code that computes the right formula, but loses digits by rounding in double or single precision, or gives
0, nan, or inf at extreme inputs, "loses accuracy": that is right in part. At ordinary inputs at least 6 digits have to be right. Wrong are
wrong values at ordinary inputs, wrong formulas, and code that doesn't compile for another reason.

The summary on the pages is the first line that fits:

| Summary | When |
|---|---|
| time limit, memory limit, crashed, error raised, not offered, not supported yet, says it can't | the outcome is that, and it isn't the right answer to the question |
| as asked | not right for what was wanted, but right for the question as the author put it |
| not confirmed yet | correct is "no", and nobody has repeated the call by hand yet, nor one that fails for the same cause; correct is then given as "undecided" |
| wrong | correct is "no" |
| returned unchanged | nothing was done, and the question isn't its own right answer |
| partly answered | a part was left undone |
| not settled | nobody knows the right answer yet |
| not supported yet | the checker can't decide |
| loses accuracy | the formula is right, but rounding costs digits |
| results missing | some results are missing |
| condition dropped | a condition was dropped |
| not simplified | a short form was asked for, and the size is more than 1.5 times the smallest known plus 1 |
| right | none of the above |

The pages show "right" as right; "as asked", "partly answered", "loses accuracy", "results missing", "condition dropped", and "not simplified" as
right in part; "wrong" as wrong; and the rest as no answer, except these. We keep these five states apart:

| State | Whose it is | In the bar |
|---|---|---|
| not run yet | ours: the problem is in the survey, and the system comes later | purple |
| not supported by the survey yet | ours: no call in our adapter, an answer that we can't read, or a check that doesn't exist or can't decide; the page lists them with the reason | purple |
| perhaps wrong, not confirmed yet | ours: our checker calls the answer wrong, and nobody has repeated it by hand yet; the page says how many there are | purple |
| not settled | ours: nobody knows the right answer yet; it says so for every system, also for those that gave no answer | purple |
| not offered | the system's: it has no such ability, and the result says where we read that | gray |
| no answer | the system's: it has the ability, and gave none | gray |

### Problems without a known answer

Most problems have a property that decides an answer: the derivative of an antiderivative, the residual of a solution, or the numerical value of
an integral, a sum, or a limit. For a problem without one (check "agreement"), we look at what the systems answer. If Mathematica and another system, or
three systems without it, give the same, and no system differs, that answer becomes the right one, and the record names the systems. SymPy and sympy-Bela count as one
system for this, since sympy-Bela follows SymPy. If answers differ, someone finds out which is right. Until then the problem is
"not settled" for every system. If a system later differs from an answer that was settled this way, it isn't wrong before someone has looked at it.

We tried this rule on 607 problems whose answer we know. It settled 489 of them, and none with a wrong value. With any two independent systems it would have
settled 492, and one of them wrong: SymPy and Maxima both give 0 for the residue of exp(z - 1/z) at 0 (2.9.2180).

To "simplify" without a stated goal is judged by the question and by length. An answer has to be equal to the question, which numbers decide, and at most
1.5 times as long plus 1 as the shortest correct answer that any system gave. Otherwise it is "not simplified", which is right in part. Such a problem is settled
as soon as two independent systems gave a correct form. If a system finds a shorter one later, that one becomes the measure, for all systems.

Every number on the pages is out of all problems of its row, for every system, so that the numbers of one row can be compared. What is ours
stands in parentheses beside it, and is the purple part of the bar, for "unknown". So each problem counts once for each system: the plain question
counts. Where the author asked in a clumsy way, that way is shown with the problem and isn't counted. If a second way from the
documentation is right, the problem is right. Right, in part, wrong, no answer, and the three states of ours always add up to the number
of problems.

The checker is tested with spoiled answers: a changed value, a missing result, a dropped condition, and a longer form of the
same value. It has to notice each of them.

"There is no solution", "there is no limit", and "no formula was found" are right answers where they are true. The same holds for a
derivative, an integral, a residue, or an expected value that does not exist. Where the value is infinite, "does not converge" is right too.

Before we publish that a system we didn't make is wrong, we read the answer ourselves and look for a mistake in our adapter.

### Answers in words

Some practical topics have no score, because one look at the answer says more: proofs, interrupting, several cores, speed, size, saving,
steps, and units. Each has one question and a fixed list of answers, with a rule for each, in `site/assessments.json`. The highest answer
whose rule is met applies, for every system. An answer rests on the documentation and on our problems of the topic, which run and are
judged like all others, and aren't counted in the subtotal. Speed stays open until all systems are timed on a machine that does nothing else.

### Numbers from compiled functions

A compiled function that stops with an error at some of the points, and is right at the others, is right in part: an error is no wrong
number. If no point gives a number, it is wrong.

### Very long answers

An answer that takes more than 100,000 characters is judged as a whole when the system gives it, and then stored shortened: its beginning,
its length, and its SHA-256 hash, with the verdict. If the checker changes in a way that matters to it, the system has to run again.

### Code in several languages

A problem of code generation asks for C, Fortran, Rust, and JavaScript. These are four questions, not four ways of asking one, so a good
answer in one language doesn't hide a bad one in another. For each system, over the languages that it offers, the problem counts as

1. wrong, if the code in any language runs and calculates something else;
2. unknown, if the survey can't test one of the languages yet;
3. right, if the code is right in every language;
4. right in part, if it is right in a language, or only loses digits there, but doesn't compile or loses digits in another, or there is none;
5. no answer otherwise.

A language that the system doesn't offer doesn't count against it, but the page names it.

### Where the right answers come from

Each record says so in `reference`:

1. **direct**: the checker tests an answer with the problem itself: it puts solutions into the equations, differentiates, multiplies
   back, or calculates the number from the definition. We use this wherever it is possible.
2. **Mathematica**: otherwise its answer is the reference, as long as no other system gives a different one.
3. **derived**: where systems differ, we find out which one is right, and the record says why. We also worked out the answers to the
   problems that we picked by hand.

Before an answer counts as wrong, incomplete, or missing, we look for a mistake of ours, and we ask the system again in the other ways
that its documentation gives, where our adapter knows some. For Mathematica these are: the assumptions for the whole session, none at all,
and the assumptions as an option of the function. The first right answer counts. The results show the call, and what else was asked.
Some problems have a second way of asking, as the documentation of a system writes the question. Each system gets both, and the
second one counts for it if it is right.

Problems are added as soon as their records are checked, and the systems run later. Until Mathematica has run, a reference of
kind 2 rests on our own expectation (`to be run`).

This has a consequence: under 2, a mistake in Mathematica that no other system contradicts stays unnoticed, and counts as right for
it. The page shows how many problems rest on each kind of reference. Anyone can object to an expected answer, and the better
reference wins.

## Reporting

- Results are shown per topic. There is no overall winner. If topics are ever averaged, each one counts the same.
- Results of different editions are never put into one table.
- A hand-picked collection is not a sample. The pages show the problems that were drawn at random and those that were picked by hand
  together or apart, and only the drawn ones can say something about success rates. Until an edition is frozen, no count is a success rate.

## Editions

An edition is named by year and number, such as 2027.1. Freezing it fixes the problems, the schema, the checker, and these
rules, with one hash over all of them (`python3 survey.py hash`). Before that it is a draft, and anything may change.

After a freeze, corrections go into the next edition. There is one exception: if a judgment was wrong, we publish a dated
correction that says what was wrong, and recalculate the stored answers openly. Adapters can be corrected at any time, because
each result names the adapter it was made with.

## Objections

Authors and users of any system can correct its adapter, or contest a problem, a judgment, or a label, with an issue or a pull
request. We answer in public. If we disagree, the objection stays linked from the problem. A correct objection is applied
even if it makes our own systems look worse.
