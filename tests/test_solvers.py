import numpy as np
import pytest

from timetabler import dynamic, genetic
from timetabler.archive import difference
from timetabler.instance import load_ctt
from timetabler.scoring import Scorer
from timetabler.timetable import Timetable, assign_rooms, find_clashes, itc_penalties


@pytest.mark.parametrize("solver", [genetic, dynamic])
def test_solver_output_passes_the_independent_checker(solver, comp01_path):
    inst = load_ctt(comp01_path)
    hours = np.bitwise_count(np.arange(1 << inst.slots))
    scorer = Scorer(inst, (hours / inst.slots) ** 2)
    items = solver.solve(scorer, seconds=3, seed=1).items
    assert len(items) >= 3
    for _, score, plan in items:
        tt = Timetable(inst, assign_rooms(inst, plan))
        assert find_clashes(tt) == []
        soft = itc_penalties(tt)
        assert score.comfort == sum(soft.values()) - soft["room_stability"]
    for i, a in enumerate(items):
        for b in items[i + 1 :]:
            assert difference(a[2], b[2]) >= 0.15
