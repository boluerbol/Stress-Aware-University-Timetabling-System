"""Fast scoring shared by both approaches.

A plan is a course x period table of True/False: when does a lesson start? Rooms are left out because the
best rooms for a set of lectures follow from their sizes (see assign_rooms).
"""

from dataclasses import dataclass

import numpy as np

from .instance import Instance
from .stress import WeekModel, hard_courses

VIOLATION = 1_000_000.0  # one broken hard rule outweighs everything else
WORST_SHARE = 0.25  # weight of the worst-off group, the rest is the average


@dataclass
class Score:
    violations: int
    mean_stress: float  # average over the student groups, 0 to 1
    worst_stress: float  # the group that is worst off
    penalty: float  # ITC-2007 soft penalty, except room stability

    @property
    def stress(self) -> float:
        return (1 - WORST_SHARE) * self.mean_stress + WORST_SHARE * self.worst_stress


class Scorer:
    """cost = 1,000,000 x broken rules + stress_weight x stress + ITC penalty"""

    def __init__(self, inst: Instance, model: WeekModel, stress_weight: float):
        self.inst, self.model, self.stress_weight = inst, model, stress_weight
        self.hard = hard_courses(inst)
        self.lectures = np.array([c.lectures for c in inst.courses])
        self.min_days = np.array([c.min_days for c in inst.courses])
        self.curricula_of = [np.flatnonzero(m) for m in inst.membership.T]
        # float32 because NumPy multiplies float tables much faster than integers.
        self.members = inst.membership.astype(np.float32)
        self.clash = inst.clash.astype(np.float32)
        self.apart = inst.apart.astype(np.float32) if inst.apart.any() else None
        self.bits = (1 << np.arange(inst.slots)).astype(np.float32)
        patterns = np.arange(1 << inst.slots)
        self.isolated = np.bitwise_count(patterns & ~(patterns << 1) & ~(patterns >> 1)).astype(int)

    def patterns(self, plan: np.ndarray, curricula=slice(None)) -> tuple[np.ndarray, np.ndarray]:
        """Two curriculum x day tables of slot patterns: all lectures, hard lectures."""
        members, plan = self.members[curricula], self.inst.occupied(plan)
        shape = (-1, self.inst.days, self.inst.slots)
        return tuple(
            (((m @ plan) > 0).reshape(shape).astype(np.float32) @ self.bits).astype(np.int64)
            for m in (members, members * self.hard)
        )

    def _group_cost(self, busy, hard):
        """Cost per student group of its week, in the units of the objective."""
        cost = 2.0 * self.isolated[busy].sum(axis=-1)
        if self.stress_weight:
            cost += self.stress_weight * self.model.stress(busy, hard) / len(self.members)
        return cost

    def room_problems(self, plan: np.ndarray) -> np.ndarray:
        """For each period, how many lectures cannot get a large enough room."""
        if self.inst.rooms_fixed:  # a room used twice counts as a clash instead
            return np.zeros(self.inst.periods, dtype=int)
        problems = np.zeros(plan.shape[1], dtype=int)
        for courses, capacities in self.inst.room_sets:  # each kind of room on its own
            needed = np.sort(plan[courses] * self.inst.seats_needed[courses][:, None], axis=0)[::-1]
            rooms = capacities[: len(needed), None]
            problems += (needed[: len(rooms)] > rooms).sum(axis=0)
            problems += np.maximum(plan[courses].sum(axis=0) - len(capacities), 0)
        return problems

    def violations_if_placed(self, plan: np.ndarray, c: int) -> np.ndarray:
        """For each period, the hard rules broken by a lecture of c starting there."""
        others = self.inst.occupied(plan)[self.inst.clash[c]].sum(axis=0)
        others = self.during(others, c)
        if self.apart is not None:
            # Lessons on the same day that must not be. A lesson does not count itself.
            others = others + np.repeat(self.apart[c] @ self.per_day(plan), self.inst.slots)
            if self.inst.apart[c, c]:
                others = others - plan[c]
        without, with_c = plan.copy(), plan.copy()
        without[c], with_c[c] = False, True
        rooms = self.room_problems(with_c) - self.room_problems(without)
        return others + self.inst.blocked[c] + rooms

    def during(self, values: np.ndarray, c: int) -> np.ndarray:
        """For each period, the sum of the values while a lecture of c starting there runs."""
        length = self.inst.lengths[c]
        return values if length == 1 else np.convolve(values, np.ones(length))[length - 1 :]

    def per_day(self, plan: np.ndarray) -> np.ndarray:
        """course x day: how many lectures start on that day."""
        shape = (len(plan), self.inst.days, self.inst.slots)
        return plan.reshape(shape).sum(axis=2).astype(np.float32)

    def misplaced(self, plan: np.ndarray) -> np.ndarray:
        """Courses with at least one lecture in a clash."""
        busy = self.inst.occupied(plan)
        bad = (self.clash @ busy) > 0
        bad |= self.room_problems(plan) > 0
        wrong = bad & (busy > 0) | self.inst.blocked & plan
        if self.apart is not None:
            days = self.per_day(plan)
            same_day = self.apart @ days - np.diag(self.apart)[:, None]  # minus the lecture itself
            wrong |= plan & np.repeat(same_day > 0, self.inst.slots, axis=1)
        return np.flatnonzero(wrong.any(axis=1))

    def placement_costs(self, plan: np.ndarray, c: int) -> np.ndarray:
        """For each period, the cost of adding one lecture of course c there."""
        inst = self.inst
        own = self.during(inst.occupied(plan)[c], c)
        cost = VIOLATION * (self.violations_if_placed(plan, c) + 10.0 * own)
        busy, hard = self.patterns(plan, self.curricula_of[c])
        if len(busy):
            # One copy of the affected weeks for every period we could choose.
            period = np.arange(inst.periods)
            day = period // inst.slots
            bit = (((1 << inst.lengths[c]) - 1) << (period % inst.slots)) % (1 << inst.slots)
            new_busy = np.repeat(busy[None], inst.periods, axis=0)
            new_busy[period, :, day] |= bit[:, None]
            new_hard = np.repeat(hard[None], inst.periods, axis=0)
            if self.hard[c]:
                new_hard[period, :, day] |= bit[:, None]
            cost += self._group_cost(new_busy, new_hard).sum(axis=1)
        used = plan[c].reshape(inst.days, inst.slots).any(axis=1)
        if used.sum() < self.min_days[c]:
            cost += 5 * np.repeat(used, inst.slots)
        return cost

    def score(self, plan: np.ndarray) -> Score:
        inst = self.inst
        running = inst.occupied(plan)
        violations = int(((self.clash @ running) * running).sum()) // 2
        violations += int(np.maximum(running - 1, 0).sum())
        if self.apart is not None:
            days = self.per_day(plan)
            alone = np.diag(self.apart)[:, None] * days
            violations += int(((self.apart @ days) * days - alone).sum()) // 2
        violations += (plan & inst.blocked).sum() + self.room_problems(plan).sum()
        violations += np.abs(plan.sum(axis=1) - self.lectures).sum()

        busy, hard = self.patterns(plan)
        stress = self.model.stress(busy, hard)
        days_used = plan.reshape(len(plan), inst.days, inst.slots).any(axis=2).sum(axis=1)
        unseated = 0
        if not inst.rooms_fixed:
            for courses, capacities in inst.room_sets:
                sizes = np.sort(plan[courses] * inst.sizes[courses][:, None], axis=0)[::-1]
                rooms = capacities[: len(sizes), None]
                unseated += np.maximum(sizes[: len(rooms)] - rooms, 0).sum()
        penalty = (
            2 * self.isolated[busy].sum()
            + 5 * np.maximum(self.min_days - days_used, 0).sum()
            + unseated
        )
        return Score(int(violations), float(stress.mean()), float(stress.max()), float(penalty))

    def cost(self, s: Score) -> float:
        return VIOLATION * s.violations + self.stress_weight * s.stress + s.penalty
