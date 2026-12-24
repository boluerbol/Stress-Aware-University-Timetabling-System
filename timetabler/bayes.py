"""A small Bayesian network with exact inference and learning from counts.

Every node has a table P(node | parents). The probability of a full set of
values is the product of one entry per node, and any question is answered by
summing that product over the values we do not know.
"""

from dataclasses import dataclass
from itertools import product

import numpy as np


@dataclass
class Node:
    name: str
    states: list[str]
    parents: list[str]
    table: np.ndarray  # one axis per parent, last axis is the node itself


class BayesianNetwork:
    def __init__(self, nodes: list[Node]):
        """Nodes must be listed with parents before children."""
        self.nodes = {}
        for node in nodes:
            shape = tuple(len(self.nodes[p].states) for p in node.parents) + (len(node.states),)
            if node.table.shape != shape:
                raise ValueError(f"{node.name}: table is {node.table.shape}, expected {shape}")
            if (node.table < 0).any() or not np.allclose(node.table.sum(axis=-1), 1):
                raise ValueError(f"{node.name}: every row must be a probability distribution")
            self.nodes[node.name] = node

    def query(self, target: str, evidence: dict[str, str]) -> dict[str, float]:
        """P(target | evidence), by summing over all unknown nodes."""
        fixed = {k: self.nodes[k].states.index(v) for k, v in evidence.items()}
        choices = [
            [fixed[n]] if n in fixed else range(len(node.states))
            for n, node in self.nodes.items()
        ]
        totals = np.zeros(len(self.nodes[target].states))
        for values in product(*choices):
            chosen = dict(zip(self.nodes, values))
            p = 1.0
            for name, node in self.nodes.items():
                p *= node.table[tuple(chosen[q] for q in node.parents) + (chosen[name],)]
            totals[chosen[target]] += p
        if totals.sum() == 0:
            raise ValueError(f"The evidence {evidence} is impossible in this network")
        return dict(zip(self.nodes[target].states, (totals / totals.sum()).tolist()))

    def learn(self, name: str, rows: list[dict[str, str]], prior_weight: float) -> None:
        """Update one table from observed rows.

        The current table counts as `prior_weight` imaginary students per row,
        so a few answers move it a little and many answers take over.
        """
        if prior_weight <= 0:
            raise ValueError("prior_weight must be positive")
        node = self.nodes[name]
        counts = node.table * prior_weight
        for row in rows:
            index = tuple(self.nodes[p].states.index(row[p]) for p in node.parents)
            counts[index + (node.states.index(row[name]),)] += 1
        node.table = counts / counts.sum(axis=-1, keepdims=True)
