# Computer Algebra Survey

How well do computer algebra systems handle the problems that people really bring to them? This survey collects such problems
from forum questions, mailing lists, and test files, writes them in one form, runs each system on them, and checks the
answers by mathematics rather than by comparing text.

**This is 2027.1-draft.** Problems are added before every system has run them; the [progress page](https://sharom-labs.github.io/Computer-Algebra-Survey/)
says how many there are, and which have run. Some were picked by hand, some written for their topic, and some drawn at random from real programs. The
results so far are a trial, not success rates, and they say nothing about how systems compare.

We also write two of the systems, sympy-Bela and Verin, and we repair what this survey finds in them. Every problem is public, so any
other system can use them in the same way. [RULES.md](RULES.md) says more about that, how answers are judged, and how to object.

## Run it

You need Python 3.11 or later, on macOS or Linux. The first run installs the system into `.environments/`.

```sh
python3 survey.py run bela               # every problem
python3 survey.py run bela --only 7      # problems or topics, with commas between them
python3 survey.py page                   # writes the pages in site/; installs nothing
python3 survey.py check                  # checks the records, the checker, and the stored results
```

| System | Adapter | Results in this draft |
|---|---|---|
| sympy-Bela 0.1.8 | `run bela` | yes |
| Mathematica 15.0.0 | `run mathematica`, with your own Mathematica or Wolfram Engine | yes |
| Verin, commit b5702186f | `run verin --python PATH`, with a package you built | yes, from a debug build |
| SymPy 1.14.0 | `run sympy` | yes |
| Maxima 5.50.0 | `run maxima` | yes |
| FriCAS 1.4.0 | `run fricas` | yes |

## What is where

| Folder | Contents |
|---|---|
| `problems/` | one JSON file per problem, by topic |
| `schema/` | the form of a record, and what topics, origins, and difficulties mean |
| `checker/` | the expression trees, their numeric values, and the judgment of answers |
| `systems/` | one adapter per system, with its exact version |
| `results/` | one folder per edition, system, and version, with one file per topic: every answer, with what we found and why |
| `site/` | two pages: `index.html` shows the progress, `results.html` every answer. The problems and answers are in `topics/`, one file per topic, which the pages load when a topic is opened. They are also [on the web](https://sharom-labs.github.io/Computer-Algebra-Survey/) |
| `tests/` | what `survey.py check` does; for example, it spoils right answers, and the checker has to refuse them |

## A record

`wanted` says in words what the author was after. `problem` holds the question, `symbols` the domain and sign of each symbol,
`ways` the steps to run, `check` how an answer is checked, and `source` the link. Expressions are trees: an integer, a symbol, or
`[head, argument, ...]`. Nothing in them is evaluated or reordered, because `1/0` or `sqrt(x^2)` is often the point of the question.

## Known weaknesses

- One reader converted and labeled the problems. Some fit two topics; a definite integral that is a Laplace transform is an example.
- Who asked is almost never stated: it is unknown for nearly every problem.
- Programs drawn at random fill only algebra, calculus, and ODEs; the problems of the other topics were chosen or written for them.
- Completeness is checked only where the full set of solutions is known.

## License

The code is under the [MIT License](LICENSE). The problem records and results are under [CC BY-SA 4.0](problems/LICENSE.md). The originals that the records link to keep their own licenses.

Many problems come from questions by users of Stack Exchange, credited at the links.
