import itertools

import numpy as np
import pytest

from timetabler import approach_a, builder
from timetabler.bound import WeekLimits, stress_limit
from timetabler.scoring import Scorer
from timetabler.stress import WeekModel, build_network


@pytest.mark.parametrize("unit, lunch", [(1, 0), (2, 0), (1, 2)])
def test_limit_equals_the_best_of_all_weeks(unit, lunch):
    """Small enough to try every week: 2 days with 4 slots."""
    model = WeekModel(build_network(), 4, unit, lunch)
    limits = WeekLimits(model, 2)
    best: dict = {}
    for busy in itertools.product(range(16), repeat=2):
        for hard in itertools.product(range(16), repeat=2):
            if any(h & ~b for h, b in zip(hard, busy)):
                continue
            load = sum(b.bit_count() for b in busy), sum(h.bit_count() for h in hard)
            stress = float(model.stress(np.array(busy), np.array(hard)))
            best[load] = min(best.get(load, 1), stress)
    for load, stress in best.items():
        assert limits.stress(*load) == pytest.approx(stress), load


def test_no_timetable_passes_the_limit():
    inst = builder.build(builder.example())
    scorer = Scorer(inst, WeekModel(build_network(), inst.slots), 1000)
    limit, groups = stress_limit(inst, scorer.model)
    score, plan = approach_a.solve(scorer, 2, count=1)[0]
    assert score.stress >= limit
    assert (scorer.model.stress(*scorer.patterns(plan)) >= groups - 1e-9).all()
