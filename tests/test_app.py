import csv
import io

import pytest
from streamlit.testing.v1 import AppTest

from tests.test_lengths import PROBLEM
from tests.conftest import DATA
from timetabler import page as app
from timetabler.instance import load_ctt


def test_generate_shows_three_options():
    page = AppTest.from_file(str(DATA.parent.parent / "app.py"), default_timeout=60).run()
    assert not page.exception and not page.metric
    page.sidebar.selectbox[0].set_value("comp01")
    page.run()
    page.sidebar.multiselect[0].set_value(["c0001"])
    page.sidebar.slider[1].set_value(5)
    page.sidebar.button[0].click().run()
    assert not page.exception
    assert len(page.metric) == 3
    scores = [float(m.value) for m in page.metric]
    assert scores == sorted(scores)
    result = page.session_state["result"]["timetables"]["Option 1"]
    assert result.timetable.instance.hard_subjects == {"c0001"}
    page.radio[0].set_value("Option 3").run()  # results survive another click
    assert not page.exception and len(page.metric) == 3


def test_grid_and_csv_hold_the_whole_timetable():
    options = list(app.search(DATA / "comp11.ctt", points=5, seconds=2)["timetables"].values())
    inst = load_ctt(DATA / "comp11.ctt")
    rows = list(csv.reader(io.StringIO(app.as_csv(options[0]).decode("utf-8-sig"))))
    assert len(rows) == 1 + sum(c.lectures for c in inst.courses)
    for group, members in inst.curricula.items():
        cells = (app.week_grid(options[0], group) != "").sum().sum()
        assert cells == sum(c.lectures for c in inst.courses if c.id in members)


def test_long_lessons_fill_every_slot_and_the_timetable_in_use_is_shown(tmp_path):
    problem = tmp_path / "long.ctt"
    problem.write_text(PROBLEM)
    (tmp_path / "current.sol").write_text("A r1 0 0\nA r1 1 3\nB r1 0 2\nC r2 0 2\nC r2 1 0\nD - 1 1\n")
    # B is not allowed there, so the broken timetable must be refused, not shown.
    with pytest.raises(RuntimeError, match="current has a clash"):
        app.search(problem, points=5, seconds=1)

    (tmp_path / "current.sol").unlink()
    option = next(iter(app.search(problem, points=5, seconds=1)["timetables"].values()))
    cells = app.week_grid(option, "q1").to_numpy().ravel().tolist()
    assert cells.count("A, room r1") == 4 and cells.count("B, room r1") == 3
    assert "D" in app.week_grid(option, "q2").to_numpy()  # no room given, none shown
