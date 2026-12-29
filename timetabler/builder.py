"""Turns a teacher's own tables into a timetabling problem, and reads and writes Excel.

A problem is described by a Draft: three small tables and the shape of the week.
"""

import io
import re
from dataclasses import dataclass, field, replace

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment

from .instance import Course, Instance, Room
from .report import DAY_NAMES
from .stress import HARD_WORDS, subject

LESSONS = ["Subject", "Teacher", "Groups", "Lessons a week", "Students", "Hard", "Room type"]
TEACHERS = ["Teacher", "Days off", "Hours off"]
ROOMS = ["Room", "Seats", "Type"]
MAX_ROWS = 400
EVERY_DAY = "Every day"


@dataclass
class Draft:
    lessons: pd.DataFrame
    teachers: pd.DataFrame
    rooms: pd.DataFrame
    days: int = 5
    slots: int = 6
    first_lesson: str = "08:30"
    minutes: int = 80
    pause: int = 10
    lunch_after: int = 0  # slots before the lunch break, 0 without one
    lunch_minutes: int = 50

    def times(self) -> list[str]:
        """When each lesson of the day starts and ends."""
        return slot_times(self.first_lesson, self.minutes, self.pause, self.slots,
                          self.lunch_after, self.lunch_minutes)


def slot_times(first: str, minutes: int, pause: int, slots: int, lunch_after=0, lunch_minutes=0) -> list[str]:
    """ "08:30-09:50" and so on, one for each slot of a day. Lunch takes the place of one break."""
    hour, minute = map(int, first.split(":"))
    starts = [hour * 60 + minute + i * (minutes + pause)
              + (lunch_minutes - pause if 0 < lunch_after <= i else 0) for i in range(slots)]
    return [f"{clock(s)}-{clock(s + minutes)}" for s in starts]


def read_times(path, slots: int) -> list[str] | None:
    """The bell times of a school from a file with one line per slot, or None without a good file."""
    if not path.exists():
        return None
    lines = path.read_text(encoding="utf-8").split()
    good = len(lines) == slots and all(re.fullmatch(r"\d\d:\d\d-\d\d:\d\d", line) for line in lines)
    return lines if good else None


def clock(minutes: int) -> str:
    return f"{minutes // 60 % 24:02}:{minutes % 60:02}"


def empty() -> Draft:
    return Draft(
        pd.DataFrame([["", "", "", 2, 25, False, ""]], columns=LESSONS),
        pd.DataFrame([["", [], []]], columns=TEACHERS),
        pd.DataFrame([["Room 1", 30, ""]], columns=ROOMS),
    )


def example() -> Draft:
    """A small invented faculty: four groups, nine teachers, five rooms."""
    rows = [
        ("Mathematics", "Aidarova", "CS-1, CS-2", 3, 50, True),
        ("Programming", "Lee", "CS-1", 3, 25, True),
        ("Programming", "Lee", "CS-2", 3, 25, True),
        ("Physics", "Novak", "CS-1, CS-2", 2, 50, True),
        ("English", "Brown", "CS-1", 2, 25, False),
        ("English", "Brown", "CS-2", 2, 25, False),
        ("History", "Osmonov", "CS-1, CS-2, EC-1, EC-2", 1, 95, False),
        ("Statistics", "Aidarova", "EC-1, EC-2", 3, 45, True),
        ("Economics", "Garcia", "EC-1", 3, 23, False),
        ("Economics", "Garcia", "EC-2", 3, 22, False),
        ("Accounting", "Kim", "EC-1", 2, 23, False),
        ("Accounting", "Kim", "EC-2", 2, 22, False),
        ("English", "Petrova", "EC-1", 2, 23, False),
        ("English", "Petrova", "EC-2", 2, 22, False),
        ("Sport", "Bakirov", "CS-1, CS-2", 1, 50, False),
        ("Sport", "Bakirov", "EC-1, EC-2", 1, 45, False),
    ]
    rows = [(*r, "Computers" if r[0] == "Programming" else "") for r in rows]
    return Draft(
        pd.DataFrame(rows, columns=LESSONS),
        pd.DataFrame([["Lee", ["Fri"], []], ["Novak", ["Mon", "Tue"], []]], columns=TEACHERS),
        pd.DataFrame([["Hall", 100, ""], ["B-1", 60, ""], ["A-1", 50, ""], ["A-2", 30, ""],
                      ["Lab", 30, "Computers"]], columns=ROOMS),
    )


def sounds_hard(subject: str) -> bool:
    return any(word in subject.lower() for word in HARD_WORDS)


def names(text) -> list[str]:
    """ "CS-1, CS-2" is two names. Each is kept once, in the order written."""
    return list(dict.fromkeys(part.strip() for part in re.split(r"[,;]", str(text)) if part.strip()))


def text(value) -> str:
    return "" if value is None or (not isinstance(value, list) and pd.isna(value)) else str(value).strip()


def number(value) -> int:
    """0 where a cell is empty or holds no number, so that `check` can report it."""
    value = pd.to_numeric(value, errors="coerce")
    return 0 if pd.isna(value) or abs(value) > 1e6 else int(value)


@dataclass
class _Row:
    line: int
    subject: str
    teacher: str
    groups: list[str]
    lessons: int
    students: int
    hard: bool
    room_type: str


def room_type(value) -> str:
    """The same type for "Computers" and " computers "."""
    return " ".join(text(value).lower().split())


def _rows(draft: Draft) -> list[_Row]:
    rows = []
    for line, r in enumerate(draft.lessons[LESSONS].itertuples(index=False), 1):
        subject, teacher, groups = text(r[0]), text(r[1]), names(text(r[2]))
        if subject or teacher or groups:  # an untouched row is no mistake
            hard = r[5] is True or text(r[5]).lower() in ("true", "yes", "1", "1.0")
            rows.append(_Row(line, subject, teacher, groups, number(r[3]), number(r[4]), hard, room_type(r[6])))
    return rows


def hour_choices(days: int, slots: int) -> list[str]:
    """ "Mon 1" is the first lesson on Monday, "Every day 1" the first lesson of all days."""
    return [f"{day} {s}" for day in [EVERY_DAY, *DAY_NAMES[:days]] for s in range(1, slots + 1)]


def hours(value) -> list[str]:
    """Hours off as a list. People may also write "mon 1-3" in Excel."""
    result = []
    for part in value if isinstance(value, (list, tuple)) else names(text(value)):
        found = re.fullmatch(r"\s*([a-z ]*[a-z])\.?\s*(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s*", part, re.IGNORECASE)
        if not found:
            continue
        word = " ".join(found[1].lower().split())
        day = EVERY_DAY if word in ("every day", "daily") else word[:3].title()
        if day == EVERY_DAY or day in DAY_NAMES[:7]:
            result += [f"{day} {s}" for s in range(int(found[2]), int(found[3] or found[2]) + 1)]
    return list(dict.fromkeys(result))


def _times_off(draft: Draft) -> dict[str, set[tuple[int, int]]]:
    """Teacher -> every (day, lesson) at which they cannot teach."""
    result: dict[str, set[tuple[int, int]]] = {}
    for teacher, days, single in draft.teachers[TEACHERS].itertuples(index=False):
        off = result.setdefault(text(teacher), set())
        chosen = days if isinstance(days, (list, tuple)) else names(text(days))
        numbers = {DAY_NAMES.index(d[:3].title()) for d in chosen if d[:3].title() in DAY_NAMES}
        off.update((d, s) for d in numbers for s in range(draft.slots))
        for entry in hours(single):
            day, slot = entry.rsplit(" ", 1)
            off.update((d, int(slot) - 1) for d in range(draft.days) if day in (EVERY_DAY, DAY_NAMES[d]))
        result[text(teacher)] = {(d, s) for d, s in off if d < draft.days and 0 <= s < draft.slots}
    return result


def _rooms(draft: Draft) -> list[Room]:
    return [Room(text(n), number(s), room_type(t))
            for n, s, t in draft.rooms[ROOMS].itertuples(index=False) if text(n)]


def totals(draft: Draft) -> tuple[int, int, int, int]:
    """Lessons, groups, teachers and rooms."""
    rows = _rows(draft)
    return (sum(r.lessons for r in rows), len({g for r in rows for g in r.groups}),
            len({r.teacher for r in rows if r.teacher}), len(_rooms(draft)))


def check(draft: Draft) -> list[str]:
    """Everything that makes a timetable impossible, in words a teacher can act on."""
    rows, rooms, off = _rows(draft), _rooms(draft), _times_off(draft)
    if not rows:
        return ["Add at least one lesson."]
    problems = []
    if len(rows) > MAX_ROWS:
        problems.append(f"The app takes at most {MAX_ROWS} rows of lessons.")
    for r in rows:
        missing = [name for name, value in
                   [("a subject", r.subject), ("a teacher", r.teacher), ("a group", r.groups)] if not value]
        if missing:
            problems.append(f"Row {r.line} needs {' and '.join(missing)}.")
        if r.lessons < 1:
            problems.append(f"Row {r.line} needs at least 1 lesson a week.")
    if not rooms:
        problems.append("Add at least one room.")
    if len({r.id for r in rooms}) < len(rooms):
        problems.append("Two rooms have the same name.")

    week = draft.days * draft.slots
    load: dict[tuple[str, str], int] = {}
    for r in rows:
        load["Teacher", r.teacher] = load.get(("Teacher", r.teacher), 0) + r.lessons
        for g in r.groups:
            load["Group", g] = load.get(("Group", g), 0) + r.lessons
    for (kind, name), lessons in load.items():
        places = week - len(off.get(name, ())) if kind == "Teacher" else week
        if name and lessons > places:
            problems.append(f"{kind} {name} has {lessons} lessons, but only {places} places in the week.")
    for kind in sorted({r.room_type for r in rows}) if rooms else ():
        total = sum(r.lessons for r in rows if r.room_type == kind)
        count = sum(r.kind == kind for r in rooms)
        if not count:
            line = next(r.line for r in rows if r.room_type == kind)
            problems.append(f"Row {line} needs a room of type {kind}, but no room has that type." if kind else
                            f"Row {line} needs an ordinary room, but every room has a type.")
        elif total > count * week:
            which = f"rooms of type {kind}" if kind else "ordinary rooms"
            problems.append(f"There are {total} lessons for {which}, but they offer only {count * week} places.")
    return problems


def build(draft: Draft) -> Instance:
    """The problem that both approaches solve. Call `check` first."""
    rows = _rows(draft)
    off = _times_off(draft)
    seen: dict[str, int] = {}
    courses, curricula, unavailable = [], {}, []
    for r in rows:
        seen[r.subject] = seen.get(r.subject, 0) + 1
        course = Course(f"{r.subject}_{seen[r.subject]}", r.teacher, r.lessons,
                        min(r.lessons, draft.days), r.students, room_kind=r.room_type)
        courses.append(course)
        for g in r.groups:
            curricula.setdefault(g, []).append(course.id)
        unavailable += [(course.id, d, s) for d, s in sorted(off.get(r.teacher, ()))]
    inst = Instance("My timetable", draft.days, draft.slots, courses, _rooms(draft), curricula, unavailable)
    inst.lunch_after = draft.lunch_after if draft.lunch_after < draft.slots else 0
    inst.hard_subjects = {r.subject for r in rows if r.hard}
    return inst


def _write(book: Workbook, title: str, rows: list[list]) -> None:
    sheet = book.create_sheet(title)
    for i, row in enumerate(rows, 1):
        for j, value in enumerate(row, 1):
            cell = sheet.cell(i, j, value)
            if isinstance(value, str):
                cell.data_type = "s"  # a name such as "=1+1" stays text, never a formula
                if "\n" in value:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
    for column in sheet.columns:
        width = max(len(line) for c in column for line in str(c.value or "").split("\n"))
        sheet.column_dimensions[column[0].column_letter].width = min(40, width + 3)


def _bytes(book: Workbook) -> bytes:
    del book[book.sheetnames[0]]  # the empty sheet that every new workbook has
    file = io.BytesIO()
    book.save(file)
    return file.getvalue()


def to_excel(draft: Draft) -> bytes:
    book = Workbook()
    lessons = [[None if not isinstance(v, (list, str)) and pd.isna(v) else v for v in row]
               for row in draft.lessons[LESSONS].astype(object).to_numpy().tolist()]
    _write(book, "Lessons", [LESSONS, *lessons])
    teachers = [[text(t), *(", ".join(v) if isinstance(v, (list, tuple)) else text(v) for v in off)]
                for t, *off in draft.teachers[TEACHERS].itertuples(index=False)]
    _write(book, "Teachers", [TEACHERS, *teachers])
    _write(book, "Rooms", [ROOMS, *[[text(n), number(s), text(t)]
                                    for n, s, t in draft.rooms[ROOMS].itertuples(index=False) if text(n)]])
    _write(book, "Week", [["Setting", "Value"], ["Days", draft.days], ["Lessons a day", draft.slots],
                          ["First lesson", draft.first_lesson], ["Minutes", draft.minutes],
                          ["Break", draft.pause], ["Lunch after slot", draft.lunch_after],
                          ["Lunch minutes", draft.lunch_minutes]])
    return _bytes(book)


def from_excel(file) -> Draft:
    """Reads a workbook such as `to_excel` writes. Only the Lessons sheet is required."""
    try:
        sheets = pd.read_excel(file, sheet_name=None, engine="openpyxl", nrows=MAX_ROWS + 1)
    except Exception as error:  # openpyxl raises many kinds for a broken file
        raise ValueError("This is not a readable Excel file.") from error
    if "Lessons" not in sheets:
        raise ValueError("The file has no sheet called Lessons.")
    lessons = sheets["Lessons"]
    if missing := [c for c in ("Subject", "Teacher", "Groups", "Lessons a week") if c not in lessons]:
        raise ValueError(f"The Lessons sheet has no column {missing[0]}.")
    draft = empty()
    lessons = pd.DataFrame({
        "Subject": lessons["Subject"].map(text), "Teacher": lessons["Teacher"].map(text),
        "Groups": lessons["Groups"].map(text), "Lessons a week": lessons["Lessons a week"].map(number),
        "Students": lessons["Students"].map(number) if "Students" in lessons else 25,
    })
    kinds = sheets["Lessons"]["Room type"].map(text) if "Room type" in sheets["Lessons"] else ""
    guessed = lessons["Subject"].map(sounds_hard)
    if "Hard" in sheets["Lessons"]:
        given = sheets["Lessons"]["Hard"].map(lambda v: text(v).lower())
        guessed = given.isin(["true", "yes", "1", "1.0"]) | (given == "") & guessed
    draft = replace(draft, lessons=lessons.assign(**{"Hard": guessed.astype(bool), "Room type": kinds}))
    if {"Room", "Seats"} <= set(sheets.get("Rooms", ())):
        rooms = sheets["Rooms"]
        draft.rooms = pd.DataFrame({"Room": rooms["Room"].map(text), "Seats": rooms["Seats"].map(number),
                                    "Type": rooms["Type"].map(text) if "Type" in rooms else ""})
    if "Teacher" in sheets.get("Teachers", ()):
        teachers = sheets["Teachers"].reindex(columns=TEACHERS)
        draft.teachers = pd.DataFrame({
            "Teacher": teachers["Teacher"].map(text),
            "Days off": [[d[:3].title() for d in names(text(v)) if d[:3].title() in DAY_NAMES]
                         for v in teachers["Days off"]],
            "Hours off": teachers["Hours off"].map(hours),
        })
    if {"Setting", "Value"} <= set(sheets.get("Week", ())):
        week = dict(zip(sheets["Week"]["Setting"], sheets["Week"]["Value"]))
        limits = {"Days": ("days", 1, 6), "Lessons a day": ("slots", 2, 10),
                  "Minutes": ("minutes", 20, 180), "Break": ("pause", 0, 60),
                  "Lunch after slot": ("lunch_after", 0, 10), "Lunch minutes": ("lunch_minutes", 10, 180)}
        for name, (attribute, low, high) in limits.items():
            if name in week:
                setattr(draft, attribute, min(high, max(low, number(week[name]))))
        if found := re.match(r"([01]?\d|2[0-3]):([0-5]\d)", str(week.get("First lesson", ""))):
            draft.first_lesson = f"{int(found[1]):02}:{found[2]}"
    return draft


@dataclass
class View:
    """The weeks of one kind, such as all teachers: name -> [(course, day, slot, length, title, detail, hard)]."""

    kind: str
    weeks: dict[str, list[tuple]] = field(default_factory=dict)


def views(placements, inst: Instance, hard: set[str], readable) -> list[View]:
    """The same timetable as seen by groups, teachers and rooms."""
    course = {c.id: c for c in inst.courses}
    groups: dict[str, list[str]] = {}
    for g, members in inst.curricula.items():
        for c in members:
            groups.setdefault(c, []).append(g)
    by_group = View("Group", {g: [] for g in inst.curricula})
    by_teacher, by_room = View("Teacher"), View("Room")
    for p in placements:
        c = course[p.course]
        mine = ", ".join(groups.get(c.id, []))

        def lesson(*detail):
            return c.id, p.day, p.slot, c.length, readable(subject(c.id)), " · ".join(d for d in detail if d), c.id in hard

        for g in groups.get(c.id, []):
            by_group.weeks[g].append(lesson(c.teacher, p.room))
        for t in (c.teacher, *c.co_teachers):
            by_teacher.weeks.setdefault(t, []).append(lesson(mine, p.room))
        for r in filter(None, p.room.split(" + ")):
            by_room.weeks.setdefault(r, []).append(lesson(mine, c.teacher))
    for view in (by_teacher, by_room):
        view.weeks = dict(sorted(view.weeks.items()))
    return [by_group, by_teacher, by_room]


def lunch_time(times: list[str], lunch_after: int) -> str:
    """From the end of the slot before lunch to the start of the next one, or "" without lunch."""
    if not 0 < lunch_after < len(times):
        return ""
    return f"{times[lunch_after - 1].split('-')[1]}-{times[lunch_after].split('-')[0]}"


def timetable_excel(all_views: list[View], days: int, times: list[str], lunch_after: int = 0) -> bytes:
    """A workbook to print or send: one sheet per kind, with one week under the other."""
    book = Workbook()
    for view in all_views:
        rows = []
        for name, lessons in view.weeks.items():
            week = [[f"Slot {i}\n{t}"] + [""] * days for i, t in enumerate(times, 1)]
            for _, day, slot, length, title, detail, _ in lessons:
                for s in range(slot, slot + length):
                    entry = f"{title}\n{detail}"
                    week[s][day + 1] = "\n".join(filter(None, [week[s][day + 1], entry]))
            if lunch := lunch_time(times, lunch_after):
                week.insert(lunch_after, [f"Lunch\n{lunch}"])
            rows += [[f"{view.kind} {name}"], ["", *DAY_NAMES[:days]], *week, []]
        _write(book, f"{view.kind}s", rows)
    return _bytes(book)
