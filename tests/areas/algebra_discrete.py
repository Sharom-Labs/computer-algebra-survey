"""One right and one wrong answer for each kind of check in checker/kinds/ for algebra, logic, whole numbers, recurrences, and optimization."""
from drafts import read
from report import report
from survey import problems

ANSWERS = {  # id: (right, wrong)
    1029: ('[x + 2*z^3 - 3*z, y^2 - z^2 - 1, 2*z^4 - 3*z^2 + 1]', '[x + 2*z^3 - 3*z, y^2 - z^2 - 1]'),
    1030: ('y^2 - x^3 - x^2', 'y^2 - x^3 + x^2'),
    1055: ('[[6, [[1, -2, 1]]], [3 + 3*i, [[1, 1, 1]]], [3 - 3*i, [[-1, 0, 1]]]]', '[[6, [[1, -2, 1]]], [3 + 3*i, [[1, 1, 1]]]]'),
    1058: ('[matrix([-1, 1, 1, 1], [1, -1, 0, 0], [0, 0, -1, 0], [0, 1, 1, 0]), matrix([1, 0, 0, 0], [0, 2, 0, 0], [0, 0, 4, 1], [0, 0, 0, 4])]', '[matrix([-1, 1, 1, 1], [1, -1, 0, 0], [0, 0, -1, 0], [0, 1, 1, 0]), matrix([1, 0, 0, 0], [0, 2, 0, 0], [0, 0, 4, 0], [0, 0, 0, 4])]'),
    1059: ('matrix([2, 0, 0], [6, 1, 0], [-8, 5, 3])', 'matrix([2, 6, -8], [0, 1, 5], [0, 0, 3])'),
    1067: ('[[-2, 1, 0, 0], [2, 0, -2, 1]]', '[[-2, 1, 0, 0]]'),
    1068: ('(x^2 + (17 + sqrt(241))/2)*(x^2 + (17 - sqrt(241))/2)', 'x^4 + 17*x^2 + 12'),
    1072: ('1/(3*(x^2 + 1)) + (2 - sqrt(3)*x)/(6*(x^2 - sqrt(3)*x + 1)) + (2 + sqrt(3)*x)/(6*(x^2 + sqrt(3)*x + 1))', '1/(x^6 + 1)'),
    1101: ('[25, [50]]', '[819/100, [9]]'),
    1115: ('193707721*761838257287', '147573952589676412927'),
    1116: ([{'x': '2', 'y': '0'}, {'x': '3', 'y': '1'}, {'x': '7', 'y': '3'}], [{'x': '3', 'y': '1'}, {'x': '7', 'y': '3'}]),
    1124: ([{'x': '1'}, {'x': '29'}, {'x': '34'}, {'x': '41'}, {'x': '64'}, {'x': '71'}, {'x': '76'}, {'x': '104'}], [{'x': '1'}, {'x': '104'}]),
    1136: ('2174457329', '1459155634'),
    1139: ('176214841', '176214840'),
    1152: ('c0 - (n - 1)*(n - 2)/2', '-(n - 1)*(n - 2)/2'),
    1158: ({'kind': 'none', 'why': 'unsolved: no formula found'}, '2*n^2'),
    1168: ([{'a': 'true', 'b': 'false', 'c': 'true'}, {'a': 'false', 'b': 'false', 'c': 'true'}], []),
    1174: ('x and y or not x and z', 'x and y or y and z'),
    1175: ('(x or y or z) and (x or not y or not z) and (not x or y or not z) and (not x or not y or z)', '(x or y or z) and (not x or not y or not z)'),
}
SAMPLES = {  # arguments for tests/mathematica_conversion.py
    "gcd": [[84, 30]], "lcm": [[84, 30]], "mod": [[17, 5], [-17, 5]], "power_mod": [[3, 100, 7]], "inverse_mod": [[3, 7]], "totient": [[36]], "divisor_sum": [[1, 12], [2, 12]], "is_prime": [], "next_prime": [[14]],
    "prime_count": [[100]], "multiplicative_order": [[3, 7]], "jacobi_symbol": [[2, 7], [5, 21]], "fibonacci": [[10]], "catalan_number": [[6]], "stirling2": [[7, 3]], "stirling1": [[7, 4], [7, 3]],
    "partition_count": [[20]], "bell_number": [[6]], "xor": [], "implies": [], "iff": [],
}


def faults():
    found, records = [], {p["id"]: p for p in problems()}
    for id, answers in ANSWERS.items():
        for kind, a in zip(("right", "wrong"), answers):
            summary = report(records[id], records[id]["ways"][0], {"steps": [read(a)]})["summary"]
            if (summary == "right") != (kind == "right"):
                found.append(f"{id}: the {kind} answer {a} is judged: {summary}")
    return found
