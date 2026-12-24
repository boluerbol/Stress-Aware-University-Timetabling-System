"""The stress model: from the shape of a student's day to predicted stress.

    FirstClass ------------> Sleep ----\\
                                        >---> Stress
    ClassHours, IdleHours -> Workload -/

Each number below is marked SOURCED (published study) or ASSUMED (our
judgement). docs/DESIGN.md explains them, and `learn_from_survey` replaces
them gradually when real answers are available.
"""

import csv
from dataclasses import dataclass, replace
from math import erf, sqrt

import numpy as np

from .bayes import BayesianNetwork, Node

FIRST_CLASS = ["none", "08", "09", "10", "11", "12+"]
CLASS_HOURS = ["0", "1-2", "3-4", "5-6", "7+"]
IDLE_HOURS = ["0", "1-2", "3+"]
SLEEP = ["short", "enough"]
WORKLOAD = ["light", "medium", "heavy"]
STRESS = ["low", "moderate", "high"]


@dataclass(frozen=True)
class Assumptions:
    # SOURCED: hours of sleep lost compared with a day without classes, by hour
    # of the first class. Yeo et al. 2023, Nature Human Behaviour, 181 students.
    sleep_loss: tuple = (0.0, 1.16, 0.78, 0.65, 0.40, 0.23)
    # SOURCED: sleep of 940 students outside exam time (mean, spread).
    # https://pmc.ncbi.nlm.nih.gov/articles/PMC10487416/
    sleep_mean: float = 7.4
    sleep_sd: float = 1.3
    # ASSUMED: a night below this many hours behaves like "poor sleep" below.
    short_sleep: float = 6.0
    # SOURCED: Perceived Stress Scale (0-40) of poor and good sleepers, mean and
    # spread, 1,684 students. https://pmc.ncbi.nlm.nih.gov/articles/PMC9915447
    stress_poor_sleep: tuple = (24.38, 6.23)
    stress_good_sleep: tuple = (17.57, 6.72)
    # ASSUMED: points a light or heavy day takes off or adds on that scale.
    workload_shift: float = 3.0
    # ASSUMED: P(light, medium, heavy) for each number of class hours.
    workload: tuple = (
        (0.95, 0.05, 0.00),
        (0.75, 0.20, 0.05),
        (0.35, 0.50, 0.15),
        (0.10, 0.45, 0.45),
        (0.02, 0.23, 0.75),
    )
    # ASSUMED: share of students pushed one workload level up by idle hours.
    idle_push: tuple = (0.0, 0.10, 0.25)


def _below(x: float, mean: float, sd: float) -> float:
    """Probability that a normally distributed value is below x."""
    return 0.5 * (1 + erf((x - mean) / (sd * sqrt(2))))


def build_network(a: Assumptions = Assumptions()) -> BayesianNetwork:
    def uniform(states):
        # These three are always known from the timetable, so the prior is unused.
        return np.full(len(states), 1 / len(states))

    sleep = []
    for loss in a.sleep_loss:
        p = _below(a.short_sleep, a.sleep_mean - loss, a.sleep_sd)
        sleep.append([p, 1 - p])

    workload = []
    for light, medium, heavy in a.workload:
        workload.append(
            [
                [light * (1 - k), medium * (1 - k) + light * k, heavy + medium * k]
                for k in a.idle_push
            ]
        )

    # Usual bands of the scale: 0-13 low, 14-26 moderate, 27-40 high.
    stress = []
    for mean, sd in (a.stress_poor_sleep, a.stress_good_sleep):
        rows = []
        for shift in (-a.workload_shift, 0.0, a.workload_shift):
            low, not_high = _below(13.5, mean + shift, sd), _below(26.5, mean + shift, sd)
            rows.append([low, not_high - low, 1 - not_high])
        stress.append(rows)

    return BayesianNetwork(
        [
            Node("FirstClass", FIRST_CLASS, [], uniform(FIRST_CLASS)),
            Node("ClassHours", CLASS_HOURS, [], uniform(CLASS_HOURS)),
            Node("IdleHours", IDLE_HOURS, [], uniform(IDLE_HOURS)),
            Node("Sleep", SLEEP, ["FirstClass"], np.array(sleep)),
            Node("Workload", WORKLOAD, ["ClassHours", "IdleHours"], np.array(workload)),
            Node("Stress", STRESS, ["Sleep", "Workload"], np.array(stress)),
        ]
    )


@dataclass(frozen=True)
class DayClock:
    """Clock times of the slots. ITC-2007 files do not say when a slot starts."""

    first_start: float = 8.0
    slot_hours: float = 1.0


def default_clock(slots: int) -> DayClock:
    """ASSUMED: the day starts at 08:00, with 2-hour slots if there are few."""
    return DayClock(slot_hours=2.0 if slots <= 6 else 1.0)


def class_hours_state(hours: float) -> str:
    if hours <= 0:
        return "0"
    return CLASS_HOURS[1 + sum(hours > limit for limit in (2, 4, 6))]


def idle_hours_state(hours: float) -> str:
    return "0" if hours < 1 else "1-2" if hours < 3 else "3+"


def first_class_state(start: float | None) -> str:
    if start is None:
        return "none"
    return FIRST_CLASS[min(max(int(start) - 7, 1), 5)]


def describe_day(pattern: int, slots: int, clock: DayClock) -> dict[str, str]:
    """Turn a pattern of busy slots into the three facts the network needs."""
    busy = [s for s in range(slots) if pattern >> s & 1]
    start = clock.first_start + busy[0] * clock.slot_hours if busy else None
    idle = (busy[-1] - busy[0] + 1 - len(busy)) * clock.slot_hours if busy else 0
    return {
        "FirstClass": first_class_state(start),
        "ClassHours": class_hours_state(len(busy) * clock.slot_hours),
        "IdleHours": idle_hours_state(idle),
    }


def stress_score(p: dict[str, float]) -> float:
    """One number from 0 (everyone low) to 1 (everyone high)."""
    return p["high"] + 0.5 * p["moderate"]


def stress_table(net: BayesianNetwork, slots: int, clock: DayClock) -> np.ndarray:
    """Stress score of every possible day pattern."""
    known: dict[tuple, float] = {}
    table = np.empty(1 << slots)
    for pattern in range(1 << slots):
        facts = describe_day(pattern, slots, clock)
        key = tuple(facts.values())
        if key not in known:
            known[key] = stress_score(net.query("Stress", facts))
        table[pattern] = known[key]
    return table


SURVEY_COLUMNS = ["first_class", "class_hours", "idle_hours", "sleep_hours", "workload", "pss"]


def learn_from_survey(net: BayesianNetwork, path, prior_weight: float = 20.0) -> int:
    """Train the three stress tables on a survey CSV. Returns the rows used.

    Columns: first_class (hour such as 8 or 10.5, empty for no classes),
    class_hours, idle_hours, sleep_hours, workload (light, medium or heavy),
    pss (Perceived Stress Scale total, 0-40).
    """
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as file:
        for line, r in enumerate(csv.DictReader(file), start=2):
            try:
                pss, workload = float(r["pss"]), r["workload"].strip().lower()
                if not 0 <= pss <= 40 or workload not in WORKLOAD:
                    raise ValueError("pss must be 0-40 and workload light, medium or heavy")
                start = float(r["first_class"]) if r["first_class"].strip() else None
                rows.append(
                    {
                        "FirstClass": first_class_state(start),
                        "ClassHours": class_hours_state(float(r["class_hours"])),
                        "IdleHours": idle_hours_state(float(r["idle_hours"])),
                        "Sleep": "short"
                        if float(r["sleep_hours"]) < Assumptions.short_sleep
                        else "enough",
                        "Workload": workload,
                        "Stress": "low" if pss <= 13 else "moderate" if pss <= 26 else "high",
                    }
                )
            except (KeyError, ValueError, AttributeError) as error:
                raise ValueError(f"{path}, line {line}: {error!r}") from error
    for name in ("Sleep", "Workload", "Stress"):
        net.learn(name, rows, prior_weight)
    return len(rows)


def variations() -> dict[str, Assumptions]:
    """Other reasonable choices for the ASSUMED numbers, to test how much they matter."""
    base = Assumptions()
    return {
        "workload has no effect": replace(base, workload_shift=0.0),
        "workload effect doubled": replace(base, workload_shift=6.0),
        "idle hours do not matter": replace(base, idle_push=(0.0, 0.0, 0.0)),
        "idle hours matter twice as much": replace(base, idle_push=(0.0, 0.2, 0.5)),
        "short sleep means under 5 h": replace(base, short_sleep=5.0),
        "short sleep means under 7 h": replace(base, short_sleep=7.0),
    }
