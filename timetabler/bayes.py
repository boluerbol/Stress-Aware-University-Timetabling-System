"""A Bayesian network written by hand: variable elimination and learning.

Every node has a table P(node | parents). The probability of a full set of
values is the product of one entry per node.
"""

from collections import Counter
from dataclasses import dataclass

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
        """P(target | evidence) by variable elimination.

        1. Cut every table down to the rows that agree with the evidence.
        2. For each unknown node in turn, multiply only the tables that mention
           it, then sum the node out.
        3. Multiply what is left and rescale to a total of 1.
        """
        factors = []
        for name, node in self.nodes.items():
            variables, table = [], node.table
            for variable in [*node.parents, name]:
                if variable in evidence:
                    state = self.nodes[variable].states.index(evidence[variable])
                    table = np.take(table, state, axis=len(variables))
                else:
                    variables.append(variable)
            factors.append((variables, table))

        for hidden in self.nodes:
            if hidden == target or hidden in evidence:
                continue
            related = [f for f in factors if hidden in f[0]]
            factors = [f for f in factors if hidden not in f[0]]
            variables, table = self._multiply(related)
            axis = variables.index(hidden)
            factors.append((variables[:axis] + variables[axis + 1 :], table.sum(axis=axis)))

        _, table = self._multiply(factors, [] if target in evidence else [target])
        states = self.nodes[target].states
        if target in evidence:
            return {s: float(s == evidence[target]) for s in states}
        if table.sum() == 0:
            raise ValueError(f"The evidence {evidence} is impossible in this network")
        return dict(zip(states, (table / table.sum()).tolist()))

    @staticmethod
    def _multiply(factors, variables=()):
        """Multiply tables after lining up their axes."""
        variables = list(variables)
        for names, _ in factors:
            variables += [v for v in names if v not in variables]
        result = np.ones(1)
        for names, table in factors:
            order = sorted(range(len(names)), key=lambda a: variables.index(names[a]))
            sizes = dict(zip(names, table.shape))
            result = result * table.transpose(order).reshape([sizes.get(v, 1) for v in variables])
        return variables, result

    def learn(self, rows: list[dict[str, str]], names: list[str], strength: float = 1.0,
              rounds: int = 50) -> None:
        """Learn the tables of `names` by counting, with Laplace smoothing.

        `strength` is the number of imaginary observations added to every cell,
        so that a case nobody reported does not get probability 0.

        A row may leave a node out, as with the hidden overload node. It then
        counts partly for each possible state, in the proportions the current
        network gives. Counting again with the improved tables is repeated
        `rounds` times. This is the expectation-maximisation (EM) method.
        """
        if strength <= 0:
            raise ValueError("strength must be positive")
        hidden = {n for row in rows for n in self.nodes if n not in row}
        if len(hidden) > 1:
            raise ValueError(f"Only one node may be missing from the rows, not {sorted(hidden)}")
        # Identical rows are counted once and multiplied.
        groups = Counter(tuple(sorted(row.items())) for row in rows)
        for _ in range(rounds if hidden else 1):
            counts = {n: np.full_like(self.nodes[n].table, strength) for n in names}
            for items, times in groups.items():
                row = dict(items)
                missing = next((n for n in self.nodes if n not in row), None)
                cases = [(row, 1.0)]
                if missing:
                    cases = [(row | {missing: s}, p) for s, p in self.query(missing, row).items()]
                for case, weight in cases:
                    for n in names:
                        node = self.nodes[n]
                        cell = tuple(
                            self.nodes[v].states.index(case[v]) for v in [*node.parents, n]
                        )
                        counts[n][cell] += times * weight
            for n in names:
                self.nodes[n].table = counts[n] / counts[n].sum(axis=-1, keepdims=True)
