"""Approach B: a genetic algorithm that aims for low stress.

    individual   one complete timetable (a course x period table)
    first group  clash-free timetables from the constraint solver of approach A
    fitness      predicted stress, ITC penalty, and a huge cost per broken rule
    selection    the best of three random individuals becomes a parent
    crossover    each course takes its lecture times from one of the parents
    mutation     move a few lectures, sometimes swap two whole periods
    repair       lectures in a clash move to the cheapest place
    survival     the child replaces the worst individual, unless it is a copy

Repair matters: mixing two clash-free timetables nearly always creates clashes.
"""

import random
import time

import numpy as np

from .csp import CSP
from .scoring import Scorer


def move(scorer: Scorer, plan: np.ndarray, c: int, period: int, rng, noise: float) -> None:
    plan[c, period] = False
    costs = scorer.placement_costs(plan, c)
    plan[c, np.argmin(costs + rng.exponential(noise, len(costs)))] = True


def repair(scorer: Scorer, plan: np.ndarray, rng, noise: float, passes: int = 3) -> None:
    for _ in range(passes):
        courses = scorer.misplaced(plan)
        if not len(courses):
            return
        for c in rng.permutation(courses):
            for period in np.flatnonzero(plan[c] & (scorer.violations_if_placed(plan, c) > 0)):
                move(scorer, plan, c, period, rng, noise)


def mutate(scorer: Scorer, plan: np.ndarray, rng, noise: float) -> None:
    if rng.random() < 0.2:
        a, b = rng.choice(plan.shape[1], 2, replace=False)
        plan[:, [a, b]] = plan[:, [b, a]]
    for _ in range(rng.integers(1, 5)):
        c = rng.integers(len(plan))
        move(scorer, plan, c, rng.choice(np.flatnonzero(plan[c])), rng, noise)


def solve(scorer: Scorer, seconds: float, seed: int = 0, population: int = 24):
    """The final population's clash-free timetables as (score, plan) pairs."""
    rng, csp_rng = np.random.default_rng(seed), random.Random(seed)
    csp = CSP(scorer.inst)
    start = time.perf_counter()

    people = []  # (cost, score, plan)
    while len(people) < population:
        plan = csp.solve(csp_rng, start + seconds - time.perf_counter())
        if plan is None:
            break
        score = scorer.score(plan)
        people.append((scorer.cost(score), score, plan))

    def parent():
        return min((people[i] for i in rng.integers(len(people), size=3)), key=lambda p: p[0])[2]

    while people and (elapsed := time.perf_counter() - start) < seconds:
        noise = 3.0 * (1 - elapsed / seconds) + 0.05
        from_first = rng.random(len(scorer.lectures)) < rng.choice([0.5, 0.8, 0.95])
        child = np.where(from_first[:, None], parent(), parent())
        mutate(scorer, child, rng, noise)
        repair(scorer, child, rng, noise)
        score = scorer.score(child)
        cost = scorer.cost(score)
        worst = max(range(len(people)), key=lambda i: people[i][0])
        if cost < people[worst][0] and not any(np.array_equal(child, p[2]) for p in people):
            people[worst] = (cost, score, child)
    people.sort(key=lambda p: p[0])
    return [(score, plan) for _, score, plan in people if not score.violations]
