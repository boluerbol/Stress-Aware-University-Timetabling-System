"""A limit that no timetable can beat.

Each group gets its best conceivable week as if it were alone: only the number of
its lessons, how many are hard and the shape of the week count. Teachers, rooms
and other groups are left out, and that can only make a week better. So no real
timetable can be calmer than these weeks. Some limits cannot be reached at all.
"""

from collections import defaultdict

import numpy as np

from .instance import Instance
from .scoring import WORST_SHARE
from .stress import WeekModel, hard_courses


def _best_only(vectors) -> list[tuple]:
    """Leaves out every vector that another one beats or equals in all features."""
    kept: list[tuple] = []
    for v in sorted(set(vectors), key=sum):
        if not any(all(a <= b for a, b in zip(k, v)) for k in kept):
            kept.append(v)
    return kept


class WeekLimits:
    """The lowest stress of a week with a given number of busy and hard periods.

    A week is built day by day. Every feature is a sum or a maximum over the days
    and more of it never lowers stress, so of two half-built weeks with equally
    many lessons, one that is no better in any feature can be dropped.
    """

    SUMS = (1, 2, 3, 4, 8, 9)  # idle, edge, campus days, hard pairs, late hard, single lectures

    def __init__(self, model: WeekModel, days: int):
        self.model, self.days = model, days
        self.cap = [int(limit[-1]) for limit in model.limits]
        # Idle, edge and late periods are added up before they are turned into lectures.
        for i in (1, 8):
            self.cap[i] *= model.unit
        self.weeks: dict[tuple[int, int], list[tuple]] = {}
        self._day_types()

    def _day_types(self) -> None:
        m = self.model
        self.by_load: dict[tuple[int, int], list[tuple]] = defaultdict(list)
        for busy in range(len(m.lectures)):
            hard = busy
            found = defaultdict(set)
            while True:  # every subset of the busy slots may be the hard ones
                day = (
                    m.in_lectures(m.lectures[busy]), m.gaps[busy], m.edges[busy], int(busy > 0),
                    m.pairs[hard], m.in_lectures(m.biggest_gap[busy]), m.in_lectures(m.lectures[hard]),
                    m.in_lectures(m.longest_run[busy]), m.late[hard],
                    int(m.in_lectures(m.lectures[busy]) == 1),
                )
                found[int(m.lectures[busy]), int(m.lectures[hard])].add(
                    tuple(min(int(v), c) for v, c in zip(day, self.cap)))
                if hard == 0:
                    break
                hard = (hard - 1) & busy
            for load, vectors in found.items():
                self.by_load[load] += vectors
        self.by_load = {load: _best_only(v) for load, v in self.by_load.items()}

    def _join(self, week: tuple, day: tuple) -> tuple:
        return tuple(
            min(a + b, c) if i in self.SUMS else max(a, b)
            for i, (a, b, c) in enumerate(zip(week, day, self.cap))
        )

    def _build(self, days: int, busy: int, hard: int) -> list[tuple]:
        key = days, busy, hard
        if key not in self.weeks:
            if days == 0:
                self.weeks[key] = [(0,) * 10] if busy == hard == 0 else []
            else:
                self.weeks[key] = _best_only(
                    self._join(week, day)
                    for (b, h), types in self.by_load.items() if b <= busy and h <= hard
                    for week in self._build(days - 1, busy - b, hard - h) for day in types)
        return self.weeks[key]

    def stress(self, busy: int, hard: int) -> float:
        lowest = np.inf
        for week in self._build(self.days, busy, hard):
            values = list(week)
            for i in (1, 8):
                values[i] = int(self.model.in_lectures(values[i]))
            states = tuple(np.searchsorted(l, v, side="right") for l, v in zip(self.model.limits, values))
            lowest = min(lowest, float(self.model.table[states]))
        return lowest


def stress_limit(inst: Instance, model: WeekModel) -> tuple[float, np.ndarray]:
    """No timetable has a lower stress than this. Also the limit of every group."""
    limits = WeekLimits(model, inst.days)
    periods = np.array([c.lectures * c.length for c in inst.courses])
    hard = periods * hard_courses(inst)
    groups = np.array([limits.stress(int(m @ periods), int(m @ hard)) for m in inst.membership])
    return float((1 - WORST_SHARE) * groups.mean() + WORST_SHARE * groups.max()), groups
