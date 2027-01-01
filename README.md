# Computer Algebra Survey

How well do computer algebra systems handle the problems that people really bring to them? This survey collects such problems
from forum questions, mailing lists, and test files, writes them in one form, runs each system on them, and checks the
answers by mathematics rather than by comparing text.

**This is 2027.1-draft.** It holds 55 problems that were picked by hand to try out the form and the checker, and results for
two systems. They are a trial, not success rates, and they say nothing about how systems compare. A larger collection, drawn
at random, comes next.

We also write two of the systems, Bela and Verin, and we repair what this survey finds in them. Every problem is public, so any
other system can use them in the same way. [RULES.md](RULES.md) says more about that, how answers are judged, and how to object.

## Run it

You need Python 3.11 or later, on macOS or Linux. The first run installs the system into `.environments/`.

```sh
python3 survey.py run bela               # every problem
python3 survey.py run bela --only P0007  # one problem, or one topic
python3 survey.py page                   # writes site/index.html
python3 survey.py check                  # checks the records, the checker, and the stored results
```

| System | Adapter | Results in this draft |
|---|---|---|
| Bela 0.1.8 | `run bela` | yes |
| Verin, commit b5702186f | `run verin --python PATH`, with a package you built | yes, from a debug build, so its times aren't shown |
| SymPy 1.14.0 | `run sympy` | not yet |

## What is where

| Folder | Contents |
|---|---|
| `problems/` | one JSON file per problem, by topic |
| `schema/` | the form of a record, and what topics and difficulties mean |
| `checker/` | the expression trees, their numeric values, and the verdicts |
| `systems/` | one adapter per system, with its exact version |
| `results/` | one file per edition, system, and version: every answer, verdict, and reason |
| `site/` | the result page; open `site/index.html` in a browser |
| `tests/` | what `survey.py check` does; for example, it spoils right answers, and the checker has to refuse them |

## A record

`wanted` says in words what the author was after. `problem` holds the question, `symbols` the domain and sign of each letter,
`ways` the steps to run, `check` how an answer is checked, and `source` the link. Expressions are trees: an integer, a symbol, or
`[head, argument, ...]`. Nothing in them is evaluated or reordered, because `1/0` or `sqrt(x^2)` is often the point of the question.

## Known weaknesses

- One reader converted and labeled the problems. Some fit two topics; a definite integral that is a Laplace transform is an example.
- Who asked is almost never stated: it is unknown for 54 of the 55 problems.
- No problem here belongs to special functions, and only one to exact numbers.
- Completeness is checked only where the full set of solutions is known.

## License

The code is under the [MIT License](LICENSE). The problem records and results are under [CC BY-SA 4.0](problems/LICENSE.md). The originals that the records link to keep their own licenses.
