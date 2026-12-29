import io
from dataclasses import replace

import pandas as pd
import pytest
from openpyxl import load_workbook

from timetabler import builder


def test_the_example_is_possible_and_becomes_a_problem():
    draft = builder.example()
    assert builder.check(draft) == []
    assert builder.totals(draft) == (35, 4, 9, 5)
    inst = builder.build(draft)
    assert sum(c.lectures for c in inst.courses) == draft.lessons["Lessons a week"].sum()
    assert inst.curricula["CS-1"][0] == "Mathematics_1" and len(inst.curricula) == 4
    assert inst.hard_subjects == {"Mathematics", "Programming", "Physics", "Statistics"}
    lee = [c.teacher for c in inst.courses].index("Lee")
    assert inst.blocked[lee].reshape(5, 6).all(axis=1).tolist() == [False] * 4 + [True]


def test_excel_brings_everything_back():
    draft = replace(builder.example(), days=6, slots=7, first_lesson="09:15", minutes=45, pause=5)
    draft.lessons.loc[0, "Subject"] = "=1+1"  # must stay text
    draft.teachers.at[0, "Hours off"] = ["Mon 1", "Every day 7"]
    again = builder.from_excel(io.BytesIO(builder.to_excel(draft)))
    for table in ("lessons", "teachers", "rooms"):
        assert getattr(again, table).to_dict("list") == getattr(draft, table).to_dict("list")
    assert (again.days, again.slots, again.times()) == (6, 7, draft.times())
    assert again.times()[1] == "10:05-10:50"


def test_a_plain_list_from_excel_is_enough():
    file = io.BytesIO()
    pd.DataFrame({"Subject": ["Physics", "Art"], "Teacher": ["A", "B"], "Groups": [101, "101; 102"],
                  "Lessons a week": [2, 1]}).to_excel(file, sheet_name="Lessons", index=False)
    draft = builder.from_excel(file)
    assert builder.check(draft) == []
    assert draft.lessons["Hard"].tolist() == [True, False]  # guessed from the names
    assert list(builder.build(draft).curricula) == ["101", "102"]


def test_broken_files_are_refused_in_words():
    with pytest.raises(ValueError, match="not a readable Excel file"):
        builder.from_excel(io.BytesIO(b"hello"))
    file = io.BytesIO()
    pd.DataFrame({"Subject": ["Art"]}).to_excel(file, sheet_name="Lessons", index=False)
    with pytest.raises(ValueError, match="no column Teacher"):
        builder.from_excel(file)


def test_mistakes_are_explained():
    draft = builder.example()
    draft.lessons.loc[0, ["Teacher", "Lessons a week"]] = [None, None]
    draft.lessons.loc[1, "Lessons a week"] = 40
    draft.rooms = draft.rooms.iloc[:1]
    problems = " ".join(builder.check(draft))
    for part in ("Row 1 needs a teacher.", "Row 1 needs at least 1 lesson", "Teacher Lee has 43 lessons, but only 24",
                 "Group CS-1 has", "Row 2 needs a room of type computers"):
        assert part in problems
    assert builder.check(builder.empty()) == ["Add at least one lesson."]


def test_views_and_excel_show_every_lesson():
    inst = builder.build(builder.example())
    from timetabler.timetable import Placement

    placements = [Placement("Mathematics_1", 0, 1, "A-1")]
    groups, teachers, rooms = builder.views(placements, inst, {"Mathematics_1"}, str)
    assert groups.weeks["CS-2"] == [("Mathematics_1", 0, 1, 1, "Mathematics", "Aidarova · A-1", True)]
    assert groups.weeks["EC-1"] == [] and "Aidarova" in teachers.weeks and "A-1" in rooms.weeks
    book = load_workbook(io.BytesIO(
        builder.timetable_excel([groups, teachers, rooms], 5, builder.example().times())))
    assert book.sheetnames == ["Groups", "Teachers", "Rooms"]
    assert book["Teachers"]["B4"].value == "Mathematics\nCS-1, CS-2 · A-1"
    assert book["Teachers"]["A4"].value == "Slot 2\n10:00-11:20" and book["Teachers"]["A4"].alignment.wrap_text


def test_hours_off_block_single_lessons():
    draft = builder.example()
    draft.teachers.at[0, "Hours off"] = ["Mon 1", "Every day 6", "Sat 2", "Tue 9"]  # the last two: outside the week
    draft.teachers.loc[2] = ["Kim", None, None]
    assert builder.check(draft) == []
    inst = builder.build(draft)
    lee = [c.teacher for c in inst.courses].index("Lee")
    blocked = inst.blocked[lee].reshape(5, 6)
    assert blocked[0].tolist() == [True] + [False] * 4 + [True]
    assert blocked[1:4].tolist() == [[False] * 5 + [True]] * 3 and blocked[4].all()
    draft.teachers.at[0, "Hours off"] = builder.hours("every day 1-6")
    assert "Teacher Lee has 6 lessons, but only 0 places in the week." in builder.check(draft)


def test_hours_can_be_typed_in_excel():
    assert builder.hours("mon 1-3; Friday 2, every day 6, nonsense") == [
        "Mon 1", "Mon 2", "Mon 3", "Fri 2", "Every day 6"]
    assert builder.hours(None) == builder.hours(float("nan")) == []


def test_types_of_rooms_are_compared_without_capitals():
    draft = builder.example()
    draft.lessons.loc[14, "Room type"] = " gym "
    assert builder.check(draft) == ["Row 15 needs a room of type gym, but no room has that type."]
    draft.rooms.loc[5] = ["Sports hall", 60, "Gym"]
    assert builder.check(draft) == []
    draft.lessons["Room type"] = "gym"
    assert builder.check(draft) == ["There are 35 lessons for rooms of type gym, but they offer only 30 places."]


def test_bell_times_come_from_a_file_only_if_they_fit(tmp_path):
    file = tmp_path / "times.txt"
    assert builder.read_times(file, 2) is None
    file.write_text("08:30-09:10\n13:00-13:40\n")
    assert builder.read_times(file, 2) == ["08:30-09:10", "13:00-13:40"]
    assert builder.read_times(file, 3) is None
    file.write_text("morning\nafternoon\n")
    assert builder.read_times(file, 2) is None
