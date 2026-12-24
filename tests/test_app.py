import csv
import io

from streamlit.testing.v1 import AppTest

import app
from tests.conftest import DATA
from timetabler.instance import load_ctt


def test_generate_shows_three_options():
    page = AppTest.from_file(str(DATA.parent.parent / "app.py"), default_timeout=60).run()
    assert not page.exception and not page.metric
    page.sidebar.slider[1].set_value(5)
    page.sidebar.button[0].click().run()
    assert not page.exception
    assert len(page.metric) == 3
    scores = [float(m.value) for m in page.metric]
    assert scores == sorted(scores)
    page.radio[0].set_value("Option 3").run()  # results survive another click
    assert not page.exception and len(page.metric) == 3


def test_grid_and_csv_hold_the_whole_timetable():
    options = app.search("comp11", points=5, seconds=2)["options"]
    inst = load_ctt(DATA / "comp11.ctt")
    rows = list(csv.reader(io.StringIO(app.as_csv(options[0]).decode("utf-8-sig"))))
    assert len(rows) == 1 + sum(c.lectures for c in inst.courses)
    for group, members in inst.curricula.items():
        cells = (app.week_grid(options[0], group) != "").sum().sum()
        assert cells == sum(c.lectures for c in inst.courses if c.id in members)
