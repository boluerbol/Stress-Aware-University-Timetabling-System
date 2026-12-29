"""Going home early and short gaps: two wishes beside the stress score."""

import random
from pathlib import Path

import numpy as np
import pytest

from timetabler import approach_a, builder
from timetabler.csp import CSP
from timetabler.instance import load_ctt
from timetabler.scoring import Scorer, teachers
from timetabler.stress import WeekModel
from tests.test_lengths import PROBLEM

COMP = Path(__file__).parent.parent / "data" / "itc2007" / "comp11.ctt"


def scorer(inst, home=0.0, gaps=0.0, weight=500):
    inst.home_early, inst.short_gaps = home, gaps
    return Scorer(inst, WeekModel.of(inst), weight)


def long_lessons(tmp_path):
    file = tmp_path / "p.ctt"
    file.write_text(PROBLEM)
    return load_ctt(file)


def test_nothing_changes_without_the_wishes():
    s = scorer(load_ctt(COMP))
    plan = CSP(s.inst).solve(random.Random(0), 10)
    assert s.score(plan).comfort == 0
    assert len(s.members) == len(s.inst.curricula)


def test_later_days_and_longer_gaps_cost_more():
    s = scorer(builder.build(builder.example()), home=10, gaps=10)
    group, teacher = s.comfort
    ends = [group[1 << slot] for slot in range(s.inst.slots)]
    assert group[0] == teacher[0] == 0
    assert ends == sorted(ends) and ends[-1] - ends[-2] > ends[1] - ends[0]
    assert all(teacher[1 << slot] == 0 for slot in range(s.inst.slots))  # teachers may stay late
    # 1 free slot, then 2 free slots between two lessons. One long gap is worse than two short ones.
    assert teacher[0b1001] > 2 * teacher[0b101] > 0


@pytest.mark.parametrize("make", ["example", "long"])
def test_the_quick_cost_equals_the_full_cost(make, tmp_path):
    inst = builder.build(builder.example()) if make == "example" else long_lessons(tmp_path)
    s = scorer(inst, home=10, gaps=10)
    rng = np.random.default_rng(1)
    work = approach_a.Working(s, CSP(inst).solve(random.Random(1), 10))
    steps = [approach_a.move_one, approach_a.make_room]
    done = {step: 0 for step in steps}
    for i in range(400):
        found = steps[i % 2](work, rng, 5.0)
        if found is None or not work.allowed(*found):
            continue
        cost, state = work.try_plan(*found)
        score = s.score(state[0])
        assert score.violations == 0
        assert cost == pytest.approx(s.cost(score))
        work.take(state)
        done[steps[i % 2]] += 1
    assert min(done.values()) > 0


def test_the_search_sends_groups_home_earlier():
    late, gap = [], []
    for wish in (0, 20):
        s = scorer(builder.build(builder.example()), home=wish, gaps=wish)
        plan = CSP(s.inst).solve(random.Random(0), 10)
        plan, score = approach_a.improve(s, plan, np.random.default_rng(0), 2)
        assert score.violations == 0
        late.append(s.day_ends(plan).sum())
        gap.append(sum(g.sum() for g in s.gaps(plan)))
    assert late[1] < late[0] and gap[1] < gap[0]


def test_a_booked_room_is_no_teacher(tmp_path):
    inst = long_lessons(tmp_path)
    everyone = {t for c in inst.courses for t in (c.teacher, *c.co_teachers)}
    assert set(teachers(inst)) <= everyone
    s = scorer(inst, gaps=10)
    groups, staff = s.gaps(CSP(inst).solve(random.Random(0), 10))
    assert (len(groups), len(staff)) == (len(inst.curricula), len(teachers(inst)))
