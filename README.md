# Stress-aware university timetabling

Builds university timetables without clashes, predicts how stressful each one
is for students with a Bayesian network, and shows the three calmest ones. A
person makes the final choice.

- **Approach A:** constraint search (backtracking, most-constrained lecture
  first, forward checking, AC-3, random restarts), then local search.
- **Approach B:** a genetic algorithm that starts from A's timetables and aims
  for low stress.

[docs/DESIGN.md](docs/DESIGN.md) explains how it works, what is assumed, and the
first results. [docs/AI_USE.md](docs/AI_USE.md) says how AI was used.

## Run it

You need Python 3.10 or newer. In a terminal, inside this folder:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m timetabler data/itc2007/comp01.ctt --seconds 60
```

On Linux or macOS the second line is `source .venv/bin/activate`.

The last line prints the path of an HTML page. Open it in a browser, compare the
three options and press "Choose this timetable" to save one as a CSV file.

## Test it

```
python -m pytest
python -m experiments.csp_ablation comp01 comp02 --runs 10 --seconds 5
python -m experiments.compare comp01 comp02 --seconds 20 --seeds 2
```

## Where things are

| File | What it does |
| --- | --- |
| `timetabler/instance.py` | reads a problem file |
| `timetabler/csp.py` | constraint solver |
| `timetabler/approach_a.py` | restarts and local search |
| `timetabler/approach_b.py` | genetic algorithm |
| `timetabler/bayes.py` | variable elimination and parameter learning |
| `timetabler/stress.py` | the stress network and its numbers |
| `timetabler/scoring.py` | fast scoring used by both approaches |
| `timetabler/timetable.py` | room assignment and the independent clash checker |
| `timetabler/ranking.py` | runs both approaches and picks three options |
| `timetabler/report.py` | the HTML page |
