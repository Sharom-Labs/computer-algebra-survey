# Changelog

## 2027.1-draft

Not frozen; anything may still change.

- A problem of code generation counts as right only if the code is right in every language that the system offers. Before, only the code in C counted.
- Of an answer with more than 100,000 characters, only the beginning, the length, and the hash are stored, with its verdict.
- The pages load the problems of a topic when it is opened, find a problem by its number, and show the problems drawn at random and those picked by hand apart.
- Problems from 10000 on are converted by programs, drawn at random, and have a limit of 20 seconds of processor time.
- `check` and `judge` work in parallel, on what changed since it last passed. `check --all` repeats everything.
- 55 problems, 1 to 55, picked and converted by hand from programs written for SymPy, Maxima, REDUCE, FriCAS, Mathematica, Maple, and Sage.
- 26 partial differential equations, 56 to 81, chosen for their topic.
- 238 problems between 82 and 326, drawn at random from programs for eight systems.
- 184 problems of algebra, number theory, counting, recurrences, logic, and optimization (1000 to 1183); 160 of differential equations, mechanics, and geometry (from 3000); 287 of calculus and probability (2000 to 2286); and 92 of practical features (4000 to 4091).
- Correction: Mathematica's answer to 3.2.61 was listed as wrong for a short time. The mistake was ours: our adapter set assumptions about the variables for the whole session. Asked as its documentation says, Mathematica is right.
- An answer that isn't right is asked for again in other documented ways, and the results show each call to Mathematica.
- "Wrong" stands only after someone has repeated the call by hand, for every system; until then the result says "not confirmed yet" and isn't counted. The progress page says how many there are.
- Every number in the tables is out of all problems of its row, for every system, and each problem counts once. What the survey hasn't run or can't judge yet stands in parentheses, and is the purple part of the bar, for "unknown".
- Topics, titles, and texts use the usual words of mathematics, such as symbol, parameter, and integer. 1.7 is now "Matrices" and has products, powers, inverses, determinants, ranks, and functions of matrices; 1.5 has linear systems, eigenvalues, decompositions, and null spaces.
- Topics 0.5 to 0.12 have an answer in words for each system, from a fixed list with written rules, instead of a score. Their problems are the evidence.
- "Loses accuracy" is a label of its own, right in part, for numeric functions and generated code that compute the right formula and lose digits by rounding.
- A refusal is never wrong: a system that declines a question which has an answer "says it can't".
- Notes on results that are left out begin with "missing:", so that nobody takes them for the answer.
- Two corrections to the checker, both in favor of a system: a case that a system leaves unsolved was read as "no solution", and a condition on very small numbers, such as a coefficient of 10^-14 that isn't 0, was taken for one on 0.
- Both pages let a reader choose which systems their tables show. The choice is part of the address.
- "No solution" has dropped a condition where there is a solution for special values of the parameters. Seven problems say so now (1.3.96, 1.3.103, 1.3.109, 1.3.196, 1.5.95, 1.5.102, and 1.5.296); before, this answer counted as right there.
- The checker takes any right continued fraction, not only one form, takes terms smaller than every power in an expansion, and allows for the rounding of large numbers in solutions of records with a tolerance. A compiled function that stops with an error at some points, and is right at the others, is right in part; before, it was wrong.
- SymPy 1.14.0, Maxima 5.50.0, and FriCAS 1.4.0 have now run every problem, and their wrong answers were repeated by hand.
- A solution that is right only where an equation without any unknown holds, and doesn't say so, is a dropped condition. If that equation can never hold, the answer is wrong.
- Mathematica's `Solve` is asked a second time with `MaxExtraConditions -> All`, the option for solutions that need a condition on the parameters.
- The text of 2.2.2040 says 0 < x < 1. The record always had a positive x, and every system was told so, but the text only said x < 1.
- The list of results shows what every system is told about the symbols of a problem.
- A product that was to be expanded is checked for being expanded, also in the four problems that were converted by a program.
- 480 more problems (10000 to 10480), converted by program from questions and published programs, and drawn at random. Mathematica, sympy-Bela, and Verin have run them.
- Mathematica's expansions at a number ask for more terms, because powers with the coefficient 0 count as terms there. An imaginary part that is 0 to all its digits no longer spoils a decimal answer. SymPy's `exp_polar` is read after `unpolarify`.
- Every name in a question has to be among its symbols or functions, and `check` says so if it isn't.
- 54 of the 480 problems from 10000 to 10480 are withdrawn, because our converter had taken only a part of what the original asks, or had left a name standing as an unknown: 10003, 10013, 10014, 10017, 10018, 10019, 10023, 10027, 10030, 10032, 10034, 10039, 10043, 10044, 10045, 10046, 10061, 10169, 10183, 10199, 10206, 10348, 10355, 10356, 10357, 10363, 10364, 10376, 10391, 10396, 10397, 10400, 10402, 10403, 10404, 10405, 10408, 10410, 10411, 10425, 10426, 10427, 10428, 10429, 10445, 10446, 10447, 10448, 10449, 10451, 10452, 10454, 10462, 10470. Their files stay, with the reason; their numbers aren't used again.
- A problem may be in the survey before anyone knows its right answer. It is "not settled" for every system, until independent systems agree or someone finds the answer. `survey.py settle` looks for agreement. To simplify without a stated goal is judged by numbers and by the shortest correct answer of any system.
- Mathematica has now run every problem, also those of calculus and probability, and those about several cores.
- Mathematica has now run the 238 problems drawn at random.
- The checker judges each part of a general solution alone as well, tests families at values that their own conditions allow, and measures rounding against the size of the terms.
- Mathematica has now run the practical features, except what the table says.
- Mathematica has now run all problems of differential equations, mechanics, and geometry.
- Verin has now run all 238 problems drawn at random.
- A family of solutions with free parameters that is allowed only for some of their values, and doesn't say so, is a dropped condition, no longer wrong.
- Problems go in before every system has run them. "Not run yet", "not supported by the survey yet", "not offered", and "no answer" are kept apart; only the last two count, and the progress page lists the gaps of the survey.
- Further practical features: parallelism, speed (empty until a dedicated timing run), size of expressions, saving and loading, showing steps, and units. Further topics in the other areas.
- Mathematica runs up to 25 problems in one kernel, which is cleared between them; whatever isn't right is repeated in a fresh kernel.
- Adapters, kinds of checks, and operations can be added with one file per area, and results are stored with one file per topic.
- The checker, and adapters for sympy-Bela, Mathematica, Verin, and SymPy.
- Numbers by area, topic, and problem, such as 2.2.3, instead of P0003.
- Area 0 is for practical features. It has tables with facts about each system, and with counted facts about its functions; neither gives points.
- Topics and origins are two independent directions, in one table (`schema/sections.json`).
- Separate fields for each answer (outcome, correct, complete, conditions, form, claims) instead of one verdict, and no times.
- Two pages: the progress and every answer.
- Trial results on the first 55 for sympy-Bela 0.1.8, Mathematica 15.0.0, and Verin at commit b5702186f.
