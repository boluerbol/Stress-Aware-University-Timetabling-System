"""Lessons that last several periods, shared teachers and given rooms."""

import random

import numpy as np
import pytest

from experiments.convert_edupage import convert
from timetabler import approach_a, approach_b
from timetabler.csp import CSP, Settings
from timetabler.instance import load_ctt
from timetabler.scoring import Scorer
from timetabler.stress import WeekModel, build_network
from timetabler.timetable import Placement, Timetable, assign_rooms, find_clashes

PROBLEM = """Name: Long
Courses: 4
Rooms: 2
Days: 2
Periods_per_day: 5
Curricula: 2
Constraints: 1
Periods_per_lecture: 2

COURSES:
A t1 2 2 20
B t2 1 1 20
C t3 2 1 20
D t4 1 1 20

ROOMS:
r1 30
r2 30

CURRICULA:
q1 2 A B
q2 2 C D

UNAVAILABILITY_CONSTRAINTS:
B 0 2

LESSON_LENGTHS:
A 2
B 3
C 1
D 2

CO_TEACHERS:
D t1

FIXED_ROOMS:
A r1
B r1
C r2

DIFFERENT_DAYS:
C C
A B

END.
"""


@pytest.fixture
def inst(tmp_path):
    path = tmp_path / "long.ctt"
    path.write_text(PROBLEM)
    return load_ctt(path)


def test_starts_that_do_not_fit_are_blocked(inst):
    # B lasts 3 periods and its teacher is away in period 2 of day 0.
    assert np.flatnonzero(~inst.blocked[1]).tolist() == [5, 6, 7]


def test_shared_teacher_and_room_clash(inst):
    assert inst.clash[0].tolist() == [False, True, False, True]  # room r1, teacher t1


def place(inst, *starts):
    return Timetable(inst, [Placement(c, d, s, " + ".join(next(x for x in inst.courses if x.id == c).fixed_rooms))
                            for c, d, s in starts])


def test_checker_sees_overlaps_inside_a_lesson(inst):
    good = [("A", 0, 0), ("A", 0, 3), ("B", 1, 0), ("C", 0, 0), ("C", 1, 1), ("D", 1, 2)]
    assert find_clashes(place(inst, *good)) == []
    text = " / ".join(find_clashes(place(inst, *good[:-1], ("D", 1, 0))))
    assert "Students of q2" in text
    assert "Teacher t1" in " / ".join(find_clashes(place(inst, *good[:-1], ("D", 0, 1))))
    assert "both on day 1" in " / ".join(find_clashes(place(inst, *good[:4], ("C", 0, 2), good[5])))
    assert "both on day 2" in " / ".join(find_clashes(place(inst, ("A", 1, 3), *good[1:])))
    assert "Room r1" in " / ".join(find_clashes(place(inst, *good[:2], ("B", 0, 1), *good[3:])))


@pytest.mark.parametrize("settings", [Settings(), Settings(True, True, False), Settings(True, False, False)])
def test_solver_agrees_with_checker(inst, settings):
    for seed in range(20):
        plan = CSP(inst, settings).solve(random.Random(seed), 5)
        assert find_clashes(Timetable(inst, assign_rooms(inst, plan))) == []


def test_fast_score_agrees_with_checker_on_random_plans(inst):
    scorer = Scorer(inst, WeekModel(build_network(), inst.slots, 2), 500)
    rng = np.random.default_rng(0)
    clean = 0
    for _ in range(3000):
        plan = np.zeros((4, inst.periods), dtype=bool)
        for c, course in enumerate(inst.courses):
            plan[c, rng.choice(np.flatnonzero(~inst.blocked[c]), course.lectures, replace=False)] = True
        clean += scorer.score(plan).violations == 0
        problems = find_clashes(Timetable(inst, assign_rooms(inst, plan)))
        assert (scorer.score(plan).violations == 0) == (problems == [])
    assert 0 < clean < 3000


def test_both_approaches_solve_it(inst):
    scorer = Scorer(inst, WeekModel(build_network(), inst.slots, 2), 500)
    for solve in (approach_a.solve, approach_b.solve):
        found = solve(scorer, 1.0)
        assert found
        for score, plan in found:
            assert score.violations == 0
            assert find_clashes(Timetable(inst, assign_rooms(inst, plan))) == []


def test_features_count_lectures_of_two_periods():
    model = WeekModel(build_network(), 10, 2)
    # Day 1: periods 1-4 and 7-8, so 3 lectures with 1 idle. Day 2: 7 periods, rounded up to 4.
    busy = np.array([[0b0011001111, 0b0001111111]])
    assert [int(f[0]) for f in model.features(busy, busy)] [:5] == [4, 1, 2, 2, 4]


def test_converter_keeps_split_classes_together(tmp_path):
    (tmp_path / "names.json").write_text(
        '{"rooms": ["R 1", "R 2"], "classes": ["X", "booked"], "subjects": ["Maths", "English"]}')
    (tmp_path / "lessons.csv").write_text(
        "0,0,0.0.0,2,2,20,0-1-0 1-1-0\n"
        "1,1,0.3.0,2,1,10,0-3-0\n1,2,0.3.1,2,1,10,0-3-1\n"
        "0,0,1.0.0,1,1,0,2-1-1\n0,0,0.0.0,1,1,20,x-x-\n")
    convert(tmp_path)
    inst = load_ctt(tmp_path / "college-days.ctt")
    english = next(c for c in inst.courses if c.id.startswith("English"))
    assert (english.teacher, english.co_teachers, english.fixed_rooms) == ("T01", ("T02",), ("R1", "R2"))
    assert list(inst.curricula) == ["X"] and len(inst.curricula["X"]) == 2
    # The booked room stays where it is: day 2, slot 1, in both files.
    for file in ("college.ctt", "college-days.ctt"):
        inst = load_ctt(tmp_path / file)
        booked = next(i for i, c in enumerate(inst.courses) if c.students == 0)
        assert np.flatnonzero(~inst.blocked[booked]).tolist() == [2 * inst.slots]
    assert (tmp_path / "current.sol").read_text().count("\n") == 4
