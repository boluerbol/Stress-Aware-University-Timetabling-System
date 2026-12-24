"""Reads a timetabling problem in the ITC-2007 track 3 (.ctt) format."""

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


@dataclass(frozen=True)
class Room:
    id: str
    capacity: int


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

    # Tables derived from the fields above, used by the solvers.
    membership: np.ndarray = field(init=False)  # curriculum x course, 0/1
    clash: np.ndarray = field(init=False)  # course x course, True if never together
    blocked: np.ndarray = field(init=False)  # course x period, True if teacher is away
    sizes: np.ndarray = field(init=False)
    capacities: np.ndarray = field(init=False)  # largest room first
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
        teachers = np.array([c.teacher for c in self.courses])
        self.clash = same_students | (teachers[:, None] == teachers[None, :])
        np.fill_diagonal(self.clash, False)

        self.blocked = np.zeros((n, self.periods), dtype=bool)
        for cid, day, slot in self.unavailable:
            if cid not in index:
                raise ValueError(f"Unavailability for unknown course {cid}")
            if not (0 <= day < self.days and 0 <= slot < self.slots):
                raise ValueError(f"Unavailability of {cid} is outside the week")
            self.blocked[index[cid], day * self.slots + slot] = True

        self.sizes = np.array([c.students for c in self.courses])
        self.capacities = np.sort([r.capacity for r in self.rooms])[::-1]

        # Rooms must be large enough. Some real problems cannot satisfy that:
        # comp01 has 64 lectures for the 60 places in its two big rooms. Then we
        # allow the smallest shortage of seats that makes a solution possible.
        self.seats_short = next(k for k in range(self.sizes.max() + 1) if self._rooms_suffice(k))
        self.seats_needed = self.sizes - self.seats_short

    def _rooms_suffice(self, short: int) -> bool:
        """Do the lectures fit by count, if rooms may be `short` seats too small?"""
        lectures = np.array([c.lectures for c in self.courses])
        return all(
            lectures[self.sizes - short > size].sum()
            <= self.periods * (self.capacities > size).sum()
            for size in [0, *self.capacities]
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
        courses = [
            Course(r[0], r[1], int(r[2]), int(r[3]), int(r[4])) for r in sections["COURSES"]
        ]
        rooms = [Room(r[0], int(r[1])) for r in sections["ROOMS"]]
        curricula = {r[0]: r[2:] for r in sections["CURRICULA"]}
        unavailable = [
            (r[0], int(r[1]), int(r[2])) for r in sections["UNAVAILABILITY_CONSTRAINTS"]
        ]
        expected = [int(header[k]) for k in ("Courses", "Rooms", "Curricula", "Constraints")]
        days, slots = int(header["Days"]), int(header["Periods_per_day"])
    except (KeyError, IndexError) as error:
        raise ValueError(f"{path} is not a valid .ctt file: {error!r}") from error

    found = [len(courses), len(rooms), len(curricula), len(unavailable)]
    if found != expected:
        raise ValueError(f"{path}: header promises {expected}, file contains {found}")
    for r in sections["CURRICULA"]:
        if int(r[1]) != len(r) - 2:
            raise ValueError(f"{path}: curriculum {r[0]} has the wrong number of courses")
    return Instance(header["Name"], days, slots, courses, rooms, curricula, unavailable)
