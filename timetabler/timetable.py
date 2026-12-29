"""A finished timetable, and an independent check that it has no clashes.

The checker deliberately shares no code with the solvers. It works from the
list of placed lectures only, so a bug in a solver cannot hide itself here.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .instance import Instance


@dataclass(frozen=True)
class Placement:
    course: str
    day: int
    slot: int
    room: str


@dataclass
class Timetable:
    instance: Instance
    placements: list[Placement]
    approach: str = ""


def assign_rooms(inst: Instance, plan: np.ndarray) -> list[Placement]:
    """Give every lecture in a course x period table a room.

    Largest class first, into its usual room if that is free and big enough,
    otherwise into the smallest room that fits. Only rooms of the kind it needs count. A class too big for every free
    room gets the largest one left. This leaves the fewest students unseated.
    """
    usual: dict[int, Counter] = defaultdict(Counter)
    placements = []
    if inst.rooms_fixed:
        for c, period in np.argwhere(plan):
            course = inst.courses[c]
            day, slot = divmod(int(period), inst.slots)
            placements.append(Placement(course.id, day, slot, " + ".join(course.fixed_rooms)))
        return placements
    for period in range(inst.periods):
        free = sorted(inst.rooms, key=lambda r: r.capacity)
        for c in sorted(np.flatnonzero(plan[:, period]), key=lambda c: -inst.sizes[c]):
            usable = [r for r in free if r.kind == inst.courses[c].room_kind]
            if not usable:
                raise ValueError(f"More lectures than rooms in period {period}")
            fitting = [r for r in usable if r.capacity >= inst.sizes[c]]
            if fitting:
                room = max(fitting, key=lambda r: (usual[c][r.id], -r.capacity))
            else:
                room = usable[-1]  # the checker reports it if this is not allowed
            free.remove(room)
            usual[c][room.id] += 1
            day, slot = divmod(period, inst.slots)
            placements.append(Placement(inst.courses[c].id, day, slot, room.id))
    return placements


def read_solution(path: Path, inst: Instance) -> np.ndarray:
    """A plan from an ITC-2007 solution file: course, room, day, period per line."""
    index = {c.id: i for i, c in enumerate(inst.courses)}
    plan = np.zeros((len(index), inst.periods), dtype=bool)
    for line in path.read_text(encoding="utf-8").splitlines():
        course, _, day, slot = line.split()
        plan[index[course], int(day) * inst.slots + int(slot)] = True
    return plan


def find_clashes(tt: Timetable) -> list[str]:
    """Return every broken hard rule in words. An empty list means clash-free."""
    inst = tt.instance
    course = {c.id: c for c in inst.courses}
    rooms = {r.id: r.capacity for r in inst.rooms}
    kind_of = {r.id: r.kind for r in inst.rooms}
    if inst.rooms_fixed:
        rooms = {" + ".join(c.fixed_rooms): float("inf") for c in inst.courses}
    problems = []

    count = Counter(p.course for p in tt.placements)
    for c in inst.courses:
        if count[c.id] != c.lectures:
            problems.append(f"{c.id} has {count[c.id]} lectures instead of {c.lectures}")

    unavailable = set(inst.unavailable)
    by_period = defaultdict(list)
    for p in tt.placements:
        if p.course not in course or p.room not in rooms:
            problems.append(f"Unknown course or room in {p}")
            continue
        during = range(p.slot, p.slot + course[p.course].length)
        if not (0 <= p.day < inst.days and 0 <= p.slot and during[-1] < inst.slots):
            problems.append(f"{p.course} is placed outside the week")
        if any((p.course, p.day, slot) in unavailable for slot in during):
            problems.append(f"{p.course} is placed when its teacher is unavailable")
        if inst.rooms_fixed and p.room != " + ".join(course[p.course].fixed_rooms):
            problems.append(f"{p.course} is not in its own room")
        if not inst.rooms_fixed and kind_of[p.room] != course[p.course].room_kind:
            problems.append(f"{p.course} is in room {p.room}, which is of another kind")
        if rooms[p.room] + inst.seats_short < course[p.course].students:
            problems.append(f"Room {p.room} is too small for {p.course}")
        for slot in during:
            by_period[p.day, slot].append(p)

    days_of = defaultdict(Counter)
    for p in tt.placements:
        days_of[p.course][p.day] += 1
    for a, b in inst.different_days:
        for day, n in days_of[a].items():
            if (n > 1 if a == b else days_of[b][day]):
                problems.append(f"{a} and {b} are both on day {day + 1}")

    for (day, slot), here in sorted(by_period.items()):
        when = f"day {day + 1}, slot {slot + 1}"
        used = Counter(r for p in here for r in course[p.course].fixed_rooms or [p.room] if r)
        for room, n in used.items():
            if n > 1:
                problems.append(f"Room {room} is used {n} times on {when}")
        for teacher, n in Counter(
            t for p in here for t in (course[p.course].teacher, *course[p.course].co_teachers)
        ).items():
            if n > 1:
                problems.append(f"Teacher {teacher} has {n} lectures on {when}")
        for name, members in inst.curricula.items():
            n = sum(p.course in members for p in here)
            if n > 1:
                problems.append(f"Students of {name} have {n} lectures on {when}")
    return problems


def itc_penalties(tt: Timetable) -> dict[str, int]:
    """The four soft penalties of the ITC-2007 competition (lower is better)."""
    inst = tt.instance
    capacity = {r.id: r.capacity for r in inst.rooms}
    length = {c.id: c.length for c in inst.courses}
    size = {c.id: c.students for c in inst.courses}
    days, used_rooms = defaultdict(set), defaultdict(set)
    for p in tt.placements:
        days[p.course].add(p.day)
        used_rooms[p.course].add(p.room)

    isolated = 0
    for members in inst.curricula.values():
        busy = {
            (p.day, p.slot + k)
            for p in tt.placements if p.course in members
            for k in range(length[p.course])
        }
        isolated += sum((d, s - 1) not in busy and (d, s + 1) not in busy for d, s in busy)
    return {
        "room_capacity": 0 if inst.rooms_fixed else sum(
            max(0, size[p.course] - capacity[p.room]) for p in tt.placements
        ),
        "min_working_days": 5 * sum(max(0, c.min_days - len(days[c.id])) for c in inst.courses),
        "compactness": 2 * isolated,
        "room_stability": sum(len(r) - 1 for r in used_rooms.values()),
    }
