"""The stress model: from the features of a student's week to predicted stress.

    LongestDay ----\\
    IdleGaps -------\\
    EdgeLectures -----> Overload (hidden) --> Stress (low, moderate, high)
    CampusDays -----/
    HardPairs -----/

Each number below is marked SOURCED (published study) or ASSUMED (our
judgement). docs/DESIGN.md explains them. `learn` in bayes.py replaces them
when real answers are available.
"""

from dataclasses import dataclass, replace
from itertools import product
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
}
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
    hard_pairs: tuple = (0.10, 0.25)
    # SOURCED: Perceived Stress Scale (0-40) of good and poor sleepers, mean and
    # spread, 1,684 students (PMC9915447). ASSUMED: an overloaded week feels
    # like the week of a poor sleeper.
    scale_normal: tuple = (17.57, 6.72)
    scale_overload: tuple = (24.38, 6.23)

    def causes(self) -> list[tuple]:
        """Extra chance of overload per feature, in the order of FEATURES."""
        return [
            (0.0, *values)
            for values in (
                self.longest_day,
                self.idle_gaps,
                self.edge_lectures,
                self.campus_days,
                self.hard_pairs,
            )
        ]


def build_network(params: Parameters = Parameters()) -> BayesianNetwork:
    """Overload uses the "noisy-OR" rule: each bad feature is a separate chance
    of overload, and the student stays fine only if every one of them fails.
    It needs 11 numbers instead of one for each of the 243 combinations.
    """
    causes = params.causes()
    overload = np.empty((3,) * len(causes) + (2,))
    for states in product(range(3), repeat=len(causes)):
        fine = 1 - params.leak
        for cause, state in zip(causes, states):
            fine *= 1 - cause[state]
        overload[states] = fine, 1 - fine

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


def hard_courses(inst: Instance) -> np.ndarray:
    """ASSUMED: a course with 5 or more lectures a week counts as hard.

    ITC-2007 has no difficulty ratings. Teaching hours are only a stand-in.
    """
    return np.array([c.lectures * c.length >= 5 * inst.periods_per_lecture for c in inst.courses])


class WeekModel:
    """Predicts stress for many weeks at once.

    The limits of the features count lectures. Where a lecture takes several short
    periods, `periods_per_lecture` converts, and half a lecture is rounded up.

    A day is a pattern of busy slots, stored as the bits of a number. Everything
    needed about a pattern is worked out once, and the network is asked once for
    each of the 243 combinations of features.
    """

    def __init__(self, net: BayesianNetwork, slots: int, periods_per_lecture: int = 1):
        self.unit = periods_per_lecture
        patterns = np.arange(1 << slots)
        bits = (patterns[:, None] >> np.arange(slots)) & 1
        self.lectures = bits.sum(axis=1)
        first = bits.argmax(axis=1)
        last = slots - 1 - bits[:, ::-1].argmax(axis=1)
        self.gaps = np.where(self.lectures > 0, last - first + 1 - self.lectures, 0)
        self.edges = bits[:, 0] + bits[:, -1]
        # Neighbouring lectures: every unbroken run of n lectures holds n - 1 pairs.
        runs = np.bitwise_count(patterns & ~(patterns >> 1)).astype(int)
        self.pairs = np.maximum(self.in_lectures(self.lectures) - runs, 0)
        self.limits = [np.array(limits[1:]) for _, limits in FEATURES.values()]

        self.table = np.empty((3,) * len(FEATURES))
        for states in product(range(3), repeat=len(FEATURES)):
            evidence = {f: FEATURES[f][0][s] for f, s in zip(FEATURES, states)}
            self.table[states] = stress_score(net.query("Stress", evidence))

    def in_lectures(self, periods: np.ndarray) -> np.ndarray:
        return (2 * periods + self.unit) // (2 * self.unit)

    def features(self, busy: np.ndarray, hard: np.ndarray) -> list[np.ndarray]:
        """The five features. Both inputs hold one day pattern per last axis."""
        return [
            self.in_lectures(self.lectures[busy].max(axis=-1)),
            self.in_lectures(self.gaps[busy].sum(axis=-1)),
            self.edges[busy].sum(axis=-1),
            (busy > 0).sum(axis=-1),
            self.pairs[hard].sum(axis=-1),
        ]

    def stress(self, busy: np.ndarray, hard: np.ndarray) -> np.ndarray:
        values = self.features(busy, hard)
        states = tuple(np.searchsorted(l, v, side="right") for l, v in zip(self.limits, values))
        return self.table[states]


def reasons(values: list[int]) -> list[str]:
    """In words, the features that raise the stress score, given their values."""
    texts = [
        "lectures on the longest day ({})",
        "idle slots between classes ({})",
        "lectures in the first or last slot ({})",
        "days with classes ({})",
        "hard lectures back to back ({})",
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
            for n in ("longest_day", "idle_gaps", "campus_days", "hard_pairs")
        }

    return {
        "assumed effects halved": replace(base, **scaled(0.5)),
        "assumed effects doubled": replace(base, **scaled(2.0)),
        "long days do not matter": replace(base, longest_day=(0.0, 0.0)),
        "idle gaps do not matter": replace(base, idle_gaps=(0.0, 0.0)),
        "edge lectures do not matter": replace(base, edge_lectures=(0.0, 0.0)),
        "campus days do not matter": replace(base, campus_days=(0.0, 0.0)),
        "hard pairs do not matter": replace(base, hard_pairs=(0.0, 0.0)),
    }
