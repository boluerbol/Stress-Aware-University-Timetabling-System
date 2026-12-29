"""Runs both approaches and picks the three least stressful, different timetables."""

import os
import random
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from . import approach_a, approach_b
from .csp import CSP
from .instance import Instance
from .scoring import Score, Scorer
from .stress import WeekModel, reasons
from .timetable import Timetable, assign_rooms, find_clashes, itc_penalties

STRESS_WEIGHT = 500.0  # default: 1 point of stress (of 100) is worth 5 penalty points
ONLINE = Path("/mount/src")  # where Streamlit Community Cloud keeps its apps
PATIENCE = 40  # seconds of extra time where the usual time brings no timetable at all
MIN_DIFFERENCE = 0.15  # share of lectures that must differ between two options
FIRST = 0.4  # share of the time for both approaches on their own (less for small problems)
# Share of the time that is left, how many timetables to continue from, how freely to accept worse ones.
ROUNDS = [(0.6, 4, 1.5), (0.4, 2, 1.0)]
# With few lectures a round soon gets stuck, so several short ones find more.
SMALL = 100
SMALL_FIRST = 0.3
SMALL_ROUNDS = [(0.25, 4, 2.5), (0.25, 4, 1.5), (0.25, 4, 1.5), (0.25, 2, 1.0)]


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


def _polish(inst, model, weight, seconds, seed, plan, heat):
    rng = np.random.default_rng(seed)
    better, score = approach_a.improve(Scorer(inst, model, weight), plan, rng, seconds, heat)
    return score, better


def _any_plan(inst, model, weight, seconds, seed):
    """One timetable without clashes as soon as there is one, or an empty list."""
    plan = CSP(inst).solve(random.Random(seed), seconds)
    return [] if plan is None else [(Scorer(inst, model, weight).score(plan), plan)]


def cores() -> int:
    """How many searches to run side by side.

    On a server the machine may have many cores while this app may use only two,
    which Linux writes into a file. Streamlit's free server slows an app down that
    computes a lot, so there it is only two: one search for each approach.
    """
    if ONLINE.exists():
        return 2
    count = os.cpu_count() or 2
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        count = min(count, round(int(quota) / int(period)))
    except (OSError, ValueError):
        pass  # not Linux, or no limit
    return min(6, max(2, count))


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
             stress_weight: float = STRESS_WEIGHT, start=()):
    """Candidates as (approach, score, plan). Every run gets its own CPU core.

    First both approaches search on their own, A with the stress score in its
    local search ("A+", the stretch goal of the proposal). Then come rounds in
    which local search continues from the best timetables found by anyone. The last
    round puts every core on the best two. With `start`, earlier candidates, the
    search goes on from those and spends all its time on the rounds.
    """
    workers = cores()
    small = sum(c.lectures for c in inst.courses) < SMALL
    first, rounds = (SMALL_FIRST, SMALL_ROUNDS) if small else (FIRST, ROUNDS)
    solvers = [("A+" if stress_weight else "A", approach_a.solve, {"count": 1}), ("B", approach_b.solve, {})]
    # "spawn" is what Windows does. Using it everywhere avoids surprises there.
    with one_thread_each(), ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        jobs = [(solvers[i % 2], 1000 * seed + i) for i in range(0 if start else workers)]
        runs = [(name, pool.submit(_run, solve, inst, model, stress_weight, first * seconds, s, options))
                for (name, solve, options), s in jobs]
        found = [*start, *((name, score, plan) for name, run in runs for score, plan in run.result())]
        if not found:  # a slow computer did not even get to a first timetable
            runs = [pool.submit(_any_plan, inst, model, stress_weight, max(PATIENCE, seconds), 1000 * seed + 50 + i)
                    for i in range(workers)]
            found = [("A+" if stress_weight else "A", *f) for run in runs for f in run.result()]
        left = seconds if start else (1 - first) * seconds
        cost = Scorer(inst, model, stress_weight).cost
        for turn, (share, starts, heat) in enumerate(rounds, 1):
            best: list[tuple] = []
            for c in sorted(found, key=lambda c: cost(c[1])):
                if len(best) < starts and all(difference(c[2], b[2]) >= MIN_DIFFERENCE for b in best):
                    best.append(c)
            runs = [(best[i % len(best)][0], pool.submit(
                        _polish, inst, model, stress_weight, share * left, 1000 * seed + 100 * turn + i,
                        best[i % len(best)][2], heat))
                    for i in range(workers if best else 0)]
            found += [(name, *run.result()) for name, run in runs]
        return found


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
