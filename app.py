"""The web app. Start it with: python -m streamlit run app.py"""

import csv
import io
from pathlib import Path

import pandas as pd
import streamlit as st

from timetabler.instance import load_ctt
from timetabler.ranking import Option, generate, top_options
from timetabler.report import DAY_NAMES
from timetabler.stress import WeekModel, build_network

DATA = Path(__file__).parent / "data" / "itc2007"
APPROACHES = {"A": "constraint search", "B": "genetic algorithm"}


def week_grid(option: Option, group: str) -> pd.DataFrame:
    """One group's week: a row per slot, a column per day."""
    inst = option.timetable.instance
    courses = set(inst.curricula[group])
    grid = pd.DataFrame(
        "",
        index=[f"Slot {i}" for i in range(1, inst.slots + 1)],
        columns=DAY_NAMES[: inst.days],
    )
    for p in option.timetable.placements:
        if p.course in courses:
            grid.iloc[p.slot, p.day] = f"{p.course}, room {p.room}"
    return grid


def as_csv(option: Option) -> bytes:
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\r\n")
    writer.writerow(["course", "day", "slot", "room"])
    for p in sorted(option.timetable.placements, key=lambda p: (p.day, p.slot, p.room)):
        writer.writerow([p.course, DAY_NAMES[p.day], p.slot + 1, p.room])
    return text.getvalue().encode("utf-8-sig")  # so that Excel reads it correctly


def show_week(option: Option, group: str) -> None:
    index = list(option.timetable.instance.curricula).index(group)
    st.markdown(f"**Workload score of group {group}: {100 * option.group_stress[index]:.1f}**")
    reasons = option.group_reasons[index]
    st.write(f"Raised by {', '.join(reasons)}." if reasons else "Nothing in this week raises it.")
    st.table(week_grid(option, group))


def search(problem: str, points: int, seconds: int) -> dict:
    inst = load_ctt(DATA / f"{problem}.ctt")
    model = WeekModel(build_network(), inst.slots)
    weight = 100.0 * points  # the score runs from 0 to 1 inside the program
    candidates = generate(inst, model, seconds, stress_weight=weight)
    return {
        "problem": problem,
        "points": points,
        "options": top_options(inst, model, candidates, stress_weight=weight),
    }


def main() -> None:
    st.set_page_config(page_title="Stress-aware timetables", layout="wide")
    st.title("Stress-aware timetables")

    with st.sidebar:
        problem = st.selectbox("Problem", sorted(p.stem for p in DATA.glob("*.ctt")))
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
            with st.spinner(f"Searching for {seconds} seconds"):
                st.session_state.result = search(problem, points, seconds)

    result = st.session_state.get("result")
    if result is None:
        st.write("Choose a problem and press Generate to get three timetables without clashes.")
        return
    options: list[Option] = result["options"]
    if not options:
        st.error("No timetable without clashes was found. Try a longer search time.")
        return

    inst = options[0].timetable.instance
    st.caption(
        f"Results for {result['problem']} with importance {result['points']}. The workload score "
        "runs from 0 to 100. It is advice from a rough model, not a measurement of stress."
    )
    if inst.seats_short:
        st.info(
            f"The rooms of this problem cannot seat everyone. A room may be up to "
            f"{inst.seats_short} seat too small."
        )

    names = [f"Option {i}" for i in range(1, len(options) + 1)]
    for column, name, o in zip(st.columns(len(options)), names, options):
        with column.container(border=True):
            st.metric(f"{name}, workload score", f"{100 * o.score.stress:.1f}")
            st.write(
                f"Average group {100 * o.score.mean_stress:.1f}, "
                f"worst-off group {100 * o.score.worst_stress:.1f}"
            )
            st.write(f"Competition penalty {sum(o.penalties.values())}")
            st.write(f"Approach {o.timetable.approach}, {APPROACHES[o.timetable.approach]}")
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
        "Student group", groups, index=int(options[0].group_stress.argmax()),
        help="Starts with the group that is worst off in option 1.",
    )
    one, two = st.tabs(["One timetable", "Compare two"])
    with one:
        shown = st.radio("Timetable", names, horizontal=True)
        show_week(options[names.index(shown)], group)
    with two:
        if len(options) < 2:
            st.write("There is only one option to show.")
        else:
            for column, default in zip(st.columns(2), (0, 1)):
                with column:
                    shown = st.selectbox("Timetable", names, index=default, key=f"side-{default}")
                    show_week(options[names.index(shown)], group)


# The search starts extra processes, which load this file again on Windows.
# Without this line each of them would try to draw the page.
if __name__ == "__main__":
    main()
