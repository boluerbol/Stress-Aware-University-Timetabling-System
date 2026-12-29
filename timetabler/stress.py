"""The stress model: from the features of a student's week to predicted stress.

    LongestDay ----\\
    IdleGaps -------\\
    EdgeLectures -----> Overload (hidden) --> Stress (low, moderate, high)
    CampusDays -----/
    HardPairs -----/
    BiggestGap ----/
    HardDay ------/
    LongestRun --/
    LateHard ---/
    LonelyDays -/

Each number below is marked SOURCED (published study) or ASSUMED (our
judgement). docs/DESIGN.md explains them. `learn` in bayes.py replaces them
when real answers are available.
"""

import re
from dataclasses import dataclass, replace
from math import erf, sqrt

import numpy as np

from .bayes import BayesianNetwork, Node
from .instance import Instance

# Feature -> (label of each state, smallest value of each state)
FEATURES = {
    "LongestDay": (["up to 3", "4", "5 or more"], [0, 4, 5]),
    "IdleGaps": (["none", "1-2", "3 or more"], [0, 1, 3]),
    "EdgeLectures": (["up to 2", "3-5", "6 or more"], [0, 3, 6]),
    "CampusDays": (["up to 3", "4", "5 or more"], [0, 4, 5]),
    "HardPairs": (["none", "1-2", "3 or more"], [0, 1, 3]),
    "BiggestGap": (["up to 1", "2", "3 or more"], [0, 2, 3]),
    "HardDay": (["up to 1", "2", "3 or more"], [0, 2, 3]),
    "LongestRun": (["up to 2", "3", "4 or more"], [0, 3, 4]),
    "LateHard": (["none", "1-2", "3 or more"], [0, 1, 3]),
    "LonelyDays": (["none", "1", "2 or more"], [0, 1, 2]),
}
# ASSUMED: subjects whose name contains one of these are hard. Mathematics,
# statistics and physics are the student's own examples, the rest is similar.
HARD_WORDS = (
    "math", "statistic", "physics", "algebra", "calculus", "geometry", "probability",
    "chemistry", "programming", "algorithm", "circuit", "mechanics",
)
OVERLOAD = ["no", "yes"]
STRESS = ["low", "moderate", "high"]


def _below(x: float, mean: float, sd: float) -> float:
    """Probability that a normally distributed value is below x."""
    return 0.5 * (1 + erf((x - mean) / (sd * sqrt(2))))


# SOURCED: sleep of 940 students outside exam time, mean 7.4 h, spread 1.3 h
# (PMC10487416), and 1.16 h less before an 08:00 class (Yeo et al. 2023,
# PMC10129866). ASSUMED: a night under 6 hours is a short night.
SHORT_NIGHT_NORMALLY = _below(6.0, 7.4, 1.3)  # 14%
SHORT_NIGHT_BEFORE_8AM = _below(6.0, 7.4 - 1.16, 1.3)  # 43%


@dataclass(frozen=True)
class Parameters:
    # Chance of overload in a week with no bad feature at all.
    # SOURCED under the ASSUMPTION that overload is as common as short nights.
    leak: float = SHORT_NIGHT_NORMALLY
    # Extra chance of overload caused by the middle and worst state of each
    # feature. EdgeLectures, worst state, is SOURCED: it is the extra share of
    # short nights before 08:00 classes. All the others are ASSUMED.
    longest_day: tuple = (0.15, 0.35)
    idle_gaps: tuple = (0.10, 0.30)
    edge_lectures: tuple = (
        0.5 * (SHORT_NIGHT_BEFORE_8AM - SHORT_NIGHT_NORMALLY) / (1 - SHORT_NIGHT_NORMALLY),
        (SHORT_NIGHT_BEFORE_8AM - SHORT_NIGHT_NORMALLY) / (1 - SHORT_NIGHT_NORMALLY),
    )
    campus_days: tuple = (0.05, 0.10)
    hard_pairs: tuple = (0.15, 0.35)
    biggest_gap: tuple = (0.10, 0.25)
    hard_day: tuple = (0.05, 0.15)
    longest_run: tuple = (0.05, 0.15)
    late_hard: tuple = (0.05, 0.15)
    lonely_days: tuple = (0.05, 0.10)
    # SOURCED: Perceived Stress Scale (0-40) of good and poor sleepers, mean and
    # spread, 1,684 students (PMC9915447). ASSUMED: an overloaded week feels
    # like the week of a poor sleeper.
    scale_normal: tuple = (17.57, 6.72)
    scale_overload: tuple = (24.38, 6.23)

    def causes(self) -> list[tuple]:
        """Extra chance of overload per feature, in the order of FEATURES."""
        return [(0.0, *getattr(self, name)) for name in PARAMETER_OF_FEATURE]


PARAMETER_OF_FEATURE = (
    "longest_day", "idle_gaps", "edge_lectures", "campus_days", "hard_pairs",
    "biggest_gap", "hard_day", "longest_run", "late_hard", "lonely_days",
)


def build_network(params: Parameters = Parameters()) -> BayesianNetwork:
    """Overload uses the "noisy-OR" rule: each bad feature is a separate chance
    of overload, and the student stays fine only if every one of them fails.
    It needs 21 numbers instead of one for each of the 59,049 combinations.
    """
    fine = np.array(1 - params.leak)
    for cause in params.causes():  # each step adds one axis, for the states of this cause
        fine = np.multiply.outer(fine, 1 - np.array(cause))
    overload = np.stack([fine, 1 - fine], axis=-1)

    # Usual bands of the scale: 0-13 low, 14-26 moderate, 27-40 high.
    stress = []
    for mean, sd in (params.scale_normal, params.scale_overload):
        low, not_high = _below(13.5, mean, sd), _below(26.5, mean, sd)
        stress.append([low, not_high - low, 1 - not_high])

    # The features are always read from the timetable, so their own tables are
    # never used in a prediction. Equal chances are as good as any.
    nodes = [Node(f, states, [], np.full(3, 1 / 3)) for f, (states, _) in FEATURES.items()]
    nodes.append(Node("Overload", OVERLOAD, list(FEATURES), overload))
    nodes.append(Node("Stress", STRESS, ["Overload"], np.array(stress)))
    return BayesianNetwork(nodes)


def stress_score(p: dict[str, float]) -> float:
    """One number from 0 (everyone low) to 1 (everyone high)."""
    return p["high"] + 0.5 * p["moderate"]


def subject(course_id: str) -> str:
    """Physics_2 is the second course of the subject Physics."""
    return re.sub(r"_\d+$", "", course_id)


def usual_hard_subjects(inst: Instance) -> set[str]:
    """ASSUMED: the subjects with a hard word in their name.

    ITC-2007 has only codes such as c0001 and no difficulty ratings. Where no
    name helps, 5 or more lectures a week is the stand-in for a hard course.
    """
    named = {subject(c.id) for c in inst.courses if any(w in c.id.lower() for w in HARD_WORDS)}
    return named or {
        subject(c.id) for c in inst.courses if c.lectures * c.length >= 5 * inst.periods_per_lecture
    }


def hard_courses(inst: Instance) -> np.ndarray:
    """course: True if hard. A person's own list goes before the usual one."""
    chosen = usual_hard_subjects(inst) if inst.hard_subjects is None else inst.hard_subjects
    return np.array([subject(c.id) in chosen for c in inst.courses])


class WeekModel:
    """Predicts stress for many weeks at once.

    The limits of the features count lectures. Where a lecture takes several short
    periods, `periods_per_lecture` converts, and half a lecture is rounded up.

    A day is a pattern of busy slots, stored as the bits of a number. Everything
    needed about a pattern is worked out once, and so is the score of each
    combination of features. All features are known, so that score is the stress of
    each overload state, weighted by how likely the state is.
    """

    def __init__(self, net: BayesianNetwork, slots: int, periods_per_lecture: int = 1, lunch_after: int = 0):
        """`lunch_after`: how many slots come before the lunch break, 0 if there is none."""
        self.unit = periods_per_lecture
        patterns = np.arange(1 << slots)
        bits = (patterns[:, None] >> np.arange(slots)) & 1
        self.lectures = bits.sum(axis=1)
        first = bits.argmax(axis=1)
        last = slots - 1 - bits[:, ::-1].argmax(axis=1)
        self.gaps = np.where(self.lectures > 0, last - first + 1 - self.lectures, 0)
        self.edges = bits[:, 0] + bits[:, -1]
        # Lunch is a real break, so teaching before and after it is not "in a row".
        morning = patterns & ((1 << lunch_after) - 1)
        halves = [morning, patterns - morning]
        # Neighbouring lectures: every unbroken run of n lectures holds n - 1 pairs.
        self.pairs = sum(
            np.maximum(self.in_lectures(np.bitwise_count(half).astype(int))
                       - np.bitwise_count(half & ~(half >> 1)).astype(int), 0)
            for half in halves)
        # Without its free ends, a day such as 0110010 is 11001: gaps are the runs of
        # zeros in it, and unbroken teaching is the runs of ones.
        days = [f"{p:b}".strip("0") for p in patterns]
        self.biggest_gap = np.array([max(map(len, d.split("1"))) for d in days])
        self.longest_run = np.max([[max(map(len, f"{p:b}".split("0"))) for p in half] for half in halves], axis=0)
        # Late is the last third of the day, rounded up: slots 4 and 5 of 5.
        self.late = bits[:, 2 * slots // 3 :].sum(axis=1)
        self.limits = [np.array(limits[1:]) for _, limits in FEATURES.values()]

        per_state = [stress_score(net.query("Stress", {"Overload": o})) for o in OVERLOAD]
        self.table = net.nodes["Overload"].table @ np.array(per_state)

    @classmethod
    def of(cls, inst: Instance, params: Parameters | None = None) -> "WeekModel":
        """The model for one problem."""
        net = build_network(params or Parameters())
        return cls(net, inst.slots, inst.periods_per_lecture, inst.lunch_after)

    def in_lectures(self, periods: np.ndarray) -> np.ndarray:
        return (2 * periods + self.unit) // (2 * self.unit)

    def features(self, busy: np.ndarray, hard: np.ndarray) -> list[np.ndarray]:
        """The ten features. Both inputs hold one day pattern per last axis."""
        return [
            self.in_lectures(self.lectures[busy].max(axis=-1)),
            self.in_lectures(self.gaps[busy].sum(axis=-1)),
            self.edges[busy].sum(axis=-1),
            (busy > 0).sum(axis=-1),
            self.pairs[hard].sum(axis=-1),
            self.in_lectures(self.biggest_gap[busy].max(axis=-1)),
            self.in_lectures(self.lectures[hard].max(axis=-1)),
            self.in_lectures(self.longest_run[busy].max(axis=-1)),
            self.in_lectures(self.late[hard].sum(axis=-1)),
            (self.in_lectures(self.lectures[busy]) == 1).sum(axis=-1),
        ]

    def stress(self, busy: np.ndarray, hard: np.ndarray) -> np.ndarray:
        values = self.features(busy, hard)
        states = tuple(np.searchsorted(l, v, side="right") for l, v in zip(self.limits, values))
        return self.table[states]


def with_strengths(strengths: dict[str, float]) -> Parameters:
    """The usual numbers with the effect of some features made weaker or stronger."""
    base, names = Parameters(), dict(zip(FEATURES, PARAMETER_OF_FEATURE))
    return replace(base, **{
        names[f]: tuple(min(0.9, factor * v) for v in getattr(base, names[f]))
        for f, factor in strengths.items()
    })


def reasons(values: list[int]) -> list[str]:
    """In words, the features that raise the stress score, given their values."""
    texts = [
        "lectures on the longest day ({})",
        "idle slots between classes ({})",
        "lectures in the first or last slot ({})",
        "days with classes ({})",
        "hard lectures back to back ({})",
        "the biggest gap in one day ({})",
        "hard lectures on one day ({})",
        "lectures in a row without a break ({})",
        "hard lectures late in the day ({})",
        "days with a single lecture ({})",
    ]
    return [
        text.format(value)
        for text, value, (_, limits) in zip(texts, values, FEATURES.values())
        if value >= limits[1]
    ]


def variations() -> dict[str, Parameters]:
    """Other reasonable choices for the ASSUMED numbers, to test how much they matter."""
    base = Parameters()

    def scaled(factor):
        return {
            n: tuple(min(0.9, factor * v) for v in getattr(base, n))
            for n in ("longest_day", "idle_gaps", "campus_days", "hard_pairs",
                      "biggest_gap", "hard_day", "longest_run", "late_hard", "lonely_days")
        }

    return {
        "assumed effects halved": replace(base, **scaled(0.5)),
        "assumed effects doubled": replace(base, **scaled(2.0)),
        "long days do not matter": replace(base, longest_day=(0.0, 0.0)),
        "idle gaps do not matter": replace(base, idle_gaps=(0.0, 0.0)),
        "edge lectures do not matter": replace(base, edge_lectures=(0.0, 0.0)),
        "campus days do not matter": replace(base, campus_days=(0.0, 0.0)),
        "hard pairs do not matter": replace(base, hard_pairs=(0.0, 0.0)),
        "biggest gap does not matter": replace(base, biggest_gap=(0.0, 0.0)),
        "hard days do not matter": replace(base, hard_day=(0.0, 0.0)),
        "breaks do not matter": replace(base, longest_run=(0.0, 0.0)),
        "late hard lectures do not matter": replace(base, late_hard=(0.0, 0.0)),
        "single lectures do not matter": replace(base, lonely_days=(0.0, 0.0)),
        "five features of the first version": replace(
            base, hard_pairs=(0.10, 0.25), biggest_gap=(0.0, 0.0), hard_day=(0.0, 0.0),
            longest_run=(0.0, 0.0), late_hard=(0.0, 0.0), lonely_days=(0.0, 0.0),
        ),
    }
