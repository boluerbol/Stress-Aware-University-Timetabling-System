"""Compares approach A, a stress-aware A, and approach B.

    python -m experiments.compare comp01 comp02 --seconds 20 --seeds 2

It then re-scores the results after changing the assumed numbers of the stress
model, to see whether the conclusion depends on them.
"""

import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from timetabler import approach_a, approach_b
from timetabler.instance import load_ctt
from timetabler.ranking import STRESS_WEIGHT, one_thread_each
from timetabler.scoring import Scorer
from timetabler.stress import WeekModel, build_network, variations

DATA = Path(__file__).parent.parent / "data" / "itc2007"
FIRST, RANKED, AWARE, GENETIC = "A, not ranked", "A, ranked", "A, stress-aware", "B, genetic"
METHODS = [FIRST, RANKED, AWARE, GENETIC]


def run(job):
    problem, method, seed, seconds = job
    inst = load_ctt(DATA / f"{problem}.ctt")
    model = WeekModel(build_network(), inst.slots, inst.periods_per_lecture)
    if method == RANKED:  # the same timetables as FIRST, but chosen by stress
        found = approach_a.solve(Scorer(inst, model, 0), seconds, seed)
    elif method == AWARE:
        found = approach_a.solve(Scorer(inst, model, STRESS_WEIGHT), seconds, seed, count=3)
    else:
        found = approach_b.solve(Scorer(inst, model, STRESS_WEIGHT), seconds, seed)

    rows = []
    for name in [FIRST, RANKED] if method == RANKED else [method]:
        row = {"problem": problem, "method": name, "seed": seed, "found": bool(found)}
        rows.append(row)
        if not found:
            continue
        if name == FIRST:
            score, plan = min(found, key=lambda f: f[0].penalty)
        else:
            balance = Scorer(inst, model, STRESS_WEIGHT)
            score, plan = min(found, key=lambda f: balance.cost(f[0]))
        row |= {"stress": 100 * score.stress, "average": 100 * score.mean_stress,
                "worst": 100 * score.worst_stress, "penalty": score.penalty}
        for label, params in variations().items():
            other = WeekModel(build_network(params), inst.slots, inst.periods_per_lecture)
            row[label] = 100 * Scorer(inst, other, 0).score(plan).stress
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("problems", nargs="+")
    parser.add_argument("--seconds", type=float, default=20)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--output", type=Path, default=Path("output/compare.csv"))
    args = parser.parse_args()

    jobs = [(p, m, s, args.seconds) for p in args.problems for m in (RANKED, AWARE, GENETIC)
            for s in range(args.seeds)]
    # One job per core: the searches are limited by time, so sharing is unfair.
    with one_thread_each(), ProcessPoolExecutor(os.cpu_count(), mp_context=get_context("spawn")) as pool:
        rows = [row for rows in pool.map(run, jobs) for row in rows]

    args.output.parent.mkdir(parents=True, exist_ok=True)
    columns = ["problem", "method", "seed", "found", "stress", "average", "worst", "penalty"]
    with open(args.output, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, columns + list(variations()))
        writer.writeheader()
        writer.writerows(rows)

    def mean(problem, method, column):
        values = [r[column] for r in rows
                  if (r["problem"], r["method"]) == (problem, method) and r["found"]]
        return np.mean(values) if values else np.nan

    print(f"{'problem':8} {'method':16} {'stress':>7} {'average':>8} {'worst':>6} {'penalty':>8}")
    for p in args.problems:
        for m in METHODS:
            v = [mean(p, m, c) for c in ("stress", "average", "worst", "penalty")]
            print(f"{p:8} {m:16} {v[0]:7.1f} {v[1]:8.1f} {v[2]:6.1f} {v[3]:8.0f}")

    print("\nStress points saved by B compared with A not ranked")
    for label in ["stress", *variations()]:
        saved = [mean(p, FIRST, label) - mean(p, GENETIC, label) for p in args.problems]
        name = "our numbers" if label == "stress" else label
        print(f"  {name:28}" + "".join(f"{p}: {s:5.1f}   " for p, s in zip(args.problems, saved)))


if __name__ == "__main__":
    main()
