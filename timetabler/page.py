"""The page of the web app. app.py starts it."""

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import streamlit as st

from . import builder, coach, look
from .bound import stress_limit
from .instance import Instance, load_ctt
from .ranking import Option, generate, make_option, top_options
from .report import DAY_NAMES
from .scoring import Scorer, teachers
from .stress import (
    FEATURES,
    Parameters,
    WeekModel,
    hard_courses,
    subject,
    usual_hard_subjects,
    with_strengths,
)
from .timetable import read_solution

# data/college is not on GitHub. docs/COLLEGE.md says how to make its files.
FOLDERS = [Path(__file__).parent.parent / "data" / name for name in ("college", "itc2007")]
APPROACHES = {
    "A": "Constraint search",
    "A+": "Constraint search, then local search",
    "B": "Genetic algorithm, then local search",
    "improved": "Local search from the timetable in use",
    "current": "Made by the college",
    "you": "Your own moves",
}
STEPS = ["1. Lessons", "2. Rules", "3. Control room"]
SPEEDS = {"Quick, 10 s": 10, "Good, 30 s": 30, "Best, 2 min": 120}
STRENGTHS = {"Off": 0.0, "Weak": 0.5, "Usual": 1.0, "Strong": 2.0}
MINE = "My version"


def readable(name: str) -> str:
    """Names such as TechnicalEnglish_1 are split so that they fit a narrow column."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", name)


def problems() -> dict[str, Path]:
    return {p.stem: p for folder in FOLDERS for p in sorted(folder.glob("*.ctt"))}


@st.cache_data
def subjects(path: Path) -> tuple[list[str], list[str]]:
    """All subjects of a problem, and those that usually count as hard."""
    inst = load_ctt(path)
    return sorted({subject(c.id) for c in inst.courses}), sorted(usual_hard_subjects(inst))


@st.cache_data
def size_of(path: Path) -> tuple[int, ...]:
    inst = load_ctt(path)
    return (sum(c.lectures for c in inst.courses), len(inst.curricula), len(teachers(inst)),
            len(inst.rooms), inst.days, inst.slots)


@st.cache_resource
def search_lock() -> threading.Lock:
    """Shared by all visitors. One search already uses every CPU core."""
    return threading.Lock()


def search(inst: Instance, importance: int, seconds: float, params: Parameters = Parameters(),
           in_use: Path | None = None, improve: bool = False) -> dict:
    """Runs both approaches, or improves the timetable in use. Returns all the control room needs."""
    model = WeekModel.of(inst, params)
    weight = 100.0 * importance  # the score runs from 0 to 1 inside the program
    scorer = Scorer(inst, model, weight)
    current = read_solution(in_use, inst) if in_use is not None and in_use.exists() else None
    start = [("improved", scorer.score(current), current)] if improve and current is not None else []
    candidates = generate(inst, model, seconds, stress_weight=weight, start=start)
    options = top_options(inst, model, candidates, stress_weight=weight)
    timetables = {f"Option {i}": o for i, o in enumerate(options, 1)}
    if options and current is not None:
        timetables["In use now"] = make_option(scorer, "current", current)
    return {"scorer": scorer, "timetables": timetables, "past": [], "moves": {}, "tip": None,
            "limit": stress_limit(inst, model)[0], "rounds": 0}


def search_more(result: dict, seconds: float) -> dict:
    """Continues from the three options. They stay if nothing better turns up."""
    scorer, weight = result["scorer"], result["scorer"].stress_weight
    old = [(o.timetable.approach, o.score, o.plan)
           for name, o in result["timetables"].items() if name.startswith("Option")]
    rounds = result["rounds"] + 1
    found = generate(scorer.inst, scorer.model, seconds, rounds, weight, old)
    options = top_options(scorer.inst, scorer.model, found, stress_weight=weight)
    others = {n: o for n, o in result["timetables"].items() if not n.startswith("Option")}
    timetables = {f"Option {i}": o for i, o in enumerate(options, 1)} | others
    return result | {"timetables": timetables, "rounds": rounds, "tip": None}


def with_progress(work, seconds: float) -> dict:
    """Runs the search beside the page, so that a bar can show the time."""
    bar = st.progress(0.0, "Waiting for another visitor's search to finish")
    with search_lock(), ThreadPoolExecutor(1) as pool:
        job, start = pool.submit(work), time.perf_counter()
        while not job.done():
            passed = time.perf_counter() - start
            if passed < seconds:
                message = f"Trying thousands of weeks, {seconds - passed:.0f} seconds left"
            elif passed < seconds + 5:
                message = "Checking the best ones for clashes"
            else:
                message = (f"This takes longer than planned. Still working, {passed:.0f} "
                           "seconds so far. Please keep this page open.")
            bar.progress(min(0.99, passed / (seconds + 4)), message)
            time.sleep(0.2)
        result = job.result()
    bar.empty()
    return result


# ---------------------------------------------------------------- 1. Lessons


def load_draft(draft: builder.Draft) -> None:
    """Shows other tables. New keys make Streamlit forget the edits of the old ones."""
    st.session_state.draft = draft
    st.session_state.version = st.session_state.get("version", 0) + 1


def clock_inputs(box, first: str, minutes: int, pause: int, key: str) -> tuple[str, int, int]:
    """When the first lesson starts, and how long lessons and breaks are."""
    a, b = box.columns(2)
    minutes = a.number_input("Minutes each", 20, 180, minutes, 5, key=f"minutes-{key}")
    pause = b.number_input("Break", 0, 60, pause, 5, key=f"pause-{key}")
    hour, minute = map(int, first.split(":"))
    start = box.time_input("First lesson", f"{hour:02}:{minute:02}", key=f"first-{key}")
    return f"{start:%H:%M}", int(minutes), int(pause)


def show_times(times: list[str], lunch_after: int = 0) -> None:
    parts = [f"slot {i} {t}" for i, t in enumerate(times, 1)]
    if lunch := builder.lunch_time(times, lunch_after):
        parts.insert(lunch_after, f"lunch {lunch}")
    st.caption("Times of a day: " + ", ".join(parts) + ".")


def lessons_step() -> tuple[str, builder.Draft | None, Path | None, list[str], list[str]]:
    source = st.segmented_control(
        "What do you want to plan?", ["My own timetable", "A ready-made problem"],
        default="My own timetable", required=True, key="source",
    )
    if source == "A ready-made problem":
        known = problems()
        name = st.selectbox("Problem", list(known), key="problem",
                            help="Real university problems from a competition, ITC-2007.")
        everything, usual = subjects(known[name])
        hard = st.multiselect(
            "Hard subjects", everything, usual, format_func=readable, key=f"hard-{name}",
            help="The first choice is a guess from the names. Competition problems have only "
            "codes, so there it is the courses with 5 or more lectures a week.",
        )
        slots = size_of(known[name])[-1]
        times = builder.read_times(known[name].with_name("times.txt"), slots)
        if times is None:
            st.write("This problem has no clock times. Set them as you like. They change nothing in the search.")
            times = builder.slot_times(*clock_inputs(st.container(), "08:30", 80, 10, name), slots)
        show_times(times, load_ctt(known[name]).lunch_after)
        return name, None, known[name], hard, times

    if "draft" not in st.session_state:
        load_draft(builder.example())
    draft, version = st.session_state.draft, st.session_state.version
    st.write("This is an invented example. Change it, start empty, or bring your list from Excel.")
    with st.container(horizontal=True, vertical_alignment="bottom"):
        if st.button("Start empty", icon=":material/note_add:"):
            load_draft(builder.empty())
            st.rerun()
        if st.button("Show the example", icon=":material/restart_alt:"):
            load_draft(builder.example())
            st.rerun()
        with st.popover("Open an Excel file", icon=":material/upload_file:"):
            st.write("Needs a sheet called Lessons with the columns Subject, Teacher, Groups and "
                     "Lessons a week. The file you save here is a good template.")
            file = st.file_uploader("Excel file", ["xlsx"], key=f"file-{version}")
            if file is not None:
                try:
                    load_draft(builder.from_excel(file))
                except ValueError as error:
                    st.error(str(error))
                else:
                    st.rerun()
        save = st.container(width="content")

    lessons = st.data_editor(
        draft.lessons, num_rows="dynamic", hide_index=True, width="stretch", key=f"lessons-{version}",
        column_config={
            "Subject": st.column_config.TextColumn(width="medium"),
            "Groups": st.column_config.TextColumn(
                help="Several groups with a comma between them sit in the same lesson.", width="medium"),
            "Lessons a week": st.column_config.NumberColumn(min_value=1, max_value=20, step=1, default=1),
            "Students": st.column_config.NumberColumn(min_value=0, max_value=2000, step=1, default=25),
            "Hard": st.column_config.CheckboxColumn(
                help="Hard lessons in a row or late in the day cost calm points.", default=False),
            "Room type": st.column_config.TextColumn(
                help="Only for lessons that need a special room, such as Computers or Gym. "
                "Write the same word next to the room.", default=""),
        },
    )
    left, middle, right = st.columns([4, 5, 3])
    with left:
        st.subheader("Rooms")
        rooms = st.data_editor(
            draft.rooms, num_rows="dynamic", hide_index=True, width="stretch", key=f"rooms-{version}",
            column_config={
                "Seats": st.column_config.NumberColumn(min_value=1, max_value=5000, step=1, default=30),
                "Type": st.column_config.TextColumn(
                    help="A room with a type is kept for the lessons that need it. "
                    "Leave this empty for ordinary rooms.", default="")})
    with middle:
        st.subheader("When teachers are away")
        teachers = st.data_editor(
            draft.teachers, num_rows="dynamic", hide_index=True, width="stretch",
            key=f"teachers-{version}",
            column_config={
                "Days off": st.column_config.MultiselectColumn(options=DAY_NAMES[:6]),
                "Hours off": st.column_config.MultiselectColumn(
                    options=builder.hour_choices(6, 10),
                    help="Mon 1 is slot 1 on Monday. Every day 1 is slot 1 of all days.")})
    with right:
        st.subheader("The week")
        a, b = st.columns(2)
        days = a.number_input("Days", 1, 6, draft.days, key=f"days-{version}")
        slots = b.number_input("Lessons a day", 2, 10, draft.slots, key=f"slots-{version}")
        clock = clock_inputs(st.container(), draft.first_lesson, draft.minutes, draft.pause, version)
        a, b = st.columns(2)
        lunch_after = a.number_input("Lunch after slot", 0, 10, draft.lunch_after, key=f"lunch-{version}",
                                     help="0 means no lunch break. Lunch counts as a real break: lessons before "
                                     "and after it are not in a row.")
        lunch_minutes = b.number_input("Lunch minutes", 10, 180, draft.lunch_minutes, 5,
                                       key=f"lunch-minutes-{version}", disabled=lunch_after == 0)
    edited = builder.Draft(lessons, teachers, rooms, int(days), int(slots), *clock,
                           int(lunch_after), int(lunch_minutes))
    show_times(edited.times(), edited.lunch_after)
    save.download_button("Save my lists", builder.to_excel(edited), "my-lessons.xlsx",
                         icon=":material/save:", on_click="ignore")
    return "My timetable", edited, None, [], edited.times()


def start_panel(name: str, draft, path, hard: list[str], times: list[str]) -> None:
    left, right = st.columns(2)
    # A whole college has many times more lessons than the example, so it needs a longer search.
    real = path is not None and path.with_name("current.sol").exists()
    speed = left.segmented_control("Search time", list(SPEEDS), default="Best, 2 min" if real else "Quick, 10 s",
                                   required=True, key="speed-real" if real else "speed")
    importance = right.slider(
        "Importance of calm", 0, 20, 10, key="importance",
        help="The other goals are the competition's own: spread each course over the week, "
        "no lonely lessons, enough seats. At 0 the search ignores stress.",
    )
    improve = real and left.toggle(
        "Start from the timetable in use", True, key="improve",
        help="The search improves the timetable you have. Switch it off to let both approaches start from nothing.",
    )
    home = left.slider(
        "Importance of going home early", 0, 20, 10, key="home",
        help="Late days cost points, and the last slots cost the most. This is a wish, not a stress measurement.",
    )
    gaps = right.slider(
        "Importance of short gaps", 0, 20, 10, key="gaps",
        help="Free slots between lessons cost points, for every group and for every teacher.",
    )
    troubles = builder.check(draft) if draft else []
    for trouble in troubles[:6]:
        st.warning(trouble)
    if not st.button("Create my timetable", type="primary", width="stretch", key="create",
                     icon=":material/play_arrow:", disabled=bool(troubles)):
        return
    if draft:
        inst, in_use = builder.build(draft), None
    else:
        inst = load_ctt(path)
        inst.hard_subjects = set(hard)
        in_use = path.with_name("current.sol")
    inst.home_early, inst.short_gaps = home, gaps
    params = with_strengths({f: STRENGTHS[st.session_state.get(f"rule-{f}", "Usual")] for f in FEATURES})
    seconds = SPEEDS[speed]
    result = with_progress(lambda: search(inst, importance, seconds, params, in_use, improve), seconds)
    if not result["timetables"]:
        st.error("No timetable without clashes was found. Try a longer search time, more rooms or "
                 "fewer days and hours off.")
        return
    st.session_state.result = result | {"name": name, "times": times, "id": time.time()}
    st.session_state.pop("shown", None)
    st.session_state.go = STEPS[2]
    st.rerun()


# ------------------------------------------------------------------ 2. Rules


def rules_step() -> None:
    st.subheader("What makes a week stressful?")
    st.write(
        "Each rule a week breaks raises the chance of an overloaded week, and with it the stress. "
        "Change a strength if you see it differently. It counts from the next timetable you create."
    )
    for i, column in enumerate(st.columns(2, gap="large")):
        with column:
            for feature in list(FEATURES)[i::2]:
                name, advice = coach.ADVICE[feature]
                st.select_slider(f"**{name[0].upper() + name[1:]}**", list(STRENGTHS), "Usual",
                                 key=f"rule-{feature}", help=advice)
    st.caption(
        "Only the effect of early lessons comes from a sleep study. The other strengths are common "
        "sense, not measurements. No student was asked, so calm is a prediction of a rough model. "
        "Going home early and short gaps are separate wishes, set in the first step."
    )


# ----------------------------------------------------------- 3. Control room


def badges(option: Option, result: dict) -> list[tuple[str, bool]]:
    inst = option.timetable.instance
    value = dict(zip(FEATURES, option.features.T))
    goals = [
        ("No long waits", value["BiggestGap"] <= 1),
        ("Hard lessons apart", value["HardPairs"] == 0),
        ("Room to breathe", value["LongestRun"] < 4),
        ("A free day", value["CampusDays"] < inst.days),
    ]
    earned = [("No clashes", True)]
    if option.score.stress - result["limit"] < 1e-6:
        earned.append(("The calmest possible", True))
    for name, reached in goals:
        text = name if reached.all() else f"{name}: {reached.sum()} of {len(reached)} groups"
        earned.append((text, bool(reached.all())))
    if (now := result["timetables"].get("In use now")) and option is not now:
        earned.append(("Calmer than the one in use", option.score.stress < now.score.stress))
    return earned


def clock(minutes: float) -> str:
    return f"{int(minutes) // 60:02}:{int(minutes) % 60:02}"


def end_times(result: dict, option: Option) -> tuple[np.ndarray, list[int]]:
    """group x day: after how many slots the day ends, and the minute of the day at which each slot ends."""
    ends = result["scorer"].day_ends(option.plan)
    clocks = [t.split("-")[1].split(":") for t in result["times"]]
    return ends, [0] + [60 * int(h) + int(m) for h, m in clocks]


def usual_end(result: dict, option: Option) -> str:
    ends, minutes = end_times(result, option)
    return clock(np.array(minutes)[ends[ends > 0]].mean())


def ends_panel(result: dict, name: str, option: Option) -> None:
    inst = result["scorer"].inst
    ends, minutes = end_times(result, option)
    late = max(1, inst.slots - inst.slots // 5)  # the last fifth of the day is late
    groups, staff = result["scorer"].gaps(option.plan)
    st.subheader("When groups go home")
    text = (f"In {name}, a day ends at **{usual_end(result, option)}** on average. {(ends > late).sum()} of "
            f"{(ends > 0).sum()} days end after {clock(minutes[late])}. Free slots between lessons in a week: "
            f"{groups.mean():.1f} for a group and {staff.mean():.1f} for a teacher.")
    now = result["timetables"].get("In use now")
    if now and now is not option:
        before, _ = end_times(result, now)
        g, t = result["scorer"].gaps(now.plan)
        text += (f" In the timetable in use now, a day ends at {usual_end(result, now)}, {(before > late).sum()} of "
                 f"{(before > 0).sum()} days end late, and the free slots are {g.mean():.1f} and {t.mean():.1f}.")
    st.write(text)
    st.html(look.grid(list(inst.curricula), [
        (day, [(clock(minutes[e]) if e else "free", (e / inst.slots) ** 5) for e in ends[:, d]])
        for d, day in enumerate(DAY_NAMES[: inst.days])]))


def play(result: dict, plan: np.ndarray) -> None:
    """Shows a changed plan as "My version" and remembers the one before it."""
    option = make_option(result["scorer"], "you", plan)  # raises if there is a clash
    shown = st.session_state.shown
    result["past"].append((result["timetables"].get(MINE), shown))
    best = min(o.score.stress for n, o in result["timetables"].items() if n.startswith("Option"))
    if option.score.stress < best - 1e-9 and not result.get("won"):
        result["won"] = st.session_state.party = True
    result["timetables"][MINE], result["tip"] = option, None
    st.session_state.show = MINE


def undo(result: dict) -> None:
    before, shown = result["past"].pop()
    if before is None:
        del result["timetables"][MINE]
    else:
        result["timetables"][MINE] = before
    result["tip"] = None
    st.session_state.show = shown


def calm_after(result: dict, option: Option, course: int, old: int) -> dict[int, float]:
    """Free places of one lesson -> change in calm. Remembered, because it takes a moment."""
    key = (option.plan.tobytes(), course, old)
    if key not in result["moves"]:
        scorer = result["scorer"]
        now = coach.calm(scorer.model, option.score.stress)
        result["moves"][key] = {
            p: round(coach.calm(scorer.model, stress) - now, 1) + 0.0
            for p, stress in coach.destinations(scorer, option.plan, course, old).items()
        }
    return result["moves"][key]


def tiles(result: dict, option: Option, week: list[tuple]) -> list[dict]:
    inst = option.timetable.instance
    number = {c.id: i for i, c in enumerate(inst.courses)}
    color = {s: look.TILES[i % len(look.TILES)]
             for i, s in enumerate(dict.fromkeys(subject(c.id) for c in inst.courses))}
    found = []
    for cid, day, slot, length, title, detail, hard in week:
        old = day * inst.slots + slot
        found.append({
            "course": number[cid], "old": old, "day": day, "slot": slot, "length": length,
            "title": title, "detail": detail, "hard": hard, "color": color[subject(cid)],
            "to": {str(p): gain for p, gain in calm_after(result, option, number[cid], old).items()},
        })
    return found


def coach_panel(result: dict, option: Option, group: str | None) -> None:
    scorer: Scorer = result["scorer"]
    inst, model = scorer.inst, scorer.model
    with st.container(border=True, key="coach"):
        st.subheader("Coach")
        if group:
            index = list(inst.curricula).index(group)
            level = coach.calm(model, option.group_stress[index])
            busy, hard = scorer.patterns(option.plan)
            causes = coach.causes(model, busy[index], hard[index])
            if causes:
                st.write(f"Group {group} has a calm level of {level:.0f}. These things cost the most:")
                spoken = " ".join(f"{c.name[0].upper() + c.name[1:]}. {c.advice}" for c in causes[:3])
                st.html(look.why([(f"{c.name[0].upper() + c.name[1:]} ({c.value})", c.points, c.advice)
                                  for c in causes[:3]]))
            else:
                st.write(f"Group {group} has a calm level of {level:.0f}. Nothing in this week costs points.")
                spoken = "Nothing in this week costs points."
            look.voice(f"Group {group} has a calm level of {level:.0f}. {spoken}")
        if st.button("Find the best move", key="tip", width="stretch", icon=":material/lightbulb:"):
            with st.spinner("Trying every lesson in every place"):
                result["tip"] = (option.plan, coach.best_move(scorer, option.plan))
        if result["tip"] and result["tip"][0] is option.plan:
            move = result["tip"][1]
            if move is None:
                st.write("No single move makes this timetable calmer.")
            else:
                place = [f"{DAY_NAMES[p // inst.slots]}, slot {p % inst.slots + 1} ({result['times'][p % inst.slots]})"
                         for p in (move.old, move.new)]
                gain = coach.calm(model, move.stress) - coach.calm(model, option.score.stress)
                course = inst.courses[move.course].id
                groups = ", ".join(g for g, members in inst.curricula.items() if course in members)
                st.write(f"Move **{readable(subject(course))}** ({groups}) from {place[0]} to "
                         f"{place[1]}. The whole timetable gets {gain:.1f} points calmer.")
                if st.button("Do it", key="do-it", type="primary", width="stretch"):
                    play(result, coach.move(option.plan, move.course, move.old, move.new))
                    st.rerun()
        st.caption("The coach thinks with this project's own Bayesian network, not a chat service.")


def scan_table(result: dict, option: Option) -> str:
    scorer = result["scorer"]
    points = [{c.feature: c.points for c in coach.causes(scorer.model, busy, hard)}
              for busy, hard in zip(*scorer.patterns(option.plan))]
    rows = [(name[0].upper() + name[1:], [p.get(feature, 0.0) for p in points])
            for feature, (name, _) in coach.ADVICE.items()]
    return look.scan(list(scorer.inst.curricula), rows)


def control_room() -> None:
    result = st.session_state.get("result")
    if result is None:
        st.write("Your three calmest timetables appear here. Go to the first step and press "
                 "**Create my timetable**.")
        return
    timetables: dict[str, Option] = result["timetables"]
    scorer: Scorer = result["scorer"]
    inst, model = scorer.inst, scorer.model
    if st.session_state.pop("party", False):
        st.balloons()
        st.success("You beat the computer. Your version is calmer than its best option.")
    if inst.seats_short:
        st.info(f"The rooms cannot seat everyone. A room may be up to {inst.seats_short} seats too small.")

    hard = {c.id for c, is_hard in zip(inst.courses, hard_courses(inst)) if is_hard}
    best_calm = coach.calm(model, result["limit"])
    names = list(timetables)
    # Two in a row keep their shape when "In use now" and "My version" join the three.
    for row in range(0, len(names), 3):
        for column, name in zip(st.columns(3), names[row : row + 3]):
            option = timetables[name]
            worst = coach.calm(model, option.score.worst_stress)
            with column.container(border=True, height="stretch", key=f"card-{name}"):
                st.html(look.medal(name, coach.calm(model, option.score.stress), best_calm,
                                   f"{APPROACHES[option.timetable.approach]}. Least calm group: {worst:.0f}. "
                                   f"Groups go home at {usual_end(result, option)} on average",
                                   badges(option, result)))
                st.download_button(
                    "Choose and save in Excel",
                    builder.timetable_excel(
                        builder.views(option.timetable.placements, inst, hard, readable),
                        inst.days, result["times"], inst.lunch_after),
                    f"{result['name']}-{name}.xlsx".lower().replace(" ", "-"),
                    key=f"save-{name}", width="stretch", on_click="ignore", icon=":material/download:")

    left, right = st.columns([2, 1], vertical_alignment="center")
    top = min((o.score.stress, n) for n, o in timetables.items())
    left.write(
        f"**{top[1]} is {best_calm - coach.calm(model, top[0]):.1f} calm points below the limit of "
        f"{best_calm:.0f}.** No timetable for these lessons can pass the limit. It gives every group its "
        "best week as if it were alone, so the real best is somewhere between the two."
    )
    if right.button("Keep improving, 30 s", key="more", width="stretch", icon=":material/rocket_launch:"):
        st.session_state.result = with_progress(lambda: search_more(result, 30), 30)
        st.session_state.pop("shown", None)
        st.rerun()

    if (wanted := st.session_state.pop("show", None)) in timetables:
        st.session_state.shown = wanted
    if st.session_state.get("shown") not in timetables:
        st.session_state.shown = names[0]
    st.subheader("Look closer and move lessons")
    with st.container(horizontal=True, vertical_alignment="bottom"):
        shown = st.segmented_control("Timetable", names, key="shown", required=True)
        kinds = {v.kind: v for v in builder.views(timetables[shown].timetable.placements, inst, hard, readable)}
        kind = st.segmented_control("Seen by", list(kinds), default="Group", key="kind", required=True)
        weeks = kinds[kind].weeks
        first = int(timetables[names[0]].group_stress.argmax()) if kind == "Group" else 0
        who = st.selectbox(kind, list(weeks), index=first, key=f"who-{kind}-{result['id']}", width=260,
                           help="Starts with the group that is least calm in option 1.")
        if st.button("Undo", disabled=not result["past"], key="undo", icon=":material/undo:"):
            undo(result)
            st.rerun()
    option = timetables[shown]
    left, right = st.container(key="desk").columns([2.6, 1], gap="medium")
    with left:
        # A new key after every move, so that the board starts with nothing in hand.
        moved = look.board(tiles(result, option, weeks[who]), DAY_NAMES[: inst.days], result["times"],
                           inst.lunch_after, key=f"board-{result['id']}-{shown}-{who}-{len(result['past'])}")
        if moved and moved["new"] in calm_after(result, option, moved["course"], moved["old"]):
            play(result, coach.move(option.plan, moved["course"], moved["old"], moved["new"]))
            st.rerun()
    with right:
        coach_panel(result, option, who if kind == "Group" else None)
    with st.container(border=True, key="ends"):
        ends_panel(result, shown, option)
    with st.container(border=True, key="scan"):
        st.subheader("Stress scan")
        st.write("Every group at once. The number is what each reason costs in calm points.")
        st.html(scan_table(result, option))
    st.caption(
        f"Calm runs from 0 to 100, from the worst to the best week the model knows. {shown} has a "
        f"stress score of {100 * option.score.stress:.1f} and a competition penalty of "
        f"{sum(option.penalties.values())}. Calm is advice from a rough model, not a measurement."
    )


def banner(name: str, draft: builder.Draft | None, path: Path | None) -> None:
    """The hologram shows the open timetable in the control room, and the plan before that."""
    result = st.session_state.get("result")
    if result and st.session_state.get("step") == STEPS[2]:
        shown = st.session_state.get("show") or st.session_state.get("shown")
        shown = shown if shown in result["timetables"] else next(iter(result["timetables"]))
        option, scorer = result["timetables"][shown], result["scorer"]
        inst = scorer.inst
        in_class = (scorer.members @ inst.occupied(option.plan) > 0).sum(axis=0)
        look.hologram(
            f"Calm level {coach.calm(scorer.model, option.score.stress):.0f}",
            f"{shown}. The height of a tower is the number of groups in class. Amber marks the busiest time. "
            "Drag to turn it.",
            [(f"{coach.calm(scorer.model, result['limit']):.0f}", "is the limit"), (0, "clashes"),
             (int(option.plan.sum()), "lessons placed"), (len(inst.curricula), "groups")],
            DAY_NAMES[: inst.days], inst.slots, in_class.reshape(inst.days, inst.slots).tolist())
        return
    if draft:
        lessons, groups, teachers, rooms = builder.totals(draft)
        days, slots = draft.days, draft.slots
    else:
        lessons, groups, teachers, rooms, days, slots = size_of(path)
    look.hologram(
        "Timetable Core", "Builds a week without clashes, predicts its stress and shows you how to lower it.",
        [(lessons, "lessons"), (groups, "groups"), (teachers, "teachers"), (rooms, "rooms")],
        DAY_NAMES[:days], slots, None)


def main() -> None:
    st.set_page_config(page_title="Timetable Core", page_icon=":material/hub:", layout="wide",
                       initial_sidebar_state="collapsed")
    if "go" in st.session_state:
        st.session_state.step = st.session_state.pop("go")
    st.html(look.CSS)
    top = st.container()  # filled last, when the numbers for it are known
    lessons, rules, room = st.tabs(STEPS, key="step", on_change="rerun")
    with rules:  # first, because the start panel reads the strengths
        rules_step()
    with lessons:
        chosen = lessons_step()
    with top:
        banner(*chosen[:3])
    with lessons:
        start_panel(*chosen)
    with room:
        control_room()
