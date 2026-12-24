"""Approach A: constraint search, then local search, many times over.

Stress plays no part in how these timetables are built. The constraint solver
finds a random timetable without clashes, and local search lowers the
competition's own penalty. The stress score only ranks the results.

With a stress weight above 0 the local search also aims for low stress. That is
the stretch goal of the proposal and is reported as a separate experiment.
"""

import math
import random
import time

import numpy as np

from .csp import CSP
from .scoring import Score, Scorer


def improve(scorer: Scorer, plan: np.ndarray, rng, seconds: float) -> tuple[np.ndarray, Score]:
    """Local search with simulated annealing.

    Take one lecture out and put it into the best place, with some randomness
    that fades. Worse timetables are accepted now and then, less and less often,
    so that the search can leave a local optimum. No step may create a clash.
    """
    score = scorer.score(plan)
    cost = scorer.cost(score)
    best, best_score, best_cost = plan, score, cost
    start = time.perf_counter()
    while (elapsed := time.perf_counter() - start) < seconds:
        temperature = 4.0 * 0.02 ** (elapsed / seconds)
        new = plan.copy()
        c = rng.integers(len(new))
        old = rng.choice(np.flatnonzero(new[c]))
        new[c, old] = False
        costs = scorer.placement_costs(new, c)
        costs[old] = np.inf  # leaving it where it was would be no step
        target = int(np.argmin(costs + rng.exponential(temperature, len(costs))))
        new[c, target] = True
        new_score = scorer.score(new)
        if new_score.violations > score.violations:
            # The place is taken: try giving the lectures in the way our old one.
            inst = scorer.inst
            starts = np.arange(inst.periods)
            overlap = (starts < target + inst.lengths[c]) & (starts + inst.lengths[:, None] > target)
            in_the_way, places = np.nonzero(new & overlap & inst.clash[c][:, None])
            new[in_the_way, places] = False
            if new[in_the_way, old].any() or len(set(in_the_way)) < len(in_the_way):
                continue
            new[in_the_way, old] = True
            new_score = scorer.score(new)
        new_cost = scorer.cost(new_score)
        if new_cost <= cost or rng.random() < math.exp((cost - new_cost) / temperature):
            plan, score, cost = new, new_score, new_cost
            if cost < best_cost:
                best, best_score, best_cost = plan, score, cost
    return best, best_score


def solve(scorer: Scorer, seconds: float, seed: int = 0, count: int = 50):
    """Up to `count` clash-free timetables as (score, plan) pairs."""
    rng, csp_rng = np.random.default_rng(seed), random.Random(seed)
    csp = CSP(scorer.inst)
    deadline = time.perf_counter() + seconds
    found = []
    while len(found) < count and (left := deadline - time.perf_counter()) > 0:
        plan = csp.solve(csp_rng, left)
        if plan is None:
            break
        share = max(0.0, deadline - time.perf_counter()) / (count - len(found))
        plan, score = improve(scorer, plan, rng, share)
        found.append((score, plan))
    return found
