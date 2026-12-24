"""Fast scoring shared by both solvers.

A plan is a course x period table of True/False. The students of one curriculum
see one day as a pattern of busy slots, for example 011010. There are only
2^slots patterns, so the stress of every pattern is worked out once by the
Bayesian network and then looked up.
"""

from dataclasses import dataclass

import numpy as np

from .instance import Instance

CLASH = 1_000_000.0  # one broken hard rule outweighs any amount of comfort
STRESS = 1000.0  # weight of the mean stress score, which lies between 0 and 1


def isolated_lectures(slots: int) -> np.ndarray:
    """For each day pattern, how many lectures have no neighbour."""
    masks = np.arange(1 << slots)
    alone = masks & ~(masks << 1) & ~(masks >> 1)
    return np.bitwise_count(alone).astype(float)


@dataclass
class Score:
    clashes: int
    stress: float  # mean over all curricula and days, between 0 and 1
    comfort: float  # ITC soft penalties except room stability

    @property
    def feasible(self) -> bool:
        return self.clashes == 0


class Scorer:
    def __init__(self, inst: Instance, stress_table: np.ndarray, stress_weight: float = STRESS):
        if len(stress_table) != 1 << inst.slots:
            raise ValueError("Stress table does not match the number of slots per day")
        self.inst = inst
        self.stress_table = np.asarray(stress_table, dtype=float)
        self.stress_weight = stress_weight
        self.groups = len(inst.curricula)
        self.isolated = isolated_lectures(inst.slots)
        # Cost of one curriculum having one day pattern, in objective units.
        self.pattern_cost = (
            stress_weight * self.stress_table / (self.groups * inst.days) + 2 * self.isolated
        )
        self.curricula_of = [np.flatnonzero(inst.membership[:, c]) for c in range(len(inst.courses))]
        self.lectures = np.array([c.lectures for c in inst.courses])
        self.min_days = np.array([c.min_days for c in inst.courses])
        # float32 because NumPy multiplies float tables much faster than integer ones.
        self.bits = (1 << np.arange(inst.slots)).astype(np.float32)
        self.members = inst.membership.astype(np.float32)
        self.clash = inst.clash.astype(np.float32)

    # -- pieces used by both solvers -----------------------------------------

    def patterns(self, plan: np.ndarray, curricula=slice(None)) -> np.ndarray:
        """curriculum x day table of busy-slot patterns."""
        busy = (self.members[curricula] @ plan.astype(np.float32)) > 0
        slots = busy.reshape(-1, self.inst.days, self.inst.slots).astype(np.float32)
        return (slots @ self.bits).astype(np.int64)

    def clash_counts(self, plan: np.ndarray, c: int) -> np.ndarray:
        """For each period, how many hard rules course c would break there."""
        others = plan[self.inst.clash[c]].sum(axis=0)
        in_use = plan.sum(axis=0) - plan[c]
        return others + self.inst.blocked[c] + (in_use >= len(self.inst.rooms))

    def clashing_courses(self, plan: np.ndarray) -> np.ndarray:
        """Courses with at least one lecture that breaks a hard rule."""
        bad = (self.clash @ plan.astype(np.float32)) > 0
        bad |= self.inst.blocked
        bad |= plan.sum(axis=0) > len(self.inst.rooms)
        return np.flatnonzero((bad & plan).any(axis=1))

    def unseated(self, plan: np.ndarray) -> np.ndarray:
        """Students without a seat in each period, with the best use of rooms."""
        sizes = np.sort(plan * self.inst.sizes[:, None], axis=0)[::-1]
        rooms = len(self.inst.rooms)
        return np.maximum(sizes[:rooms] - self.inst.capacities[: len(sizes), None], 0).sum(axis=0)

    # -- the whole objective --------------------------------------------------

    def score(self, plan: np.ndarray) -> Score:
        inst = self.inst
        shared = self.clash @ plan.astype(np.float32)
        clashes = int((shared * plan).sum()) // 2
        clashes += (plan & inst.blocked).sum()
        clashes += np.maximum(plan.sum(axis=0) - len(inst.rooms), 0).sum()
        clashes += np.abs(plan.sum(axis=1) - self.lectures).sum()

        patterns = self.patterns(plan)
        days_used = plan.reshape(len(plan), inst.days, inst.slots).any(axis=2).sum(axis=1)
        comfort = (
            2 * self.isolated[patterns].sum()
            + self.unseated(plan).sum()
            + 5 * np.maximum(self.min_days - days_used, 0).sum()
        )
        return Score(int(clashes), float(self.stress_table[patterns].mean()), float(comfort))

    def cost(self, score: Score) -> float:
        return CLASH * score.clashes + self.stress_weight * score.stress + score.comfort
