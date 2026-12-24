"""Timetabling with a genetic algorithm.

    individual   a course x period table (one complete timetable)
    fitness      clashes, predicted stress and comfort (scoring.py)
    selection    the better of a few random individuals becomes a parent
    crossover    each course takes its lecture times from one of the parents
    mutation     move random lectures, or swap two whole periods
    repair       lectures that clash are moved to the cheapest free period
    survival     the child replaces the worst individual, unless it is a copy

The repair step matters: mixing two clash-free timetables nearly always
creates clashes, and evolution alone is slow at removing them.
"""

import time

import numpy as np

from .archive import Archive
from .scoring import CLASH, Scorer


def cheapest_period(scorer: Scorer, plan: np.ndarray, c: int, rng, noise: float) -> int:
    """Best period for one more lecture of course c (greedy, one lecture only)."""
    inst = scorer.inst
    cost = CLASH * (scorer.clash_counts(plan, c) + 10 * plan[c])
    patterns = scorer.patterns(plan, scorer.curricula_of[c])
    if len(patterns):
        added = patterns[:, :, None] | (1 << np.arange(inst.slots))
        change = scorer.pattern_cost[added] - scorer.pattern_cost[patterns][:, :, None]
        cost = cost + change.sum(axis=0).ravel()
    with_c = plan.copy()
    with_c[c] = True
    cost = cost + scorer.unseated(with_c) - scorer.unseated(plan)
    new_day = ~plan[c].reshape(inst.days, inst.slots).any(axis=1)
    if plan[c].any() and (~new_day).sum() < scorer.min_days[c]:
        cost = cost - 5 * np.repeat(new_day, inst.slots)
    return int(np.argmin(cost + rng.exponential(noise, inst.periods)))


def repair(scorer: Scorer, plan: np.ndarray, rng, noise: float, passes: int = 3) -> None:
    for _ in range(passes):
        involved = scorer.clashing_courses(plan)
        if not len(involved):
            return
        for c in rng.permutation(involved):
            for period in np.flatnonzero(plan[c] & (scorer.clash_counts(plan, c) > 0)):
                plan[c, period] = False
                plan[c, cheapest_period(scorer, plan, c, rng, noise)] = True


def mutate(scorer: Scorer, plan: np.ndarray, rng, noise: float) -> None:
    inst = scorer.inst
    if rng.random() < 0.2:
        a, b = rng.choice(inst.periods, 2, replace=False)
        plan[:, [a, b]] = plan[:, [b, a]]
    for _ in range(rng.integers(1, 5)):
        c = rng.integers(len(plan))
        plan[c, rng.choice(np.flatnonzero(plan[c]))] = False
        plan[c, cheapest_period(scorer, plan, c, rng, noise)] = True


def random_individual(scorer: Scorer, rng) -> np.ndarray:
    plan = np.zeros((len(scorer.lectures), scorer.inst.periods), dtype=bool)
    hardness = scorer.lectures * (1 + scorer.inst.clash.sum(axis=1) + scorer.inst.blocked.sum(axis=1))
    for c in np.argsort(-hardness * rng.uniform(0.7, 1.3, len(plan))):
        for _ in range(scorer.lectures[c]):
            plan[c, cheapest_period(scorer, plan, c, rng, noise=5.0)] = True
    return plan


def solve(scorer: Scorer, seconds: float, seed: int = 0, population: int = 24) -> Archive:
    rng = np.random.default_rng(seed)
    archive = Archive(scorer)
    start = time.perf_counter()

    people, costs = [], []

    def add(plan):
        score = scorer.score(plan)
        archive.add(plan, score)
        people.append(plan)
        costs.append(scorer.cost(score))

    for _ in range(population):
        add(random_individual(scorer, rng))

    while (elapsed := time.perf_counter() - start) < seconds:
        noise = 3.0 * (1 - elapsed / seconds) + 0.05
        mother, father = (
            people[min(rng.integers(population, size=3), key=costs.__getitem__)] for _ in range(2)
        )
        from_mother = rng.random(len(mother)) < rng.choice([0.5, 0.8, 0.95])
        child = np.where(from_mother[:, None], mother, father)
        mutate(scorer, child, rng, noise)
        repair(scorer, child, rng, noise)

        score = scorer.score(child)
        cost = scorer.cost(score)
        worst = int(np.argmax(costs))
        if cost < costs[worst] and not any(
            np.isclose(cost, k) and np.array_equal(child, p) for k, p in zip(costs, people)
        ):
            people[worst], costs[worst] = child, cost
            archive.add(child, score)
    return archive
