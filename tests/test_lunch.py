import io
from dataclasses import replace

from openpyxl import load_workbook

from timetabler import builder
from timetabler.instance import load_ctt
from timetabler.stress import WeekModel, build_network
from tests.test_lengths import PROBLEM

LUNCH = replace(builder.example(), lunch_after=3, lunch_minutes=50)


def day(*slots):
    return sum(1 << s for s in slots)


def test_lunch_ends_a_run_but_is_no_gap():
    plain, lunch = WeekModel(build_network(), 6), WeekModel(build_network(), 6, lunch_after=3)
    full = day(1, 2, 3, 4)
    assert (plain.longest_run[full], lunch.longest_run[full]) == (4, 2)
    assert (plain.pairs[full], lunch.pairs[full]) == (3, 2)
    for table in ("gaps", "biggest_gap", "edges", "late", "lectures"):
        assert (getattr(plain, table) == getattr(lunch, table)).all()
    # Nothing changes for days that lie on one side of lunch.
    for pattern in range(8):
        for d in (pattern, pattern << 3):
            assert plain.longest_run[d] == lunch.longest_run[d] and plain.pairs[d] == lunch.pairs[d]


def test_half_lectures_before_and_after_lunch():
    model = WeekModel(build_network(), 10, 2, lunch_after=5)
    assert model.pairs[day(4, 5)] == 0  # one lesson that runs across lunch
    assert model.pairs[day(4, 5, 6, 7)] == 1  # and another one right after it
    assert model.pairs[day(1, 2, 3, 4, 5, 6)] == 1  # two before lunch and one after it


def test_times_and_excel_with_lunch():
    times = LUNCH.times()
    assert times[2:4] == ["11:30-12:50", "13:40-15:00"]
    assert builder.lunch_time(times, 3) == "12:50-13:40"
    assert builder.lunch_time(times, 0) == builder.lunch_time(times, 6) == ""
    assert builder.build(LUNCH).lunch_after == 3
    again = builder.from_excel(io.BytesIO(builder.to_excel(LUNCH)))
    assert (again.lunch_after, again.lunch_minutes) == (3, 50)
    view = builder.View("Group", {"g": [("a", 0, 3, 1, "Art", "x", False)]})
    sheet = load_workbook(io.BytesIO(builder.timetable_excel([view], 5, times, 3)))["Groups"]
    column = [sheet.cell(r, 1).value for r in range(5, 8)]
    assert column == ["Slot 3\n11:30-12:50", "Lunch\n12:50-13:40", "Slot 4\n13:40-15:00"]
    assert sheet["B7"].value == "Art\nx"


def test_a_problem_file_can_name_the_lunch_break(tmp_path):
    file = tmp_path / "p.ctt"
    file.write_text(PROBLEM)
    assert load_ctt(file).lunch_after == 0
    file.write_text(PROBLEM.replace("Periods_per_lecture: 2", "Periods_per_lecture: 2\nLunch_after_period: 2"))
    inst = load_ctt(file)
    assert inst.lunch_after == 2
    assert (WeekModel.of(inst).longest_run != WeekModel(build_network(), inst.slots, 2).longest_run).any()
