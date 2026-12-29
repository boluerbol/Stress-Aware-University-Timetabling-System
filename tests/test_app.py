import pytest
from streamlit.testing.v1 import AppTest

from tests.conftest import DATA
from tests.test_lengths import PROBLEM
from timetabler import builder, coach
from timetabler import page as app
from timetabler.instance import load_ctt

APP = str(DATA.parent.parent / "app.py")


@pytest.fixture(autouse=True)
def short_search(monkeypatch):
    monkeypatch.setitem(app.SPEEDS, "Quick, 10 s", 3)


def test_a_teacher_gets_three_timetables_and_can_play():
    page = AppTest.from_file(APP, default_timeout=60).run()
    assert not page.exception and "result" not in page.session_state
    page.select_slider(key="rule-HardPairs").set_value("Strong")
    page.button(key="create").click().run()
    assert not page.exception
    result = page.session_state["result"]
    options = list(result["timetables"].values())
    assert list(result["timetables"]) == ["Option 1", "Option 2", "Option 3"]
    assert [o.score.stress for o in options] == sorted(o.score.stress for o in options)
    usual = builder.build(builder.example())
    assert result["scorer"].model.table.max() > app.WeekModel.of(usual).table.max()
    assert page.session_state["step"] == app.STEPS[2]

    # Ask the coach on the least calm option, follow the tip if there is one, and undo it.
    page.session_state["shown"] = "Option 3"
    page.run()
    page.button(key="tip").click().run()
    assert not page.exception and result["tip"]
    if result["tip"][1]:
        page.button(key="do-it").click().run()
        assert not page.exception
        assert result["timetables"][app.MINE].score.stress < options[2].score.stress
        assert page.session_state["shown"] == app.MINE
        page.button(key="undo").click().run()
        assert not page.exception and app.MINE not in result["timetables"]
        assert page.session_state["shown"] == "Option 3"


def test_ready_made_problem():
    page = AppTest.from_file(APP, default_timeout=60).run()
    page.session_state["source"] = "A ready-made problem"
    page.run()
    page.selectbox(key="problem").set_value("comp01").run()
    page.multiselect(key="hard-comp01").set_value(["c0001"])
    page.button(key="create").click().run()
    assert not page.exception
    result = page.session_state["result"]
    assert result["scorer"].inst.hard_subjects == {"c0001"} and len(result["timetables"]) == 3


def test_mistakes_stop_the_start_button():
    page = AppTest.from_file(APP, default_timeout=60).run()
    page.session_state["draft"] = builder.empty()
    page.session_state["version"] = 99
    page.run()
    assert page.button(key="create").disabled
    assert page.warning[0].value == "Add at least one lesson."


def test_tiles_show_the_whole_week_and_only_places_without_a_clash():
    result = app.search(load_ctt(DATA / "comp11.ctt"), importance=5, seconds=2)
    scorer, option = result["scorer"], result["timetables"]["Option 1"]
    inst = scorer.inst
    groups = builder.views(option.timetable.placements, inst, set(), str)[0]
    for name, members in inst.curricula.items():
        assert len(groups.weeks[name]) == sum(c.lectures for c in inst.courses if c.id in members)
    assert all(o.score.stress >= result["limit"] for o in result["timetables"].values())
    longer = app.search_more(result, 1)
    assert list(longer["timetables"]) == ["Option 1", "Option 2", "Option 3"] and longer["rounds"] == 1
    before, after = (min(scorer.cost(o.score) for o in r["timetables"].values()) for r in (result, longer))
    assert after <= before
    now = coach.calm(scorer.model, option.score.stress)
    for tile in app.tiles(result, option, groups.weeks[name]):
        for place, gain in tile["to"].items():
            score = scorer.score(coach.move(option.plan, tile["course"], tile["old"], int(place)))
            assert score.violations == 0
            assert gain == pytest.approx(coach.calm(scorer.model, score.stress) - now, abs=0.051)


def test_long_lessons_and_the_timetable_in_use(tmp_path):
    problem, current = tmp_path / "long.ctt", tmp_path / "current.sol"
    problem.write_text(PROBLEM)
    current.write_text("A r1 0 0\nA r1 1 3\nB r1 0 2\nC r2 0 2\nC r2 1 0\nD - 1 1\n")
    # B is not allowed there, so the broken timetable must be refused, not shown.
    with pytest.raises(RuntimeError, match="current has a clash"):
        app.search(load_ctt(problem), importance=5, seconds=1, in_use=current)

    result = app.search(load_ctt(problem), importance=5, seconds=1)
    option = result["timetables"]["Option 1"]
    groups = builder.views(option.timetable.placements, result["scorer"].inst, set(), str)[0]
    lengths = {t["title"]: t["length"] for t in app.tiles(result, option, groups.weeks["q1"])}
    assert lengths["A"] == 2 and lengths["B"] == 3


def test_improving_the_timetable_in_use(tmp_path):
    problem, current = tmp_path / "long.ctt", tmp_path / "current.sol"
    problem.write_text(PROBLEM)
    plan = app.search(load_ctt(problem), importance=0, seconds=1)["timetables"]["Option 1"]
    current.write_text("\n".join(f"{p.course} {p.room or '-'} {p.day} {p.slot}" for p in plan.timetable.placements))
    result = app.search(load_ctt(problem), importance=5, seconds=1, in_use=current, improve=True)
    scorer, tables = result["scorer"], result["timetables"]
    assert tables["Option 1"].timetable.approach == "improved"
    assert scorer.cost(tables["Option 1"].score) <= scorer.cost(tables["In use now"].score)


def test_ready_made_problems_get_clock_times():
    page = AppTest.from_file(APP, default_timeout=60).run()
    page.segmented_control(key="source").set_value("A ready-made problem").run()
    page.selectbox(key="problem").set_value("comp11").run()
    page.number_input(key="minutes-comp11").set_value(45).run()
    assert not page.exception
    assert "slot 1 08:30-09:15, slot 2 09:25-10:10" in " ".join(c.value for c in page.caption)
    page.button(key="create").click().run()
    assert not page.exception
    assert page.session_state["result"]["times"][1] == "09:25-10:10"
