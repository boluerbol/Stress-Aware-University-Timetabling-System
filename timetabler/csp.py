"""Approach A, step 1: constraint satisfaction.

    variable     one lecture
    domain       every (period, room) it could use
    constraints  two lectures that share a teacher or students need different
                 periods; any two lectures need different (period, room) pairs

Longer lessons: the period is the one where the lesson starts, and "different
periods" means that the lessons do not overlap. When the rooms are given, sharing
a room is one more clash, and only the period is left to choose.

Room size, special rooms and teacher absence concern one lecture only, so they are applied
once, when the domains are built.

A domain is stored as the bits of one integer: bit (period * rooms + room) is 1
while that option is still open. Removing options is then a single "and".
"""

import random
import time
from collections import deque
from dataclasses import dataclass

import numpy as np

from .instance import Instance


@dataclass(frozen=True)
class Settings:
    """Switches for the comparison in the evaluation."""

    most_constrained_first: bool = True
    forward_checking: bool = True
    arc_consistency: bool = True


@dataclass
class Stats:
    nodes: int = 0
    restarts: int = 0


class LimitReached(Exception):
    """This attempt has taken too long: restart with other random choices."""


class CSP:
    def __init__(self, inst: Instance, settings: Settings = Settings()):
        self.inst, self.settings = inst, settings
        self.trouble: list[int] = []  # per lecture: 1 + how often it ran out of options
        self.rooms = 1 if inst.rooms_fixed else len(inst.rooms)
        self.course_of = [c for c, k in enumerate(inst.courses) for _ in range(k.lectures)]
        n = len(self.course_of)
        # Two lectures of one course also need different periods.
        self.clashing = [
            [
                j
                for j in range(n)
                if j != i
                and (
                    self.course_of[i] == self.course_of[j]
                    or inst.clash[self.course_of[i], self.course_of[j]]
                    or inst.apart[self.course_of[i], self.course_of[j]]
                )
            ]
            for i in range(n)
        ]
        every_room = (1 << self.rooms) - 1
        self.period_bits = [every_room << (p * self.rooms) for p in range(inst.periods)]
        day = (1 << (self.rooms * inst.slots)) - 1
        self.day_bits = [day << (p // inst.slots * inst.slots * self.rooms) for p in range(inst.periods)]
        self.apart = [
            {j for j in self.clashing[i] if inst.apart[self.course_of[i], self.course_of[j]]}
            for i in range(n)
        ]
        # overlap[a][b][p]: where a lesson of length b cannot start if one of
        # length a starts in period p.
        longest = int(inst.lengths.max())
        self.length_of = [int(inst.lengths[c]) for c in self.course_of]
        self.overlap = [
            [
                [
                    sum(self.period_bits[max(0, p - b + 1) : p + a])
                    for p in range(inst.periods)
                ]
                for b in range(longest + 1)
            ]
            for a in range(longest + 1)
        ]

        # Rooms are numbered from largest to smallest.
        fits = inst.capacities[None, : self.rooms] >= inst.seats_needed[:, None]
        if not inst.rooms_fixed:
            fits &= np.array([[k.room_kind == kind for kind in inst.room_kinds] for k in inst.courses])
        self.start = []
        for c in self.course_of:
            room_bits = sum(1 << r for r in range(self.rooms) if fits[c, r])
            self.start.append(
                sum(
                    room_bits << (p * self.rooms)
                    for p in range(inst.periods)
                    if not inst.blocked[c, p]
                )
            )

    def ruled_out(self, i: int, period: int, j: int) -> int:
        """The options that lecture j loses when a clashing lecture i starts in `period`."""
        if j in self.apart[i]:
            return self.day_bits[period]
        return self.overlap[self.length_of[i]][self.length_of[j]][period]

    # -- making domains smaller ----------------------------------------------

    def only_period(self, domain: int) -> int | None:
        """The period if every option left is in the same one."""
        period = ((domain & -domain).bit_length() - 1) // self.rooms
        return period if domain & ~self.period_bits[period] == 0 else None

    def ac3(self, domains: list[int], queue: deque) -> bool:
        """Arc consistency. Returns False if some lecture has no option left.

        An option of lecture i must be dropped when no option of lecture j goes
        with it. For our two constraints this can only happen when j is down to
        one period (clashing lectures) or to one single option (any lectures),
        so those are the only cases to look at.
        """
        while queue:
            j = queue.popleft()
            if not domains[j]:
                return False
            changes = []
            period = self.only_period(domains[j])
            if period is not None:
                changes.append((self.clashing[j], period, 0))
            if not self.inst.rooms_fixed and domains[j] & (domains[j] - 1) == 0:
                changes.append((range(len(domains)), None, domains[j]))
            for lectures, period, option in changes:
                for i in lectures:
                    forbidden = option if period is None else self.ruled_out(j, period, i)
                    if i != j and domains[i] & forbidden:
                        domains[i] &= ~forbidden
                        if not domains[i]:
                            self.trouble[i] += 1
                            return False
                        queue.append(i)
        return True

    def forward_check(self, domains: list[int], i: int, open_: set[int]) -> bool:
        """Remove what lecture i's new place rules out for lectures still open."""
        period = self.only_period(domains[i])
        for j in self.clashing[i]:
            if j in open_:
                domains[j] &= ~self.ruled_out(i, period, j)
        for j in open_:
            if not self.inst.rooms_fixed:
                domains[j] &= ~domains[i]
            if not domains[j]:
                self.trouble[j] += 1
                return False
        return True

    # -- search ----------------------------------------------------------------

    def options(self, domain: int, rng: random.Random) -> list[int]:
        """Open options in random order of period, smallest fitting room first."""
        values = []
        while domain:
            low = domain & -domain
            values.append(low)
            domain ^= low
        order = [rng.random() for _ in range(self.inst.periods)]
        rooms = self.rooms
        values.sort(key=lambda v: (order[(v.bit_length() - 1) // rooms], -v.bit_length()))
        return values

    def consistent(self, domains, i, done) -> bool:
        """Plain check against lectures already placed (used without look-ahead)."""
        period = self.only_period(domains[i])
        if any(j in done and domains[j] & self.ruled_out(i, period, j) for j in self.clashing[i]):
            return False
        return self.inst.rooms_fixed or all(domains[j] != domains[i] for j in done)

    def search(self, rng: random.Random, stats: Stats, node_limit: int, deadline: float):
        """One attempt. Returns the chosen option of every lecture, or None."""
        s = self.settings
        domains = list(self.start)
        self.trouble = self.trouble or [1] * len(domains)
        if s.arc_consistency and not self.ac3(domains, deque(range(len(domains)))):
            return None
        tie = [rng.random() for _ in domains]
        used = 0

        def extend(domains: list[int], open_: set[int]):
            nonlocal used
            if not open_:
                return domains
            if s.most_constrained_first:
                # Few options left, or often the cause of a dead end in earlier attempts.
                i = min(open_, key=lambda j: (domains[j].bit_count() / self.trouble[j], -len(self.clashing[j]), tie[j]))
            else:
                i = min(open_)
            rest = open_ - {i}
            done = set(range(len(domains))) - open_
            for value in self.options(domains[i], rng):
                used += 1
                stats.nodes += 1
                if used > node_limit or time.perf_counter() > deadline:
                    raise LimitReached
                smaller = list(domains)
                smaller[i] = value
                if s.forward_checking:
                    ok = self.forward_check(smaller, i, rest)
                else:
                    ok = self.consistent(smaller, i, done)
                if ok and s.arc_consistency:
                    ok = self.ac3(smaller, deque([i]))
                if ok:
                    found = extend(smaller, rest)
                    if found is not None:
                        return found
            return None

        return extend(domains, set(range(len(domains))))

    def solve(self, rng: random.Random, seconds: float, stats: Stats | None = None):
        """Restart until a timetable is found. Returns a course x period table,
        or None if there is no solution or the time is up."""
        stats = stats if stats is not None else Stats()
        deadline = time.perf_counter() + seconds
        limit = 3 * len(self.course_of)
        self.trouble = []
        while time.perf_counter() < deadline:
            try:
                found = self.search(rng, stats, limit, deadline)
            except LimitReached:
                stats.restarts += 1
                limit = int(limit * 1.1) + 10
                continue
            if found is None:
                return None  # every option was tried: there is no solution
            plan = np.zeros((len(self.inst.courses), self.inst.periods), dtype=bool)
            for c, value in zip(self.course_of, found):
                plan[c, (value.bit_length() - 1) // self.rooms] = True
            return plan
        return None
