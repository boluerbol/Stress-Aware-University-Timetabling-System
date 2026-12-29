import numpy as np
import pytest

from timetabler import approach_a, builder, coach
from timetabler.scoring import Scorer
from timetabler.stress import WeekModel, build_network


@pytest.fixture(scope="module")
def solved():
    inst = builder.build(builder.example())
    scorer = Scorer(inst, WeekModel(build_network(), inst.slots), 500)
    # A plain search ignores stress, so there is something left to improve.
    score, plan = approach_a.solve(Scorer(inst, scorer.model, 0), 1, count=1)[0]
    return scorer, score, plan


def test_causes_explain_the_whole_difference_to_a_good_week(solved):
    scorer, _, _ = solved
    model = scorer.model
    good = np.array([0b0110, 0b0110, 0, 0, 0])
    assert coach.causes(model, good, good * 0) == []
    # Two hard lessons in a row in slots 2 and 3, on one day: exactly two reasons.
    found = coach.causes(model, good, good * [1, 0, 0, 0, 0])
    assert [c.feature for c in found] == ["HardPairs", "HardDay"]
    assert found[0].points > found[1].points > 0
    assert coach.calm(model, model.table.min()) == 100 and coach.calm(model, model.table.max()) == 0


def test_moves_never_clash_and_the_best_one_helps(solved):
    scorer, score, plan = solved
    c, old = np.argwhere(plan)[0]
    for new, stress in coach.destinations(scorer, plan, c, old).items():
        after = scorer.score(coach.move(plan, c, old, new))
        assert after.violations == 0 and after.stress == stress
    best = coach.best_move(scorer, plan)
    assert best and best.stress < score.stress
    assert scorer.score(coach.move(plan, best.course, best.old, best.new)).violations == 0
