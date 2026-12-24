"""How much do the ordering heuristic, forward checking and AC-3 help?

    python -m experiments.csp_ablation comp01 comp02 --runs 10 --seconds 5
"""

import argparse
import os
import random
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from timetabler.csp import CSP, Settings, Stats
from timetabler.instance import load_ctt

DATA = Path(__file__).parent.parent / "data" / "itc2007"
VARIANTS = {  # ordering, forward checking, AC-3
    "plain backtracking": Settings(False, False, False),
    "+ ordering": Settings(True, False, False),
    "+ forward checking": Settings(False, True, False),
    "+ forward checking, AC-3": Settings(False, True, True),
    "+ ordering, forward checking": Settings(True, True, False),
    "all three": Settings(True, True, True),
}


def run(job):
    problem, variant, seed, seconds = job
    csp, stats = CSP(load_ctt(DATA / f"{problem}.ctt"), VARIANTS[variant]), Stats()
    start = time.perf_counter()
    solved = csp.solve(random.Random(seed), seconds, stats) is not None
    return solved, time.perf_counter() - start, stats.nodes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("problems", nargs="+")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--seconds", type=float, default=5)
    args = parser.parse_args()
    print(f"{'problem':8} {'variant':30} {'solved':>7} {'median s':>9} {'median nodes':>13}")
    with ProcessPoolExecutor(max_workers=os.cpu_count()) as pool:
        for p in args.problems:
            for v in VARIANTS:
                results = list(pool.map(run, [(p, v, s, args.seconds) for s in range(args.runs)]))
                solved = [r for r in results if r[0]]
                line = f"{p:8} {v:30} {len(solved):>4}/{args.runs:<2}"
                if solved:
                    line += f" {np.median([r[1] for r in solved]):9.2f}"
                    line += f" {np.median([r[2] for r in solved]):13.0f}"
                print(line)


if __name__ == "__main__":
    main()
