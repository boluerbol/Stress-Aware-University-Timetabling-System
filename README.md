# Stress-aware university timetabling

Builds university timetables without clashes, predicts how stressful each one
is for students with a Bayesian network, and shows the three calmest ones. A
person makes the final choice.

- **Approach A:** constraint search (backtracking, most-constrained lecture
  first, forward checking, AC-3, random restarts), then local search.
- **Approach B:** a genetic algorithm that starts from A's timetables and aims
  for low stress.

[docs/COLLEGE.md](docs/COLLEGE.md) compares our timetables with the one a real
college uses. [docs/DESIGN.md](docs/DESIGN.md) explains how it works, what is assumed, and the
first results. [docs/AI_USE.md](docs/AI_USE.md) says how AI was used,
and [docs/IMPROVE.md](docs/IMPROVE.md) what should come next.

**Try it online:** [Timetable Core](https://stress-aware-university-timetabling-system-6su6qfugizvvuvvrpsq.streamlit.app/).
If it is asleep, one click wakes it.

![A group's week as a board, with the coach beside it](docs/app.png)

## What the app does

1. **Lessons:** type your lessons, teachers, their free days and hours, and rooms
   (also special ones, such as a computer lab) into tables, or
   open them from Excel. A ready-made competition problem works too.
2. **Rules:** ten things that make a week stressful, each with a strength you can
   change.
3. **Control room:** compare the three calmest timetables, drag lessons to other places
   and see at once what that does, or ask the coach for the best move. The
   stress scan shows every group at once. Save the
   one you choose in Excel, as seen by groups, teachers and rooms.

## Run it

You need Python 3.11 or newer from [python.org](https://www.python.org/downloads/).

**On Windows:** double-click `run_app.bat`. The first start installs what the app
needs into a `.venv` folder here, which takes a few minutes. The app then opens
in your browser. Close the black window to stop it.

**In a terminal**, inside this folder:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m streamlit run app.py
```

On Linux or macOS the second line is `source .venv/bin/activate`.

Without the app, `python -m timetabler data/itc2007/comp01.ctt --seconds 60` writes
the three options to an HTML page and prints where it is.

[docs/DEPLOY.md](docs/DEPLOY.md) explains how to put the app online.

## Test it

```
python -m pytest
python -m experiments.csp_ablation comp01 comp02 --runs 10 --seconds 5
python -m experiments.compare comp01 comp02 --seconds 20 --seeds 2
```

## Where things are

| File | What it does |
| --- | --- |
| `app.py`, `timetabler/page.py` | the web app |
| `timetabler/look.py` | its colours, hologram and board |
| `timetabler/builder.py` | a teacher's tables, and Excel files |
| `timetabler/coach.py` | explains a week and finds better moves |
| `timetabler/instance.py` | reads a problem file |
| `timetabler/csp.py` | constraint solver |
| `timetabler/approach_a.py` | restarts and local search |
| `timetabler/approach_b.py` | genetic algorithm |
| `timetabler/bayes.py` | variable elimination and parameter learning |
| `timetabler/stress.py` | the stress network and its numbers |
| `timetabler/scoring.py` | fast scoring used by both approaches |
| `timetabler/timetable.py` | room assignment and the independent clash checker |
| `timetabler/ranking.py` | runs both approaches, improves their best timetables, picks three options |
| `timetabler/bound.py` | a stress that no timetable can beat |
| `timetabler/report.py` | the HTML page |
