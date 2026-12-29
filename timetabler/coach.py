"""The coach: explains a week with the Bayesian network and looks for better moves.

It uses no outside service. The explanation asks the network "what if this were
different?", and the moves are tried out with the same scores as the solvers.
"""

from dataclasses import dataclass

import numpy as np

from .scoring import Scorer
from .stress import FEATURES, WeekModel

# What a feature is called, and what to do about it.
ADVICE = {
    "LongestDay": ("a long day", "Move a lesson from the longest day to a shorter one."),
    "IdleGaps": ("waiting between lessons", "Close the free places in the middle of a day."),
    "EdgeLectures": ("very early or late lessons", "Use the middle of the day more."),
    "CampusDays": ("too many days on campus", "Try to free one whole day."),
    "HardPairs": ("hard lessons in a row", "Put an easier lesson or a break between two hard ones."),
    "BiggestGap": ("one big gap", "Bring the lessons around the longest wait together."),
    "HardDay": ("many hard lessons on one day", "Spread the hard subjects over the week."),
    "LongestRun": ("no break for hours", "Leave one place free after three lessons."),
    "LateHard": ("hard lessons late in the day", "Teach hard subjects in the morning."),
    "LonelyDays": ("days with a single lesson", "Join that lesson to another day."),
}


@dataclass
class Cause:
    feature: str
    name: str
    advice: str
    value: int
    points: float  # how much calmer (0 to 100) this group would be without it


@dataclass
class Move:
    course: int
    old: int
    new: int
    stress: float  # of the whole timetable afterwards


def causes(model: WeekModel, busy: np.ndarray, hard: np.ndarray) -> list[Cause]:
    """Why one group's week scores as it does, biggest reason first."""
    values = [int(v) for v in model.features(busy, hard)]
    states = [int(np.searchsorted(limit, v, side="right")) for limit, v in zip(model.limits, values)]
    now = calm(model, model.table[tuple(states)])
    found = []
    for i, feature in enumerate(FEATURES):
        without = calm(model, model.table[(*states[:i], 0, *states[i + 1 :])])
        if without - now > 1e-9:
            found.append(Cause(feature, *ADVICE[feature], values[i], without - now))
    return sorted(found, key=lambda c: -c.points)


def calm(model: WeekModel, stress: float) -> float:
    """0 for the worst week the model knows, 100 for the best."""
    low, high = model.table.min(), model.table.max()
    return 100 * float(np.clip((high - stress) / (high - low), 0, 1)) if high > low else 100.0


def destinations(scorer: Scorer, plan: np.ndarray, course: int, old: int) -> dict[int, float]:
    """Every period this lesson could move to without a clash -> stress of the timetable then."""
    without = plan.copy()
    without[course, old] = False
    result = {}
    for new in np.flatnonzero(scorer.placement_costs(without, course) < 1e6):
        if new != old:
            moved = without.copy()
            moved[course, new] = True
            score = scorer.score(moved)
            if score.violations == 0:
                result[int(new)] = score.stress
    return result


def move(plan: np.ndarray, course: int, old: int, new: int) -> np.ndarray:
    moved = plan.copy()
    moved[course, old], moved[course, new] = False, True
    return moved


def best_move(scorer: Scorer, plan: np.ndarray, tries: int = 40) -> Move | None:
    """The single move that lowers stress the most, or None if no move does.

    A move must not make days end later or gaps longer, if the person asked for that.

    A quick estimate ranks all moves of all lessons, then the most promising
    ones get the full score.
    """
    estimates = []
    for c, old in np.argwhere(plan):
        without = plan.copy()
        without[c, old] = False
        costs = scorer.placement_costs(without, c)
        gains = costs[old] - costs
        for new in np.argsort(-gains)[:3]:
            if new != old and costs[new] < 1e6:
                estimates.append((float(gains[new]), int(c), int(old), int(new)))
    best, start = None, scorer.score(plan)
    now = start.stress
    for _, c, old, new in sorted(estimates, reverse=True)[:tries]:
        score = scorer.score(move(plan, c, old, new))
        if score.comfort > start.comfort + 1e-9:
            continue
        if score.violations == 0 and score.stress < (best.stress if best else now) - 1e-6:
            best = Move(c, old, new, score.stress)
    return best
