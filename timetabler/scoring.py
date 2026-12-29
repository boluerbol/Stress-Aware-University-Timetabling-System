"""Fast scoring shared by both approaches.

A plan is a course x period table of True/False: when does a lesson start? Rooms are left out because the
best rooms for a set of lectures follow from their sizes (see assign_rooms).
"""

from dataclasses import dataclass

import numpy as np

from .instance import Instance
from .stress import WeekModel, hard_courses

VIOLATION = 1_000_000.0  # one broken hard rule outweighs everything else
LATE, WAIT = 500.0, 100.0  # cost of late days and of gaps, for each step of importance
WORST_SHARE = 0.25  # weight of the worst-off group, the rest is the average


def teachers(inst: Instance) -> list[str]:
    """Everyone who teaches a group. A lesson without students is a booked room."""
    taught = inst.membership.any(axis=0)
    return sorted({t for c, real in zip(inst.courses, taught) if real for t in (c.teacher, *c.co_teachers)})


@dataclass
class Score:
    violations: int
    mean_stress: float  # average over the student groups, 0 to 1
    worst_stress: float  # the group that is worst off
    penalty: float  # ITC-2007 soft penalty, except room stability
    comfort: float = 0.0  # cost of late days and of gaps, 0 if nobody asked for this

    @property
    def stress(self) -> float:
        return (1 - WORST_SHARE) * self.mean_stress + WORST_SHARE * self.worst_stress


class Scorer:
    """cost = 1,000,000 x broken rules + stress_weight x stress + ITC penalty + comfort

    Comfort holds two wishes that the stress model does not know:

    going home early   for every group, the mean over the days of (last slot / slots) to the power of 8.
                       So one very late day costs more than two that end a little later.
    short gaps         for every group and every teacher, gap x (1 + gap) / 4 per day, where
                       gap is the free time between their lessons, counted in lectures.
                       So one long wait costs more than two short ones.
    """

    def __init__(self, inst: Instance, model: WeekModel, stress_weight: float):
        self.inst, self.model, self.stress_weight = inst, model, stress_weight
        self.hard = hard_courses(inst)
        self.lectures = np.array([c.lectures for c in inst.courses])
        self.min_days = np.array([c.min_days for c in inst.courses])
        self.groups = len(inst.membership)
        # The weeks we look at: one row for every group, and one for every teacher if gaps matter.
        weeks = inst.membership
        self.teachers = teachers(inst)
        if inst.short_gaps:
            weeks = np.vstack([weeks, [[t in (c.teacher, *c.co_teachers) for c in inst.courses]
                                       for t in self.teachers]]).astype(np.int64)
        self.weeks_of = [np.flatnonzero(m) for m in weeks.T]
        # float32 because NumPy multiplies float tables much faster than integers.
        self.members = weeks.astype(np.float32)
        self.clash = inst.clash.astype(np.float32)
        self.apart = inst.apart.astype(np.float32) if inst.apart.any() else None
        self.bits = (1 << np.arange(inst.slots)).astype(np.float32)
        patterns = np.arange(1 << inst.slots)
        self.isolated = np.bitwise_count(patterns & ~(patterns << 1) & ~(patterns >> 1)).astype(int)
        self.ends = np.array([f"{p:b}"[::-1].rfind("1") + 1 for p in patterns])  # slots until the last lesson
        gap = model.gaps / inst.periods_per_lecture
        waiting = WAIT * inst.short_gaps * gap * (1 + gap) / 4
        late = LATE * inst.home_early * (self.ends / inst.slots) ** 8 / inst.days
        # Cost of one day, for a group and for a teacher.
        self.comfort = np.stack([(waiting + late) / self.groups, waiting / max(1, len(self.teachers))])

    def patterns(self, plan: np.ndarray, rows=None, running=None) -> tuple[np.ndarray, np.ndarray]:
        """Two week x day tables of slot patterns: all lectures, hard lectures. Without `rows`, all groups.

        Whoever already has inst.occupied(plan) can pass it as `running` to save time.
        """
        rows = slice(self.groups) if rows is None else rows
        members = self.members[rows]
        plan = self.inst.occupied(plan) if running is None else running
        shape = (-1, self.inst.days, self.inst.slots)
        return tuple(
            (((m @ plan) > 0).reshape(shape).astype(np.float32) @ self.bits).astype(np.int64)
            for m in (members, members * self.hard)
        )

    def _week_cost(self, rows, busy, hard):
        """Cost of the week of each group and teacher in `rows`, in the units of the objective."""
        group = rows < self.groups
        cost = self.comfort_of(rows, busy)
        busy, hard = busy[..., group, :], hard[..., group, :]
        cost[..., group] += 2.0 * self.isolated[busy].sum(axis=-1)
        if self.stress_weight:
            cost[..., group] += self.stress_weight * self.model.stress(busy, hard) / self.groups
        return cost

    def comfort_of(self, rows, busy) -> np.ndarray:
        return self.comfort[(rows >= self.groups).astype(int)[:, None], busy].sum(axis=-1)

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

    def violations_if_placed(self, plan: np.ndarray, c: int, running=None) -> np.ndarray:
        """For each period, the hard rules broken by a lecture of c starting there."""
        running = self.inst.occupied(plan) if running is None else running
        others = self.clash[c] @ running
        others = self.during(others, c)
        if self.apart is not None:
            # Lessons on the same day that must not be. A lesson does not count itself.
            others = others + np.repeat(self.apart[c] @ self.per_day(plan), self.inst.slots)
            if self.inst.apart[c, c]:
                others = others - plan[c]
        if self.inst.rooms_fixed:
            return others + self.inst.blocked[c]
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
        running = inst.occupied(plan)
        own = self.during(running[c], c)
        cost = VIOLATION * (self.violations_if_placed(plan, c, running) + 10.0 * own)
        busy, hard = self.patterns(plan, self.weeks_of[c], running)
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
            cost += self._week_cost(self.weeks_of[c], new_busy, new_hard).sum(axis=1)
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

        rows = np.arange(len(self.members))
        busy, hard = self.patterns(plan, rows)
        comfort = self.comfort_of(rows, busy).sum()
        busy, hard = busy[: self.groups], hard[: self.groups]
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
        return Score(int(violations), float(stress.mean()), float(stress.max()), float(penalty),
                     float(comfort))

    def cost(self, s: Score) -> float:
        return VIOLATION * s.violations + self.stress_weight * s.stress + s.penalty + s.comfort

    def day_ends(self, plan: np.ndarray) -> np.ndarray:
        """group x day: the number of the last slot with a lesson, 0 on a free day."""
        return self.ends[self.patterns(plan)[0]]

    def gaps(self, plan: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Free slots between lessons in a week, for every group and for every teacher."""
        running = self.inst.occupied(plan)
        weeks = (self.inst.membership, np.array([[t in (c.teacher, *c.co_teachers) for c in self.inst.courses]
                                                 for t in self.teachers]).reshape(-1, len(plan)))
        return tuple(
            self.model.gaps[(((w.astype(np.float32) @ running) > 0).reshape(-1, self.inst.days, self.inst.slots)
                             @ self.bits).astype(np.int64)].sum(axis=1)
            for w in weeks)
