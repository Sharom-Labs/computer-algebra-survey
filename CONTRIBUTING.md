# Contributing

**An objection** to a problem, a judgment, or a label: open an issue with the problem's id, and say what the right answer is and why.

**A correction to an adapter**, above all from people who know that system well: change `systems/<name>/`, run
`python3 survey.py run <name>`, and send the adapter together with the new results. Nothing in an adapter may be made for a particular problem.

**A new system**: add a folder in `systems/` with

- `system.json`: name, exact version, link, and how it is installed;
- `adapter.py`: reads a job as JSON from standard input, and writes one line of JSON. In Python, `systems/shared/worker.py` does
  that part, and the adapter only translates expressions and operations. An operation that the system doesn't have raises `NotImplementedError`.

**A problem**: it has to come from something a person really wrote, with a link. Use your own words, not the author's text,
and leave out people's names. Add how an answer can be checked. New problems go into the next edition.

Before you send anything, run `python3 survey.py check`.
