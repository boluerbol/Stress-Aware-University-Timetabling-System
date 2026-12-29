import itertools

import numpy as np
import pytest

from timetabler import approach_a, approach_b, builder
from timetabler.instance import Course, Instance, Room
from timetabler.scoring import Scorer
from timetabler.stress import WeekModel, build_network
from timetabler.timetable import Placement, Timetable, assign_rooms, find_clashes, itc_penalties

ROOMS = [Room("big", 40), Room("small", 20), Room("pc-1", 30, "pc"), Room("pc-2", 15, "pc")]


def lessons(needs, slots=1):
    """One group and one teacher per lesson, so that only rooms can clash."""
    courses = [Course(f"c{i}", f"t{i}", 1, 1, size, room_kind=kind) for i, (size, kind) in enumerate(needs)]
    return Instance("rooms", 1, slots, courses, ROOMS, {f"g{i}": [c.id] for i, c in enumerate(courses)}, [])


def test_room_count_agrees_with_trying_every_assignment():
    model = WeekModel(build_network(), 2)
    seen = {True: 0, False: 0}
    for needs in itertools.combinations([(40, ""), (15, ""), (18, ""), (30, "pc"), (10, "pc"), (14, "pc")], 3):
        inst = lessons(needs, slots=2)
        inst.seats_short, inst.seats_needed = 0, inst.sizes  # exactly enough seats
        plan = np.zeros((3, 2), dtype=bool)
        plan[:, 0] = True
        possible = any(all(r.kind == kind and r.capacity >= size for r, (size, kind) in zip(rooms, needs))
                       for rooms in itertools.permutations(ROOMS, 3))
        scorer = Scorer(inst, model, 0)
        assert (scorer.room_problems(plan)[0] == 0) == possible, needs
        seen[possible] += 1
        if possible:
            assert find_clashes(Timetable(inst, assign_rooms(inst, plan))) == []
    assert min(seen.values()) > 0


def test_checker_sees_the_wrong_kind_of_room():
    inst = lessons([(10, "pc"), (10, "")], slots=2)
    found = find_clashes(Timetable(inst, [Placement("c0", 0, 0, "small"), Placement("c1", 0, 1, "pc-1")]))
    assert found == ["c0 is in room small, which is of another kind", "c1 is in room pc-1, which is of another kind"]


def test_a_missing_kind_is_refused():
    with pytest.raises(ValueError, match="kind of room"):
        lessons([(10, "gym")])


@pytest.mark.parametrize("approach", [approach_a, approach_b])
def test_both_approaches_respect_labs_and_hours(approach):
    """Two teachers share one lab, and one of them only teaches in the morning."""
    draft = builder.example()
    draft.lessons.loc[draft.lessons["Subject"] == "Statistics", "Room type"] = "computers"
    draft.lessons.loc[draft.lessons["Subject"] == "Statistics", "Students"] = 30
    draft.teachers.at[0, "Hours off"] = ["Every day 4", "Every day 5", "Every day 6"]
    assert builder.check(draft) == []
    inst = builder.build(draft)
    scorer = Scorer(inst, WeekModel(build_network(), inst.slots), 1000)
    found = approach.solve(scorer, 2, 1)
    assert found
    for score, plan in found:
        tt = Timetable(inst, assign_rooms(inst, plan))
        assert score.violations == 0 and find_clashes(tt) == []
        soft = itc_penalties(tt)
        assert score.penalty == sum(soft.values()) - soft["room_stability"]
        assert {p.course.split("_")[0] for p in tt.placements if p.room == "Lab"} == {"Programming", "Statistics"}
        assert all(p.slot < 3 and p.day < 4 for p in tt.placements if p.course.startswith("Programming"))
