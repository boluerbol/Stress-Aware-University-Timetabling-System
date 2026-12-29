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
                 "Group CS-1 has", "rooms offer only 30"):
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
