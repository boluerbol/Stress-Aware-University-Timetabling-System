"""Compares our three calmest timetables with the one a real college uses.

    python -m experiments.college FOLDER --seconds 60

FOLDER is the output of experiments.convert_edupage. Both approaches start from
nothing: they never see the current timetable, unless --from-current is given.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from timetabler import approach_a
from timetabler.instance import load_ctt
from timetabler.ranking import (
    STRESS_WEIGHT,
    difference,
    generate,
    make_option,
    one_thread_each,
    top_options,
)
from timetabler.report import write_report
from timetabler.scoring import Scorer
from timetabler.stress import WeekModel, variations
from timetabler.timetable import read_solution

FEATURE_NAMES = ["longest day", "idle", "first/last slot", "days", "hard pairs",
                 "biggest gap", "hard on a day", "in a row", "late hard",
                 "single-lecture days"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--problem", default="college-days",
                        help="college-days (teachers keep their days, default) or college")
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--stress-weight", type=float, default=STRESS_WEIGHT)
    parser.add_argument("--home", type=float, default=10, help="importance of days that end early")
    parser.add_argument("--gaps", type=float, default=10, help="importance of short gaps")
    parser.add_argument("--from-current", action="store_true", help="improve the timetable in use")
    parser.add_argument("--stress-aware-a", action="store_true",
                        help="run only approach A with stress in its local search")
    args = parser.parse_args()

    inst = load_ctt(args.folder / f"{args.problem}.ctt")
    inst.home_early, inst.short_gaps = args.home, args.gaps
    model = WeekModel.of(inst)
    scorer = Scorer(inst, model, args.stress_weight)
    current = make_option(scorer, "current", read_solution(args.folder / "current.sol", inst))
    if args.stress_aware_a:
        with one_thread_each(), ProcessPoolExecutor(3, mp_context=get_context("spawn")) as pool:
            runs = [pool.submit(approach_a.solve, scorer, args.seconds, 1000 * args.seed + i, 1)
                    for i in range(3)]
            candidates = [("A", score, plan) for run in runs for score, plan in run.result()]
    else:
        start = [("improved", current.score, current.plan)] if args.from_current else []
        candidates = generate(inst, model, args.seconds, args.seed, stress_weight=args.stress_weight, start=start)
    for name in ("A", "A+", "B", "improved"):
        found = [c for c in candidates if c[0] == name]
        if found:
            best = min(found, key=lambda c: scorer.cost(c[1]))[1]
            print(f"approach {name}: {len(found)} timetables, best has stress "
                  f"{best.stress * 100:.1f}, penalty {best.penalty:.0f}")
    options = top_options(inst, model, candidates, stress_weight=args.stress_weight)

    print(f"\n{'':10}{'stress':>8}{'average':>9}{'worst':>7}{'penalty':>9}{'moved':>7}  "
          + ", ".join(FEATURE_NAMES) + " (average class)")
    for label, o in [("current", current)] + [(f"option {i}", o) for i, o in enumerate(options, 1)]:
        features = np.array(model.features(*scorer.patterns(o.plan))).mean(axis=1)
        better = (o.group_stress < current.group_stress - 1e-9).sum()
        worse = (o.group_stress > current.group_stress + 1e-9).sum()
        s = o.score
        print(f"{label:10}{s.stress * 100:8.1f}{s.mean_stress * 100:9.1f}{s.worst_stress * 100:7.1f}"
              f"{sum(o.penalties.values()):9}{difference(current.plan, o.plan):7.0%}  "
              + ", ".join(f"{v:.1f}" for v in features)
              + f"  {o.timetable.approach}: {better} classes calmer, {worse} worse")

    print("\nDays of the groups, and free slots between lessons:")
    for label, o in [("current", current)] + [(f"option {i}", o) for i, o in enumerate(options, 1)]:
        ends = scorer.day_ends(o.plan)
        group_gaps, teacher_gaps = scorer.gaps(o.plan)
        print(f"{label:10} days {(ends > 0).sum()}, ending after each slot {np.bincount(ends[ends > 0], minlength=inst.slots + 1)[1:]}, "
              f"mean last slot {ends[ends > 0].mean():.2f}, gaps a week: groups {group_gaps.mean():.2f}, "
              f"teachers {teacher_gaps.mean():.2f} (most {teacher_gaps.max()})")

    print("\nStress of option 1 minus current, with changed assumptions:")
    for name, params in variations().items():
        other = Scorer(inst, WeekModel.of(inst, params), 0)
        gain = other.score(options[0].plan).stress - other.score(current.plan).stress
        print(f"  {name}: {gain * 100:+.1f}")

    kind = "stress-aware-a" if args.stress_aware_a else "both"
    page = args.folder / f"compare-{args.problem}-{kind}-{args.stress_weight:g}.html"
    write_report(page, options + [current])
    print(f"\nOpen {page.resolve()}")


if __name__ == "__main__":
    main()
