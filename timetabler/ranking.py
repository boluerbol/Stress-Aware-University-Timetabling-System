"""Runs both approaches and picks the three least stressful, different timetables."""

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np

from . import dynamic, genetic
from .archive import difference
from .instance import Instance
from .scoring import Score, Scorer
from .timetable import Timetable, assign_rooms, find_clashes, itc_penalties

SOLVERS = {"genetic": genetic.solve, "dynamic": dynamic.solve}
COMFORT_MARGIN = 20.0  # how much worse than the best on comfort an option may be


@dataclass
class Option:
    timetable: Timetable
    plan: np.ndarray
    score: Score
    penalties: dict[str, int]
    patterns: np.ndarray  # curriculum x day

    @property
    def stress(self) -> float:
        return self.score.stress


def run_solver(name: str, inst: Instance, table: np.ndarray, seconds: float, seed: int):
    archive = SOLVERS[name](Scorer(inst, table), seconds, seed)
    return [(name, score, plan) for _, score, plan in archive.items]


def generate(inst: Instance, table: np.ndarray, seconds: float, seed: int, solvers=tuple(SOLVERS)):
    """Run each solver in its own process, so that they use separate CPU cores."""
    with ProcessPoolExecutor(max_workers=len(solvers)) as pool:
        jobs = [pool.submit(run_solver, name, inst, table, seconds, seed) for name in solvers]
        return [candidate for job in jobs for candidate in job.result()]


def top_options(inst: Instance, table: np.ndarray, candidates, count: int = 3) -> list[Option]:
    """Lowest stress first. Skips near-copies and options that seat students badly."""
    if not candidates:
        return []
    limit = min(score.comfort for _, score, _ in candidates) + COMFORT_MARGIN
    # Options over the comfort limit are only used when nothing else is left.
    ordered = sorted(candidates, key=lambda c: (c[1].comfort > limit, c[1].stress, c[1].comfort))
    scorer = Scorer(inst, table)
    chosen: list[Option] = []
    for name, score, plan in ordered:
        if any(difference(plan, o.plan) < 0.15 for o in chosen):
            continue
        tt = Timetable(inst, assign_rooms(inst, plan), name)
        problems = find_clashes(tt)
        if problems:
            raise RuntimeError(f"The {name} solver returned a clash: {problems[0]}")
        chosen.append(Option(tt, plan, score, itc_penalties(tt), scorer.patterns(plan)))
        if len(chosen) == count:
            break
    return sorted(chosen, key=lambda o: o.stress)
