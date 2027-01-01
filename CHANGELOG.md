# Changelog

## 2027.1-draft

Not frozen; anything may still change.

- 55 problems, 1 to 55, picked and converted by hand from programs written for SymPy, Maxima, REDUCE, FriCAS, Mathematica, Maple, and Sage.
- The checker, and adapters for sympy-Bela, Mathematica, Verin, and SymPy.
- Numbers by area, topic, and problem, such as 2.2.3, instead of P0003.
- Area 0 is for practical features. It has tables with facts about each system, and with counted facts about its functions; neither gives points.
- Topics and origins are two independent directions, in one table (`schema/sections.json`).
- Separate fields for each answer (outcome, correct, complete, conditions, form, claims) instead of one verdict, and no times.
- Two pages: the progress and every answer.
- Trial results for sympy-Bela 0.1.8, Mathematica 15.0.0, and Verin at commit b5702186f.
