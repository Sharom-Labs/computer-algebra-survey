"""The check of a problem for which nobody knows the right answer yet: it decides nothing. checker/agreement.py settles such problems."""
from check import found


def _open(problem, check, goal, answer, points):
    return found("undecided", correct_why="nobody knows the right answer yet")


METHODS = {"agreement": _open}
