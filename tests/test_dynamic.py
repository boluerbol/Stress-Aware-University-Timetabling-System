from itertools import combinations

import numpy as np

from timetabler.dynamic import CoursePlacer
from timetabler.instance import load_ctt
from timetabler.scoring import Scorer


def test_one_course_is_placed_optimally(comp01_path):
    """Compare the recurrence with trying every possible position."""
    inst = load_ctt(comp01_path)
    rng = np.random.default_rng(3)
    scorer = Scorer(inst, rng.random(1 << inst.slots))
    placer = CoursePlacer(scorer)
    plan = np.zeros((len(inst.courses), inst.periods), dtype=bool)
    for c in range(len(inst.courses)):
        placer.place_course(plan, c)

    c = next(i for i, course in enumerate(inst.courses) if course.lectures == 3)
    plan[c] = False
    cheapest = np.inf
    for periods in combinations(range(inst.periods), 3):
        trial = plan.copy()
        trial[c, list(periods)] = True
        cheapest = min(cheapest, scorer.cost(scorer.score(trial)))
    placer.place_course(plan, c)
    assert np.isclose(scorer.cost(scorer.score(plan)), cheapest)
