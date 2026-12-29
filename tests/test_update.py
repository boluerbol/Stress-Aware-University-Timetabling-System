"""The online app gets new files while it runs."""

import sys

import timetabler
from streamlit.testing.v1 import AppTest
from tests.conftest import DATA
from timetabler import ranking

APP = str(DATA.parent.parent / "app.py")


def test_new_files_replace_the_code_in_memory(monkeypatch):
    before = {n: m for n, m in sys.modules.items() if n.split(".")[0] == "timetabler"}
    page = AppTest.from_file(APP, default_timeout=60).run()
    assert not page.exception and sys.modules["timetabler"] is timetabler  # nothing changed, nothing reloaded
    page.session_state["result"] = "made by the old code"
    try:
        monkeypatch.setattr(timetabler, "LOADED", ["older files"])
        page.session_state["code"] = ["older files"]
        page.run()
        assert not page.exception
        assert sys.modules["timetabler"] is not timetabler
        assert "result" not in page.session_state
    finally:  # the other tests hold on to the modules from before
        for name in [n for n in sys.modules if n.split(".")[0] == "timetabler"]:
            del sys.modules[name]
        sys.modules.update(before)


def test_the_free_server_gets_two_searches(monkeypatch, tmp_path):
    monkeypatch.setattr(ranking, "ONLINE", tmp_path)
    assert ranking.cores() == 2
