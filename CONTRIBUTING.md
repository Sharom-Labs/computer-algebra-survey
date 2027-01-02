# Contributing

**An objection** to a problem, a judgment, or a label: open an issue with the problem's id, and say what the right answer is and why.

**A correction to an adapter**, above all from people who know that system well: change `systems/<name>/`, run
`python3 survey.py run <name>`, and send the adapter together with the new results. Nothing in an adapter may be made for a particular problem.

**A new system**: add a folder in `systems/` with

- `system.json`: name, exact version, link, and how it is installed;
- `adapter.py`: reads a job as JSON from standard input, and writes one line of JSON. In Python, `systems/shared/worker.py` does
  that part, and the adapter only translates expressions and operations. A call that is missing in the adapter raises
  `NotImplementedError`, which is a gap of the survey. Only if the documentation confirms that the system has no such ability, raise `NotOffered` with the place where you read it.

**More operations or functions**: one file per area of mathematics in each of these folders, with the same name, so that several
people can add areas at the same time:

- `schema/operations/`: what may be asked, and what it means;
- `checker/kinds/`: functions with their values, and ways to check an answer (see `checker/extend.py`);
- `systems/mathematica/areas/`, `systems/shared/areas/` (everything with SymPy's interface), and `systems/verin/areas/`: the calls.
  The comment at the top of each adapter says what such a file may define. Each operation uses the call that the system's
  documentation recommends, and is the same for every problem;
- `tests/areas/`: a function `faults()` that returns a list of texts.

Topics are in `schema/sections.json`. Results are stored with one file per topic. After a merge, run `judge`, `check`, and `page`. `judge` and
`check` work on several topics at once and leave out what passed before with the same code, record, and answer; `--all` repeats everything.
`run` starts where it was stopped, and two runs of one system can work on different topics at the same time (`--only integrals`).

**Before a system's answer is published as wrong**, whichever system it is, someone runs the exact call by hand, in the form that its documentation
gives and without the settings of our adapter, and checks the answer with numbers that don't come from our checker.
The call and the numbers go into `confirmed.json` beside the results; without them, the result says "not confirmed yet" and doesn't count yet. Run `judge` after adding them. Several "wrong"
answers turned out to be ours.

With many answers, start with `python3 survey.py doubts`. It puts those that wait for a look into groups that probably have one cause: the
same operation, the same way of failing, and the same functions in the answer. Look through a group, repeat one by hand, and note
the others as the same with `python3 survey.py confirm SYSTEM "2178 direct" 2177 2180`. The page then shows the repeated call beside them.

**A problem**: it has to come from something a person really wrote, with a link. Use your own words, not the author's text,
and leave out people's names. Add how an answer can be checked. New problems go into the next edition.

Before you send anything, run `python3 survey.py check`.
