"""Reads a timetabling problem in the ITC-2007 track 3 (.ctt) format.

Four optional sections go beyond that format. A real timetable needed them:

    LESSON_LENGTHS   <course> <periods>      each lesson fills that many periods
    CO_TEACHERS      <course> <teacher> ...  more teachers busy at the same time
    FIXED_ROOMS      <course> <room> ...     the rooms are given, not chosen
    DIFFERENT_DAYS   <course> <course>       never on the same day; a course named
                                             twice has at most one lesson a day

and two optional header lines. Periods_per_lecture: how many short periods make
one lecture for the stress model (1 if absent). Lunch_after_period: how many
periods of a day come before the lunch break (0 or absent: no lunch break).
"""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class Course:
    id: str
    teacher: str
    lectures: int
    min_days: int
    students: int
    length: int = 1  # periods that one lesson fills
    co_teachers: tuple[str, ...] = ()
    fixed_rooms: tuple[str, ...] = ()
    room_kind: str = ""  # such as "Computers"; empty for an ordinary room


@dataclass(frozen=True)
class Room:
    id: str
    capacity: int
    kind: str = ""  # a special room is kept for the lessons that need its kind


@dataclass
class Instance:
    """One problem. A period is one number: day * periods_per_day + slot."""

    name: str
    days: int
    slots: int  # teaching slots in one day
    courses: list[Course]
    rooms: list[Room]
    curricula: dict[str, list[str]]  # groups of courses taken by the same students
    unavailable: list[tuple[str, int, int]]
    periods_per_lecture: int = 1
    different_days: list[tuple[str, str]] = field(default_factory=list)
    hard_subjects: set[str] | None = None  # chosen by a person, see stress.hard_courses
    lunch_after: int = 0  # slots before the lunch break, 0 without one
    # Two wishes a person may have beside a calm week, each from 0 (off) upwards. See scoring.py.
    home_early: float = 0.0  # groups should finish their days early
    short_gaps: float = 0.0  # groups and teachers should not wait between lessons

    # Tables derived from the fields above, used by the solvers.
    membership: np.ndarray = field(init=False)  # curriculum x course, 0/1
    clash: np.ndarray = field(init=False)  # course x course, True if never together
    blocked: np.ndarray = field(init=False)  # course x period, True if no lesson may start
    apart: np.ndarray = field(init=False)  # course x course, True if never on the same day
    lengths: np.ndarray = field(init=False)
    longer: list[np.ndarray] = field(init=False)  # the lessons of more than 1, 2, ... periods
    rooms_fixed: bool = field(init=False)  # rooms are given for the whole problem
    sizes: np.ndarray = field(init=False)
    capacities: np.ndarray = field(init=False)  # largest room first
    room_kinds: list[str] = field(init=False)  # in the order of `capacities`
    room_sets: list[tuple] = field(init=False)  # per kind: its courses, and its capacities
    seats_needed: np.ndarray = field(init=False)  # smallest room size allowed
    seats_short: int = field(init=False)  # 0 unless the rooms cannot suffice

    def __post_init__(self):
        index = {c.id: i for i, c in enumerate(self.courses)}
        if len(index) != len(self.courses):
            raise ValueError("Two courses have the same id")
        n = len(self.courses)

        self.membership = np.zeros((len(self.curricula), n), dtype=np.int64)
        for q, (name, members) in enumerate(self.curricula.items()):
            for cid in members:
                if cid not in index:
                    raise ValueError(f"Curriculum {name} lists unknown course {cid}")
                self.membership[q, index[cid]] = 1

        same_students = (self.membership.T @ self.membership) > 0
        self.apart = np.zeros((n, n), dtype=bool)
        for a, b in self.different_days:
            self.apart[index[a], index[b]] = self.apart[index[b], index[a]] = True
        self.lengths = np.array([c.length for c in self.courses])
        self.longer = [np.flatnonzero(self.lengths > k) for k in range(1, self.lengths.max())]
        self.rooms_fixed = any(c.fixed_rooms for c in self.courses)
        if self.lengths.max() > 1 and not self.rooms_fixed:
            raise ValueError("Lessons longer than one period need FIXED_ROOMS")
        self.clash = same_students | self._share([(c.teacher, *c.co_teachers) for c in self.courses])
        if self.rooms_fixed:
            self.clash |= self._share([c.fixed_rooms for c in self.courses])
        np.fill_diagonal(self.clash, False)

        self.blocked = np.zeros((n, self.periods), dtype=bool)
        for cid, day, slot in self.unavailable:
            if cid not in index:
                raise ValueError(f"Unavailability for unknown course {cid}")
            if not (0 <= day < self.days and 0 <= slot < self.slots):
                raise ValueError(f"Unavailability of {cid} is outside the week")
            # A longer lesson must not reach into this period either.
            first = max(0, slot - self.courses[index[cid]].length + 1)
            self.blocked[index[cid], day * self.slots + first : day * self.slots + slot + 1] = True
        for c, length in enumerate(self.lengths):  # no lesson runs past the end of a day
            self.blocked[c, np.arange(self.periods) % self.slots + length > self.slots] = True

        self.sizes = np.array([c.students for c in self.courses])
        by_size = sorted(self.rooms, key=lambda r: -r.capacity)
        self.capacities = np.array([r.capacity for r in by_size])
        self.room_kinds = [r.kind for r in by_size]
        self.room_sets = [(slice(None), self.capacities)]
        if any(self.room_kinds) or any(c.room_kind for c in self.courses):
            self.room_sets = [
                (np.array([i for i, c in enumerate(self.courses) if c.room_kind == kind]),
                 np.array([r.capacity for r in by_size if r.kind == kind], dtype=int))
                for kind in sorted({c.room_kind for c in self.courses})
            ]
            if not self.rooms_fixed and any(len(rooms) == 0 for _, rooms in self.room_sets):
                raise ValueError("A lesson needs a kind of room that does not exist")

        if self.rooms_fixed:
            self.seats_short, self.seats_needed = 0, np.zeros(n, dtype=int)
            return
        # Rooms must be large enough. Some real problems cannot satisfy that:
        # comp01 has 64 lectures for the 60 places in its two big rooms. Then we
        # allow the smallest shortage of seats that makes a solution possible.
        self.seats_short = next(k for k in range(self.sizes.max() + 1) if self._rooms_suffice(k))
        self.seats_needed = self.sizes - self.seats_short

    @staticmethod
    def _share(names) -> np.ndarray:
        """course x course, True if the two have a name in common."""
        number = {name: i for i, name in enumerate(sorted({x for group in names for x in group}))}
        has = np.zeros((len(names), len(number)), dtype=np.int64)
        for c, group in enumerate(names):
            has[c, [number[x] for x in group]] = 1
        return (has @ has.T) > 0

    def occupied(self, starts: np.ndarray) -> np.ndarray:
        """From when lessons start to how many lessons of a course run in each period."""
        busy = starts.astype(np.float32)
        for k, longer in enumerate(self.longer, 1):
            busy[longer, k:] += starts[longer, :-k]
        return busy

    def _rooms_suffice(self, short: int) -> bool:
        """Do the lectures fit by count, if rooms may be `short` seats too small?"""
        lectures = np.array([c.lectures for c in self.courses])
        return all(
            lectures[courses][self.sizes[courses] - short > size].sum()
            <= self.periods * (capacities > size).sum()
            for courses, capacities in self.room_sets
            for size in [0, *capacities]
        )

    @property
    def periods(self) -> int:
        return self.days * self.slots


def load_ctt(path) -> Instance:
    """Parse a .ctt file. Raises ValueError if the file contradicts its header."""
    header: dict[str, str] = {}
    sections: dict[str, list[list[str]]] = {}
    current = None
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line == "END.":
            break
        if line.endswith(":") and " " not in line:
            current = line[:-1]
            sections[current] = []
        elif current is None:
            key, _, value = line.partition(":")
            header[key.strip()] = value.strip()
        else:
            sections[current].append(line.split())

    try:
        length, co_teachers, fixed_rooms = (
            {r[0]: r[1:] for r in sections.get(name, [])}
            for name in ("LESSON_LENGTHS", "CO_TEACHERS", "FIXED_ROOMS")
        )
        courses = [
            Course(
                r[0], r[1], int(r[2]), int(r[3]), int(r[4]), int(length.get(r[0], [1])[0]),
                tuple(co_teachers.get(r[0], ())), tuple(fixed_rooms.get(r[0], ())),
            )
            for r in sections["COURSES"]
        ]
        rooms = [Room(r[0], int(r[1])) for r in sections["ROOMS"]]
        curricula = {r[0]: r[2:] for r in sections["CURRICULA"]}
        unavailable = [
            (r[0], int(r[1]), int(r[2])) for r in sections["UNAVAILABILITY_CONSTRAINTS"]
        ]
        expected = [int(header[k]) for k in ("Courses", "Rooms", "Curricula", "Constraints")]
        days, slots = int(header["Days"]), int(header["Periods_per_day"])
        per_lecture = int(header.get("Periods_per_lecture", 1))
        lunch_after = int(header.get("Lunch_after_period", 0))
    except (KeyError, IndexError) as error:
        raise ValueError(f"{path} is not a valid .ctt file: {error!r}") from error

    found = [len(courses), len(rooms), len(curricula), len(unavailable)]
    if found != expected:
        raise ValueError(f"{path}: header promises {expected}, file contains {found}")
    different_days = [tuple(r) for r in sections.get("DIFFERENT_DAYS", [])]
    known, room_ids = {c.id for c in courses}, {r.id for r in rooms}
    for extra in (length, co_teachers, fixed_rooms):
        if not extra.keys() <= known:
            raise ValueError(f"{path}: unknown course {sorted(extra.keys() - known)[0]}")
    if any(len(pair) != 2 or not set(pair) <= known for pair in different_days):
        raise ValueError(f"{path}: DIFFERENT_DAYS needs two known courses per line")
    for c in courses:
        if c.length < 1 or not set(c.fixed_rooms) <= room_ids:
            raise ValueError(f"{path}: wrong length or unknown room for {c.id}")
    for r in sections["CURRICULA"]:
        if int(r[1]) != len(r) - 2:
            raise ValueError(f"{path}: curriculum {r[0]} has the wrong number of courses")
    return Instance(header["Name"], days, slots, courses, rooms, curricula, unavailable,
                    per_lecture, different_days, lunch_after=lunch_after)
