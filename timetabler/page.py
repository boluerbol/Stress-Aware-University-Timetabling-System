"""The page of the web app. app.py starts it."""

import csv
import io
import re
import threading
from pathlib import Path

import pandas as pd
import streamlit as st

from .instance import load_ctt
from .ranking import Option, generate, make_option, top_options
from .report import DAY_NAMES
from .scoring import Scorer
from .stress import WeekModel, build_network
from .timetable import read_solution

# data/college is not on GitHub. docs/COLLEGE.md says how to make its files.
FOLDERS = [Path(__file__).parent.parent / "data" / name for name in ("college", "itc2007")]
APPROACHES = {
    "A": "Approach A, constraint search",
    "A+": "Approach A, stress-aware",
    "B": "Approach B, genetic algorithm",
    "current": "Made by the college",
}


def cell_text(course: str, room: str) -> str:
    """Names such as TechnicalEnglish_1 are split so that they fit a narrow column."""
    text = re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", course)
    rooms = room.split(" + ")
    if len(rooms) > 2:
        return f"{text}, {len(rooms)} rooms"
    return f"{text}, room {room}" if room else text


def week_grid(option: Option, group: str) -> pd.DataFrame:
    """One group's week: a row per slot, a column per day."""
    inst = option.timetable.instance
    length = {c.id: c.length for c in inst.courses if c.id in inst.curricula[group]}
    grid = pd.DataFrame(
        "",
        index=[f"Slot {i}" for i in range(1, inst.slots + 1)],
        columns=DAY_NAMES[: inst.days],
    )
    for p in option.timetable.placements:
        for slot in range(p.slot, p.slot + length.get(p.course, 0)):
            grid.iloc[slot, p.day] = cell_text(p.course, p.room)
    return grid


def as_csv(option: Option) -> bytes:
    length = {c.id: c.length for c in option.timetable.instance.courses}
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\r\n")
    writer.writerow(["course", "day", "first slot", "slots", "room"])
    for p in sorted(option.timetable.placements, key=lambda p: (p.day, p.slot, p.room)):
        writer.writerow([p.course, DAY_NAMES[p.day], p.slot + 1, length[p.course], p.room])
    return text.getvalue().encode("utf-8-sig")  # so that Excel reads it correctly


def show_week(option: Option, group: str) -> None:
    index = list(option.timetable.instance.curricula).index(group)
    st.markdown(f"**Workload score of group {group}: {100 * option.group_stress[index]:.1f}**")
    reasons = option.group_reasons[index]
    st.write(f"Raised by {', '.join(reasons)}." if reasons else "Nothing in this week raises it.")
    if (periods := option.timetable.instance.periods_per_lecture) > 1:
        st.caption(f"These counts are in lectures of {periods} slots.")
    st.table(week_grid(option, group))


def problems() -> dict[str, Path]:
    return {p.stem: p for folder in FOLDERS for p in sorted(folder.glob("*.ctt"))}


def search(path: Path, points: int, seconds: int) -> dict:
    inst = load_ctt(path)
    model = WeekModel(build_network(), inst.slots, inst.periods_per_lecture)
    weight = 100.0 * points  # the score runs from 0 to 1 inside the program
    candidates = generate(inst, model, seconds, stress_weight=weight)
    options = top_options(inst, model, candidates, stress_weight=weight)
    timetables = {f"Option {i}": o for i, o in enumerate(options, 1)}
    in_use = path.with_name("current.sol")
    if options and in_use.exists():
        scorer = Scorer(inst, model, weight)
        timetables["In use now"] = make_option(scorer, "current", read_solution(in_use, inst))
    return {"problem": path.stem, "points": points, "timetables": timetables}


@st.cache_resource
def search_lock() -> threading.Lock:
    """Shared by all visitors. One search already uses every CPU core."""
    return threading.Lock()


def main() -> None:
    st.set_page_config(page_title="Stress-aware timetables", layout="wide")
    st.title("Stress-aware timetables")

    with st.sidebar:
        problem = st.selectbox("Problem", list(problems()))
        points = st.slider(
            "Importance of low stress",
            0,
            20,
            5,
            help="How many points of the competition's own penalty one point of stress is "
            "worth. At 0 the search ignores stress.",
        )
        seconds = st.slider("Search time in seconds", 5, 120, 30, step=5)
        if st.button("Generate", type="primary", width="stretch"):
            with (
                st.spinner("Waiting for another visitor's search to finish"),
                search_lock(),
                st.spinner(f"Searching for {seconds} seconds"),
            ):
                st.session_state.result = search(problems()[problem], points, seconds)

    result = st.session_state.get("result")
    if result is None:
        st.write("Choose a problem and press Generate to get three timetables without clashes.")
        return
    timetables: dict[str, Option] = result["timetables"]
    if not timetables:
        st.error("No timetable without clashes was found. Try a longer search time.")
        return

    names = list(timetables)
    inst = timetables[names[0]].timetable.instance
    st.caption(
        f"Results for {result['problem']} with importance {result['points']}. The workload score "
        "runs from 0 to 100. It is advice from a rough model, not a measurement of stress."
    )
    if inst.seats_short:
        st.info(
            f"The rooms of this problem cannot seat everyone. A room may be up to "
            f"{inst.seats_short} seat too small."
        )

    for column, (name, o) in zip(st.columns(len(names)), timetables.items()):
        with column.container(border=True):
            st.metric(f"{name}, workload score", f"{100 * o.score.stress:.1f}")
            st.write(
                f"Average group {100 * o.score.mean_stress:.1f}, "
                f"worst-off group {100 * o.score.worst_stress:.1f}"
            )
            st.write(f"Competition penalty {sum(o.penalties.values())}")
            st.write(APPROACHES[o.timetable.approach])
            st.download_button(
                "Choose and save as CSV",
                as_csv(o),
                f"{result['problem']}-{name.lower().replace(' ', '-')}.csv",
                "text/csv",
                key=f"save-{name}",
                width="stretch",
            )

    groups = list(inst.curricula)
    group = st.selectbox(
        "Student group", groups, index=int(timetables[names[0]].group_stress.argmax()),
        help="Starts with the group that is worst off in option 1.",
    )
    one, two = st.tabs(["One timetable", "Compare two"])
    with one:
        shown = st.radio("Timetable", names, horizontal=True)
        show_week(timetables[shown], group)
    with two:
        if len(names) < 2:
            st.write("There is only one option to show.")
        else:
            # The last one is the timetable in use now, when there is one.
            for side, (column, default) in enumerate(zip(st.columns(2), (0, len(names) - 1))):
                with column:
                    shown = st.selectbox("Timetable", names, index=default, key=f"side-{side}")
                    show_week(timetables[shown], group)
