"""Keeps the best clash-free plans that are really different from each other."""

import numpy as np

from .scoring import Score, Scorer


def difference(a: np.ndarray, b: np.ndarray) -> float:
    """Share of lectures that sit in a different period."""
    return float((a & ~b).sum() / a.sum())


class Archive:
    def __init__(self, scorer: Scorer, size: int = 12, min_difference: float = 0.15):
        self.scorer, self.size, self.min_difference = scorer, size, min_difference
        self.items: list[tuple[float, Score, np.ndarray]] = []

    def add(self, plan: np.ndarray, score: Score) -> None:
        if not score.feasible:
            return
        cost = self.scorer.cost(score)
        if len(self.items) == self.size and cost >= self.items[-1][0]:
            return
        similar = [i for i in self.items if difference(plan, i[2]) < self.min_difference]
        if any(i[0] <= cost for i in similar):
            return
        self.items = [i for i in self.items if not any(i is s for s in similar)]
        self.items.append((cost, score, plan.copy()))
        self.items.sort(key=lambda i: i[0])
        del self.items[self.size :]
