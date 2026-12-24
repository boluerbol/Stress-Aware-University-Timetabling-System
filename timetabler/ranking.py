"""Runs both approaches and picks the three least stressful, different timetables."""

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np

from . import approach_a, approach_b
from .instance import Instance
from .scoring import Score, Scorer
from .stress import WeekModel, reasons
from .timetable import Timetable, assign_rooms, find_clashes, itc_penalties

STRESS_WEIGHT = 500.0  # default weight of stress against the ITC penalty in B
PENALTY_MARGIN = 20.0  # how much worse than the best ITC penalty an option may be
MIN_DIFFERENCE = 0.15  # share of lectures that must differ between two options
POPULATIONS = 3  # separate runs of B, because one run converges to one timetable


@dataclass
class Option:
    timetable: Timetable
    plan: np.ndarray
    score: Score
    penalties: dict[str, int]
    group_stress: np.ndarray
    group_reasons: list[list[str]]


def difference(a: np.ndarray, b: np.ndarray) -> float:
    """Share of lectures that sit in a different period."""
    return float((a & ~b).sum() / a.sum())


def _run(solve, inst, model, weight, seconds, seed):
    return solve(Scorer(inst, model, weight), seconds, seed)


def generate(inst: Instance, model: WeekModel, seconds: float, seed: int = 0,
             approaches: str = "AB", stress_weight: float = STRESS_WEIGHT):
    """Candidates as (approach, score, plan). Every run gets its own CPU core."""
    jobs = [("A", approach_a.solve, 0.0, seed)] if "A" in approaches else []
    if "B" in approaches:
        jobs += [("B", approach_b.solve, stress_weight, 1000 * seed + i) for i in range(POPULATIONS)]
    with ProcessPoolExecutor(max_workers=len(jobs)) as pool:
        runs = [(name, pool.submit(_run, a, inst, model, w, seconds, s)) for name, a, w, s in jobs]
        return [(name, score, plan) for name, run in runs for score, plan in run.result()]


def top_options(inst: Instance, model: WeekModel, candidates, count: int = 3) -> list[Option]:
    """Lowest stress first, without near-copies.

    An option may not buy low stress with a much worse ITC penalty, unless there
    are too few others.
    """
    if not candidates:
        return []
    limit = min(score.penalty for _, score, _ in candidates) + PENALTY_MARGIN
    ordered = sorted(candidates, key=lambda c: (c[1].penalty > limit, c[1].stress, c[1].penalty))
    scorer = Scorer(inst, model, 0.0)
    chosen: list[Option] = []
    for name, score, plan in ordered:
        if any(difference(plan, o.plan) < MIN_DIFFERENCE for o in chosen):
            continue
        tt = Timetable(inst, assign_rooms(inst, plan), name)
        problems = find_clashes(tt)
        if problems:
            raise RuntimeError(f"Approach {name} returned a clash: {problems[0]}")
        busy, hard = scorer.patterns(plan)
        features = np.array(model.features(busy, hard)).T.tolist()
        chosen.append(
            Option(tt, plan, score, itc_penalties(tt), model.stress(busy, hard),
                   [reasons(f) for f in features])
        )
        if len(chosen) == count:
            break
    return sorted(chosen, key=lambda o: o.score.stress)
