import random
from collections import deque
from itertools import product

import numpy as np
import pytest

from timetabler.csp import CSP, Settings
from timetabler.instance import Course, Instance, Room, load_ctt
from timetabler.timetable import Timetable, assign_rooms, find_clashes

ALL_SETTINGS = [Settings(*flags) for flags in product([True, False], repeat=3)]


@pytest.mark.parametrize("settings", ALL_SETTINGS)
def test_every_variant_solves_the_tiny_problem(tiny, settings):
    plan = CSP(tiny, settings).solve(random.Random(0), seconds=5)
    assert find_clashes(Timetable(tiny, assign_rooms(tiny, plan))) == []


@pytest.mark.parametrize("settings", ALL_SETTINGS)
def test_impossible_problem_is_recognised(settings):
    """Three lectures of one teacher cannot fit into two periods."""
    courses = [Course(x, "t", 1, 1, 5) for x in "ABC"]
    inst = Instance("no", 1, 2, courses, [Room("r", 9), Room("s", 9)], {"q": ["A"]}, [])
    assert CSP(inst, settings).solve(random.Random(0), seconds=5) is None


def test_ac3_propagates_a_chain(tiny):
    """C is forced to one period, so its teacher's other course must avoid it."""
    csp = CSP(tiny)
    domains = list(csp.start)
    c = csp.course_of.index(2)
    domains[c] = csp.period_bits[4] & csp.start[c]
    assert csp.ac3(domains, deque([c]))
    for i, course in enumerate(csp.course_of):
        assert bool(domains[i] & csp.period_bits[4]) == (course != 1)


def test_solves_comp01_with_different_timetables(comp01_path):
    inst = load_ctt(comp01_path)
    csp = CSP(inst)
    plans = [csp.solve(random.Random(seed), seconds=10) for seed in (1, 2)]
    for plan in plans:
        assert find_clashes(Timetable(inst, assign_rooms(inst, plan))) == []
    assert not np.array_equal(*plans)
