"""Turns the public EduPage timetable of a college into our .ctt format.

    python -m experiments.convert_edupage FOLDER

FOLDER holds lessons.csv and names.json, copied from the page with the script in
docs/COLLEGE.md. Teachers are numbers there, so no name ever reaches this
computer. The script writes three files into the same folder:

    college.ctt          the problem, teachers available at any time
    college-days.ctt     the same, but teachers come only on their current days
    current.sol          the timetable the college uses now

Columns of lessons.csv: subject, teacher, groups (class.division.part joined by
"+"), periods per lesson, lessons per week, students, and the places as
day-period-room (rooms joined by "&", "x" for a lesson without a place).
"""

import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

DAYS, SLOTS, PERIODS_PER_LECTURE = 5, 10, 2
LUNCH_AFTER = 5  # the page shows 50 minutes between periods 5 and 6


@dataclass(frozen=True)
class Placed:
    subject: str
    teacher: str
    groups: tuple[tuple[int, int, int], ...]  # class, division, part
    length: int
    students: int
    day: int
    slot: int
    room: str


def read(folder: Path) -> tuple[list[Placed], list[str], int]:
    """All placed lessons, the class names, and the number without a place."""
    names = json.loads((folder / "names.json").read_text(encoding="utf-8"))
    placed, left_out = [], 0
    for line in (folder / "lessons.csv").read_text(encoding="utf-8").splitlines():
        subject, teacher, groups, length, _, students, places = line.split(",")
        groups = tuple(tuple(int(x) for x in g.split(".")) for g in groups.split("+"))
        for place in places.split():
            day, period, rooms = place.split("-", 2)
            if day == "x":
                left_out += 1
                continue
            room = "" if rooms in ("", "-1") else names["rooms"][int(rooms)].replace(" ", "")
            placed.append(Placed(names["subjects"][int(subject)], f"T{int(teacher):02d}", groups,
                                 int(length), int(students), int(day), int(period) - 1, room))
    return placed, names["classes"], left_out


def merge_split(placed: list[Placed]) -> list[list[Placed]]:
    """Put the halves of a split class together.

    A class split into parts (English levels, say) has its parts side by side at
    the same time. We keep them side by side: one event with several teachers
    and rooms, which every student of the class attends one part of.
    """
    events, split = [], defaultdict(list)
    for p in placed:
        if all(division == 0 for _, division, _ in p.groups):
            events.append([p])
        else:
            split[p.day, p.slot, p.length, p.groups[0][0], p.groups[0][1]].append(p)
    return events + list(split.values())


def convert(folder: Path) -> None:
    placed, classes, left_out = read(folder)
    events = merge_split(placed)

    # The same lesson several times a week becomes one course.
    courses = defaultdict(list)
    for event in events:
        event.sort(key=lambda p: (p.teacher, p.groups))
        key = (event[0].subject, event[0].length, tuple(p.teacher for p in event),
               tuple(sorted({p.room for p in event if p.room})),
               tuple(sorted({c for p in event for c, _, _ in p.groups})))
        courses[key].append(event)

    used = defaultdict(int)
    rows, lengths, co_teachers, rooms_of, solution = [], [], [], [], []
    members, room_size, days_of_teacher = defaultdict(list), defaultdict(int), defaultdict(set)
    for p in placed:
        days_of_teacher[p.teacher].add(p.day)
        if p.room:
            room_size[p.room] = max(room_size[p.room], p.students)
    teachers_of, taught, places_of = {}, [], {}
    for (subject, length, teachers, rooms, groups), same in sorted(courses.items()):
        words = re.sub(r"[^A-Za-z0-9]+", " ", subject).title().split()
        name = "".join(words)[:24]
        used[name] += 1
        cid = f"{name}_{used[name]}"
        teachers_of[cid] = teachers
        places_of[cid] = [(e[0].day, e[0].slot) for e in same]
        taught.append((cid, subject, set(groups), Counter(e[0].day for e in same)))
        students = sum(p.students for p in same[0])
        rows.append(f"{cid} {teachers[0]} {len(same)} {len({e[0].day for e in same})} {students}")
        lengths.append(f"{cid} {length}")
        if len(set(teachers)) > 1:
            co_teachers.append(f"{cid} {' '.join(sorted(set(teachers) - {teachers[0]}))}")
        if rooms:
            rooms_of.append(f"{cid} {' '.join(rooms)}")
        for c in groups:
            if classes[c] != "booked":  # rooms reserved by a teacher, no students
                members[classes[c]].append(cid)
        for event in same:
            solution.append(f"{cid} {'+'.join(rooms) or '-'} {event[0].day} {event[0].slot}")

    # A class has a subject at most once a day, except where it is not so today.
    different_days, exceptions = [], 0
    for i, (a, subject, groups, days) in enumerate(taught):
        for b, other_subject, other_groups, other_days in taught[i:]:
            if subject != other_subject or not groups & other_groups:
                continue
            if max(days.values()) > 1 if a == b else days.keys() & other_days.keys():
                exceptions += 1
            elif a != b or len(days) > 1:
                different_days.append(f"{a} {b}")

    # A booked room is reserved for a fixed time, so it cannot move.
    pinned = []
    for (_, length, _, _, groups), (cid, *_) in zip(sorted(courses), taught):
        if any(classes[c] == "booked" for c in groups):
            kept = {(d, s + k) for d, s in places_of[cid] for k in range(length)}
            pinned += [f"{cid} {day} {slot}" for day in range(DAYS) for slot in range(SLOTS)
                       if (day, slot) not in kept]
    is_pinned = {line.split()[0] for line in pinned}

    away = [f"{cid} {day} {slot}" for cid, teachers in teachers_of.items() if cid not in is_pinned
            for day in range(DAYS) if any(day not in days_of_teacher[t] for t in teachers)
            for slot in range(SLOTS)]
    for file, unavailable in (("college.ctt", pinned), ("college-days.ctt", pinned + away)):
        header = {
            "Name": "College" if file == "college.ctt" else "College-current-teacher-days",
            "Courses": len(rows), "Rooms": len(room_size), "Days": DAYS, "Periods_per_day": SLOTS,
            "Curricula": len(members), "Constraints": len(unavailable),
            "Periods_per_lecture": PERIODS_PER_LECTURE, "Lunch_after_period": LUNCH_AFTER,
        }
        sections = {
            "COURSES": rows,
            "ROOMS": [f"{r} {n}" for r, n in sorted(room_size.items())],
            "CURRICULA": [f"{c} {len(m)} {' '.join(m)}" for c, m in sorted(members.items())],
            "UNAVAILABILITY_CONSTRAINTS": unavailable,
            "LESSON_LENGTHS": lengths, "CO_TEACHERS": co_teachers, "FIXED_ROOMS": rooms_of,
            "DIFFERENT_DAYS": different_days,
        }
        text = "\n".join(f"{k}: {v}" for k, v in header.items())
        for title, lines in sections.items():
            text += f"\n\n{title}:\n" + "\n".join(lines)
        (folder / file).write_text(text + "\n\nEND.\n", encoding="utf-8")
    (folder / "current.sol").write_text("\n".join(solution) + "\n", encoding="utf-8")
    print(f"{len(placed)} placed lessons became {len(rows)} courses with {len(solution)} "
          f"events a week for {len(members)} classes; {left_out} lessons had no place; "
          f"{len(different_days)} pairs keep to different days, {exceptions} share a day now")


if __name__ == "__main__":
    convert(Path(sys.argv[1]))
