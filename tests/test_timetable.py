import numpy as np

from timetabler.timetable import (
    Placement,
    Timetable,
    assign_rooms,
    find_clashes,
    itc_penalties,
)

GOOD = [
    Placement("A", 0, 0, "big"),
    Placement("A", 1, 0, "big"),
    Placement("B", 0, 1, "big"),
    Placement("B", 1, 1, "big"),
    Placement("C", 1, 2, "small"),
]


def test_good_timetable_has_no_clashes(tiny):
    assert find_clashes(Timetable(tiny, GOOD)) == []


def broken(tiny, index, placement):
    changed = list(GOOD)
    changed[index] = placement
    return " / ".join(find_clashes(Timetable(tiny, changed)))


def test_each_hard_rule_is_detected(tiny):
    assert "Students of q1" in broken(tiny, 2, Placement("B", 0, 0, "small"))
    assert "Room big" in broken(tiny, 2, Placement("B", 0, 0, "big"))
    assert "Teacher t2" in broken(tiny, 4, Placement("C", 1, 1, "small"))
    assert "too small" in broken(tiny, 0, Placement("A", 0, 0, "small"))
    assert "unavailable" in broken(tiny, 4, Placement("C", 0, 0, "small"))
    assert "1 lectures instead of 2" in broken(tiny, 0, Placement("C", 0, 2, "small"))
    assert "outside the week" in broken(tiny, 4, Placement("C", 1, 3, "small"))


def test_itc_penalties(tiny):
    assert itc_penalties(Timetable(tiny, GOOD)) == {
        "room_capacity": 0,
        "min_working_days": 0,
        "compactness": 2,  # C is alone, A and B are adjacent
        "room_stability": 0,
    }


def test_rooms_seat_as_many_students_as_possible(tiny):
    plan = np.zeros((3, 6), dtype=bool)
    plan[0, 1] = plan[2, 1] = True
    rooms = {p.course: p.room for p in assign_rooms(tiny, plan)}
    assert rooms == {"A": "big", "C": "small"}
