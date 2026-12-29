"""Runs both approaches and picks the three least stressful, different timetables."""

import os
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from multiprocessing import get_context

import numpy as np

from . import approach_a, approach_b
from .instance import Instance
from .scoring import Score, Scorer
from .stress import WeekModel, reasons
from .timetable import Timetable, assign_rooms, find_clashes, itc_penalties

STRESS_WEIGHT = 500.0  # default: 1 point of stress (of 100) is worth 5 penalty points
MIN_DIFFERENCE = 0.15  # share of lectures that must differ between two options
POPULATIONS = 2  # separate runs of B, because one run converges to one timetable


@dataclass
class Option:
    timetable: Timetable
    plan: np.ndarray
    score: Score
    penalties: dict[str, int]
    group_stress: np.ndarray
    group_reasons: list[list[str]]
    features: np.ndarray  # group x feature, in the order of stress.FEATURES


def difference(a: np.ndarray, b: np.ndarray) -> float:
    """Share of lectures that sit in a different period."""
    return float((a & ~b).sum() / a.sum())


def _run(solve, inst, model, weight, seconds, seed, options):
    return solve(Scorer(inst, model, weight), seconds, seed, **options)


@contextmanager
def one_thread_each():
    """New processes started inside use one thread for matrix products.

    Otherwise each of them starts a thread per CPU core. With four runs side by
    side on four cores, those threads got in each other's way so much that one
    step took about 20 times longer.
    """
    names = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
    before = {n: os.environ.get(n) for n in names}
    os.environ.update(dict.fromkeys(names, "1"))
    try:
        yield
    finally:
        for n, value in before.items():
            if value is None:
                del os.environ[n]
            else:
                os.environ[n] = value


def generate(inst: Instance, model: WeekModel, seconds: float, seed: int = 0,
             approaches: str = "AB", stress_weight: float = STRESS_WEIGHT):
    """Candidates as (approach, score, plan). Every run gets its own CPU core.

    "A+" is approach A with the stress score in its local search, the stretch
    goal of the proposal. It makes few timetables, so that each gets more time.
    """
    jobs = []
    if "A" in approaches:
        jobs.append(("A", approach_a.solve, 0.0, seed, {}))
        if stress_weight:
            jobs.append(("A+", approach_a.solve, stress_weight, seed + 1, {"count": 2}))
    if "B" in approaches:
        jobs += [("B", approach_b.solve, stress_weight, 1000 * seed + i, {}) for i in range(POPULATIONS)]
    # "spawn" is what Windows does. Using it everywhere avoids surprises there.
    with one_thread_each(), ProcessPoolExecutor(len(jobs), mp_context=get_context("spawn")) as pool:
        runs = [(name, pool.submit(_run, a, inst, model, w, seconds, s, options))
                for name, a, w, s, options in jobs]
        return [(name, score, plan) for name, run in runs for score, plan in run.result()]


def make_option(scorer: Scorer, name: str, plan: np.ndarray) -> Option:
    """Everything shown about one timetable. Raises if it has a clash."""
    inst, model = scorer.inst, scorer.model
    tt = Timetable(inst, assign_rooms(inst, plan), name)
    problems = find_clashes(tt)
    if problems:
        raise RuntimeError(f"{name} has a clash: {problems[0]}")
    busy, hard = scorer.patterns(plan)
    features = np.array(model.features(busy, hard)).T
    return Option(tt, plan, scorer.score(plan), itc_penalties(tt), model.stress(busy, hard),
                  [reasons(f) for f in features.tolist()], features)


def top_options(inst: Instance, model: WeekModel, candidates, count: int = 3,
                stress_weight: float = STRESS_WEIGHT) -> list[Option]:
    """The best clash-free timetables without near-copies, calmest first.

    Best means the lowest stress_weight x stress + ITC penalty, the same balance
    that approach B aims for.
    """
    scorer = Scorer(inst, model, stress_weight)
    ordered = sorted(candidates, key=lambda c: scorer.cost(c[1]))
    chosen: list[Option] = []
    for name, _, plan in ordered:
        if any(difference(plan, o.plan) < MIN_DIFFERENCE for o in chosen):
            continue
        chosen.append(make_option(scorer, name, plan))
        if len(chosen) == count:
            break
    return sorted(chosen, key=lambda o: o.score.stress)
