import json
import random
import re

import numpy as np
import pytest

from tests.test_lengths import PROBLEM
from timetabler import approach_a, approach_b
from timetabler.csp import CSP
from timetabler.instance import load_ctt
from timetabler.ranking import difference, generate, top_options
from timetabler.report import write_report
from timetabler.scoring import VIOLATION, Scorer
from timetabler.stress import WeekModel, build_network
from timetabler.timetable import Timetable, assign_rooms, find_clashes, itc_penalties


@pytest.fixture(scope="module")
def problem():
    from tests.conftest import DATA

    inst = load_ctt(DATA / "comp01.ctt")
    return inst, WeekModel(build_network(), inst.slots)


@pytest.mark.parametrize("approach, weight", [(approach_a, 0), (approach_b, 500)])
def test_results_pass_the_independent_checker(problem, approach, weight):
    inst, model = problem
    results = approach.solve(Scorer(inst, model, weight), seconds=2, seed=1)
    assert results
    for score, plan in results:
        tt = Timetable(inst, assign_rooms(inst, plan))
        assert score.violations == 0 and find_clashes(tt) == []
        soft = itc_penalties(tt)
        assert score.penalty == sum(soft.values()) - soft["room_stability"]


def test_placement_costs_agree_with_the_full_score(problem):
    """The shortcut used inside both searches must match scoring from scratch."""
    inst, model = problem
    scorer = Scorer(inst, model, 500)
    plan = CSP(inst).solve(random.Random(5), seconds=10)
    course = next(i for i, c in enumerate(inst.courses) if c.lectures >= 5)
    plan[course, np.flatnonzero(plan[course])[0]] = False
    # Leave out some other courses, so that there are many places to compare.
    plan[np.flatnonzero(inst.clash[course])[::2]] = False
    costs = scorer.placement_costs(plan, course)
    allowed = np.flatnonzero(costs < VIOLATION)
    assert len(allowed) >= 8
    exact = []
    for period in allowed:
        trial = plan.copy()
        trial[course, period] = True
        s = scorer.score(trial)
        # The shortcut leaves out the few students without a seat.
        sizes = np.sort(trial * inst.sizes[:, None], axis=0)[::-1][: len(inst.rooms)]
        unseated = np.maximum(sizes - inst.capacities[:, None], 0).sum()
        exact.append(VIOLATION * s.violations + 500 * s.mean_stress + s.penalty - unseated)
    assert np.ptp(costs[allowed]) > 1
    assert np.allclose(np.diff(exact), np.diff(costs[allowed]), atol=1e-6)


def test_three_different_options_reach_the_page(problem, tmp_path):
    inst, model = problem
    options = top_options(inst, model, generate(inst, model, seconds=2))
    assert len(options) == 3
    assert [o.score.stress for o in options] == sorted(o.score.stress for o in options)
    assert all(difference(a.plan, b.plan) >= 0.15 for a in options for b in options if a is not b)
    page = tmp_path / "page.html"
    write_report(page, options)
    data = json.loads(re.search(r'json">(.*?)</script>', page.read_text("utf-8"), re.S)[1])
    assert len(data["options"]) == 3 and len(data["options"][0]["lectures"]) == 160


@pytest.mark.parametrize("long_lessons", [False, True])
def test_steps_of_local_search_agree_with_the_full_score(problem, long_lessons, tmp_path):
    """The quick bookkeeping must match scoring from scratch, for good and bad steps."""
    inst, model = problem
    if long_lessons:
        (tmp_path / "long.ctt").write_text(PROBLEM)
        inst = load_ctt(tmp_path / "long.ctt")
        model = WeekModel(build_network(), inst.slots, inst.periods_per_lecture)
    scorer, rng = Scorer(inst, model, 500), np.random.default_rng(2)
    work = approach_a.Working(scorer, CSP(inst).solve(random.Random(2), seconds=10))
    seen = {True: 0, False: 0}
    for i in range(300):
        chain = i % 2 and not long_lessons
        step = approach_a.exchange(work, rng) if chain else approach_a.move_one(work, rng, 50.0)
        if step is None:
            continue
        cost, found = work.try_plan(*step)
        score = scorer.score(step[0])
        fine = work.allowed(*step)
        assert fine == (score.violations == 0)
        seen[fine] += 1
        if fine:
            assert cost == pytest.approx(scorer.cost(score))
            work.take(found)
    assert seen[True] > 20 and (long_lessons or seen[False] > 5)


def test_a_very_slow_computer_still_gets_timetables(problem):
    """The normal time is far too short here for even one timetable."""
    inst, model = problem
    found = generate(inst, model, seconds=0.001)
    options = top_options(inst, model, found)
    assert options and all(find_clashes(o.timetable) == [] for o in options)
