"""Timetabling with dynamic programming.

Exact dynamic programming over the whole timetable is hopeless: the state would
have to remember where every lecture is. Placing ONE course while the others
stay fixed is small enough to solve exactly, and that is what place_course does.

    stage     the day of the week
    state     (lectures still to place, days used so far)
    decision  which slots of this day the course takes
    cost      clashes + predicted stress + comfort of this day

The solver removes a few courses, puts each back in its best position with this
recurrence, and keeps the result if it is good enough. Each placement is
optimal; the timetable as a whole is very good but not proven optimal.
"""

import math
import time

import numpy as np

from .archive import Archive
from .scoring import CLASH, Scorer


class CoursePlacer:
    def __init__(self, scorer: Scorer):
        self.s = scorer
        slots = scorer.inst.slots
        masks = np.arange(1 << slots)
        self.masks = masks
        self.uses = ((masks[:, None] >> np.arange(slots)) & 1).astype(float)  # mask x slot
        sizes = np.bitwise_count(masks)
        self.by_size = [np.flatnonzero(sizes == k) for k in range(slots + 1)]

    def day_costs(self, plan: np.ndarray, c: int) -> np.ndarray:
        """day x mask table: cost of course c taking exactly these slots."""
        s, inst = self.s, self.s.inst
        clashes = s.clash_counts(plan, c)
        with_c = plan.copy()
        with_c[c] = True
        seats = s.unseated(with_c) - s.unseated(plan)
        per_slot = (CLASH * clashes + seats).reshape(inst.days, inst.slots)
        costs = per_slot @ self.uses.T
        patterns = s.patterns(plan, s.curricula_of[c])  # curriculum x day
        if len(patterns):
            combined = patterns[:, :, None] | self.masks
            costs += s.pattern_cost[combined].sum(axis=0)
        return costs

    def place_course(self, plan: np.ndarray, c: int, noise: np.ndarray | None = None) -> float:
        """Put course c (currently absent from plan) in its cheapest position."""
        inst = self.s.inst
        lectures, min_days = int(self.s.lectures[c]), int(self.s.min_days[c])
        costs = self.day_costs(plan, c)
        if noise is not None:
            costs = costs + noise @ self.uses.T

        # best[d][l][u]: cheapest way to have placed l lectures on u days
        # after the first d days. choice stores the slots that achieve it.
        best = np.full((inst.days + 1, lectures + 1, inst.days + 1), np.inf)
        choice = np.zeros((inst.days + 1, lectures + 1, inst.days + 1), dtype=int)
        best[0, 0, 0] = 0.0
        for d in range(inst.days):
            for k in range(min(inst.slots, lectures) + 1):
                options = self.by_size[k]
                mask = options[np.argmin(costs[d, options])]
                step = 1 if k else 0
                source = best[d, : lectures + 1 - k, : inst.days + 1 - step] + costs[d, mask]
                target = best[d + 1, k:, step:]
                better = source < target
                target[better] = source[better]
                choice[d + 1, k:, step:][better] = mask

        final = best[inst.days, lectures] + 5 * np.maximum(min_days - np.arange(inst.days + 1), 0)
        used = int(np.argmin(final))
        total, left = float(final[used]), lectures
        for d in range(inst.days, 0, -1):
            mask = choice[d, left, used]
            plan[c, (d - 1) * inst.slots : d * inst.slots] = self.uses[mask] > 0
            left -= int(np.bitwise_count(mask))
            used -= mask > 0
        return total


def solve(scorer: Scorer, seconds: float, seed: int = 0) -> Archive:
    inst = scorer.inst
    rng = np.random.default_rng(seed)
    placer = CoursePlacer(scorer)
    archive = Archive(scorer)
    n = len(inst.courses)

    # Hardest courses first: many lectures, many clashes, few open periods.
    hardness = scorer.lectures * (1 + inst.clash.sum(axis=1) + inst.blocked.sum(axis=1))
    plan = np.zeros((n, inst.periods), dtype=bool)
    for c in np.argsort(-hardness):
        placer.place_course(plan, c)
    score = scorer.score(plan)
    cost = scorer.cost(score)
    archive.add(plan, score)

    start = time.perf_counter()
    hot, cold = 5.0, 0.2
    while (elapsed := time.perf_counter() - start) < seconds:
        temperature = hot * (cold / hot) ** (elapsed / seconds)
        # Remove courses that affect each other, so that they can trade places.
        # While clashes remain, start from a course that is part of one.
        first = rng.integers(n)
        if not score.feasible:
            involved = scorer.clashing_courses(plan)
            if len(involved):
                first = rng.choice(involved)
        related = np.flatnonzero(inst.clash[first])
        extra = rng.choice(related, min(len(related), rng.integers(1, 5)), replace=False) if len(
            related
        ) else np.array([], dtype=int)
        removed = np.unique(np.concatenate([[first], extra, rng.integers(n, size=1)]))
        candidate = plan.copy()
        candidate[removed] = False
        for c in rng.permutation(removed):
            noise = rng.exponential(temperature, (inst.days, inst.slots))
            placer.place_course(candidate, c, noise)
        new_score = scorer.score(candidate)
        new_cost = scorer.cost(new_score)
        accept = new_cost <= cost or rng.random() < math.exp((cost - new_cost) / temperature)
        # One step back now and then helps to leave a dead end with clashes.
        if not score.feasible and new_score.clashes <= score.clashes + 1 and rng.random() < 0.03:
            accept = True
        if accept:
            plan, score, cost = candidate, new_score, new_cost
            archive.add(plan, score)
    return archive
