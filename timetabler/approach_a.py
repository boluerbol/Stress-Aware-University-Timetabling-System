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
from .scoring import VIOLATION, WORST_SHARE, Score, Scorer

CHAINS = 0.5  # share of the steps that swap a chain of lectures
# Lessons of different lengths cannot swap places. There, this share of the steps makes room instead.
MAKE_ROOM = 0.8
IN_THE_WAY = 6  # most lessons that one such step moves out of the way
LONG_HEAT = 6  # such a step changes more at once, so the search must accept larger losses


class Working:
    """A clash-free timetable with its cost, kept up to date group by group.

    Working out the full score after every step would take most of the time. A step
    touches few groups, so only their weeks are looked at again.
    """

    def __init__(self, scorer: Scorer, plan: np.ndarray):
        self.scorer, self.inst = scorer, scorer.inst
        self.plan = plan
        rows, n = np.arange(len(scorer.members)), scorer.groups
        busy, hard = scorer.patterns(plan, rows)
        self.stress = scorer.model.stress(busy[:n], hard[:n])
        self.isolated = scorer.isolated[busy[:n]].sum(axis=1)
        self.comfort = scorer.comfort_of(rows, busy)  # also has the teachers, if gaps matter
        self.missing = np.array([self._missing_days(plan, c) for c in range(len(plan))])
        self.unseated = np.array([self._unseated(plan, p) for p in range(plan.shape[1])])
        self.cost = self._cost(self.stress, self.isolated, self.comfort, self.missing, self.unseated)

    def _missing_days(self, plan, c) -> int:
        used = plan[c].reshape(self.inst.days, self.inst.slots).any(axis=1).sum()
        return max(0, self.scorer.min_days[c] - used)

    def _unseated(self, plan, period) -> int:
        if self.inst.rooms_fixed:
            return 0
        total = 0
        for courses, capacities in self.inst.room_sets:
            sizes = np.sort(self.inst.sizes[courses][plan[courses, period]])[::-1][: len(capacities)]
            total += int(np.maximum(sizes - capacities[: len(sizes)], 0).sum())
        return total

    def _cost(self, stress, isolated, comfort, missing, unseated) -> float:
        together = (1 - WORST_SHARE) * stress.mean() + WORST_SHARE * stress.max()
        return float(self.scorer.stress_weight * together + 2 * isolated.sum() + comfort.sum()
                     + 5 * missing.sum() + unseated.sum())

    def allowed(self, plan: np.ndarray, changed, periods) -> bool:
        """No hard rule is broken by the lessons that moved."""
        inst, running = self.inst, self.inst.occupied(plan)
        for c in changed:
            own = running[c]
            if own.max() > 1 or (plan[c] & inst.blocked[c]).any():
                return False
            if (running[inst.clash[c]][:, own > 0]).any():
                return False
            if self.scorer.apart is not None:
                days = self.scorer.per_day(plan[inst.apart[c]]).sum(axis=0)
                mine = self.scorer.per_day(plan[c : c + 1])[0]
                if ((mine > 0) & (days > (1 if inst.apart[c, c] else 0))).any():
                    return False
        return inst.rooms_fixed or not self.scorer.room_problems(plan[:, periods]).any()

    def try_plan(self, plan: np.ndarray, changed, periods):
        """The cost of a changed plan and what to store if it is taken."""
        weeks = self.scorer.weeks_of
        rows = np.unique(np.concatenate([weeks[c] for c in changed])).astype(int)
        busy, hard = self.scorer.patterns(plan, rows)
        stress, isolated, comfort = self.stress.copy(), self.isolated.copy(), self.comfort.copy()
        missing, unseated = self.missing.copy(), self.unseated.copy()
        n = int((rows < self.scorer.groups).sum())  # the groups come before the teachers
        if n:
            stress[rows[:n]] = self.scorer.model.stress(busy[:n], hard[:n])
            isolated[rows[:n]] = self.scorer.isolated[busy[:n]].sum(axis=1)
        comfort[rows] = self.scorer.comfort_of(rows, busy)
        for c in changed:
            missing[c] = self._missing_days(plan, c)
        for p in periods:
            unseated[p] = self._unseated(plan, p)
        cost = self._cost(stress, isolated, comfort, missing, unseated)
        return cost, (plan, stress, isolated, comfort, missing, unseated, cost)

    def take(self, found) -> None:
        (self.plan, self.stress, self.isolated, self.comfort, self.missing, self.unseated,
         self.cost) = found


def move_one(work: Working, rng, temperature: float):
    """Take one lecture out and put it into the best place, with some randomness.

    Lectures that stand in the way there go to its old place.
    """
    scorer, inst = work.scorer, work.inst
    new = work.plan.copy()
    c = int(rng.integers(len(new)))
    old = int(rng.choice(np.flatnonzero(new[c])))
    new[c, old] = False
    costs = scorer.placement_costs(new, c)
    costs[old] = np.inf  # leaving it where it was would be no step
    target = int(np.argmin(costs + rng.exponential(temperature, len(costs))))
    new[c, target] = True
    changed = [c]
    if costs[target] >= VIOLATION:
        starts = np.arange(inst.periods)
        overlap = (starts < target + inst.lengths[c]) & (starts + inst.lengths[:, None] > target)
        in_the_way, places = np.nonzero(new & overlap & inst.clash[c][:, None])
        new[in_the_way, places] = False
        if new[in_the_way, old].any() or len(set(in_the_way)) < len(in_the_way):
            return None
        new[in_the_way, old] = True
        changed += in_the_way.tolist()
        periods = sorted({old, target, *places.tolist()})
    else:
        periods = [old, target]
    return new, changed, periods


def exchange(work: Working, rng):
    """Swap a chain of lectures between two periods.

    One lecture changes its period. Everything it would clash with there goes the
    other way, then everything those lectures clash with, and so on. The result
    cannot have a new clash of teachers or groups.
    """
    clash, plan = work.inst.clash, work.plan
    c = int(rng.integers(len(plan)))
    a, b = int(rng.choice(np.flatnonzero(plan[c]))), int(rng.integers(plan.shape[1]))
    if a == b or plan[c, b]:
        return None
    side = {a: {c}, b: set()}
    here, there, fresh = a, b, [c]
    while fresh:
        met = plan[:, there] & clash[fresh].any(axis=0)
        fresh = [int(k) for k in np.flatnonzero(met) if k not in side[there]]
        side[there].update(fresh)
        here, there = there, here
    if any(plan[k, b] for k in side[a]) or any(plan[k, a] for k in side[b]):
        return None  # a course would meet twice in one period
    new = plan.copy()
    for period, other in ((a, b), (b, a)):
        chain = list(side[period])
        new[chain, period], new[chain, other] = False, True
    return new, [*side[a], *side[b]], [a, b]


def make_room(work: Working, rng, temperature: float):
    """Put one lesson anywhere, and give every lesson in the way there the best free place.

    Gives up if one of them has no place without a clash.
    """
    scorer, inst = work.scorer, work.inst
    new = work.plan.copy()
    c = int(rng.integers(len(new)))
    old = int(rng.choice(np.flatnonzero(new[c])))
    new[c, old] = False
    free = ~inst.blocked[c] & (inst.occupied(new)[c] == 0)
    free[old] = False
    if not free.any():
        return None
    target = int(rng.choice(np.flatnonzero(free)))
    starts = np.arange(inst.periods)
    overlap = (starts < target + inst.lengths[c]) & (starts + inst.lengths[:, None] > target)
    in_the_way = new & overlap & inst.clash[c][:, None]
    if scorer.apart is not None:  # lessons that must not be on the same day
        in_the_way |= new & (starts // inst.slots == target // inst.slots) & inst.apart[c][:, None]
    homeless = np.argwhere(in_the_way).tolist()
    if len(homeless) > IN_THE_WAY:
        return None
    new[in_the_way] = False
    new[c, target] = True
    changed, periods = {c}, {old, target}
    # The longest lessons first, because they have the fewest places.
    for k, was in sorted(homeless, key=lambda x: (-inst.lengths[x[0]], rng.random())):
        costs = scorer.placement_costs(new, k)
        place = int(np.argmin(costs + rng.exponential(temperature, len(costs))))
        if costs[place] >= VIOLATION:
            return None
        new[k, place] = True
        changed.add(k)
        periods |= {was, place}
    return new, sorted(changed), sorted(periods)


def improve(scorer: Scorer, plan: np.ndarray, rng, seconds: float,
            heat: float = 2.5) -> tuple[np.ndarray, Score]:
    """Local search with simulated annealing.

    Worse timetables are accepted now and then, less and less often, so that the
    search can leave a local optimum. No step may create a clash.
    """
    work = Working(scorer, plan)
    best, best_cost = plan, work.cost
    single_periods = scorer.inst.lengths.max() == 1
    if not single_periods:
        heat *= LONG_HEAT
    start = time.perf_counter()
    while (elapsed := time.perf_counter() - start) < seconds:
        temperature = heat * (0.08 / heat) ** (elapsed / seconds)
        if single_periods and rng.random() < CHAINS:
            step = exchange(work, rng)
        elif not single_periods and rng.random() < MAKE_ROOM:
            step = make_room(work, rng, temperature)
        else:
            step = move_one(work, rng, temperature)
        if step is None:
            continue
        cost, found = work.try_plan(*step)
        if cost > work.cost and rng.random() >= math.exp((work.cost - cost) / temperature):
            continue
        if not work.allowed(*step):
            continue
        work.take(found)
        if cost < best_cost:
            best, best_cost = work.plan, cost
    return best, scorer.score(best)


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
