from itertools import product

import numpy as np
import pytest

from timetabler.bayes import BayesianNetwork, Node


def random_network(seed):
    """A diamond: A -> B, A -> C, (B, C) -> D -> E."""
    rng = np.random.default_rng(seed)

    def table(*shape):
        t = rng.random(shape)
        return t / t.sum(axis=-1, keepdims=True)

    two, three = ["0", "1"], ["0", "1", "2"]
    return BayesianNetwork(
        [
            Node("A", three, [], table(3)),
            Node("B", two, ["A"], table(3, 2)),
            Node("C", three, ["A"], table(3, 3)),
            Node("D", two, ["C", "B"], table(3, 2, 2)),
            Node("E", three, ["D"], table(2, 3)),
        ]
    )


def by_enumeration(net, target, evidence):
    """The definition, summing over every combination. Slow but obvious."""
    totals = dict.fromkeys(net.nodes[target].states, 0.0)
    for states in product(*(n.states for n in net.nodes.values())):
        case = dict(zip(net.nodes, states))
        if any(case[k] != v for k, v in evidence.items()):
            continue
        p = 1.0
        for name, node in net.nodes.items():
            p *= node.table[tuple(net.nodes[v].states.index(case[v]) for v in [*node.parents, name])]
        totals[case[target]] += p
    return {s: p / sum(totals.values()) for s, p in totals.items()}


@pytest.mark.parametrize("evidence", [{}, {"E": "2"}, {"A": "0", "E": "1"}, {"D": "1"}])
@pytest.mark.parametrize("target", ["A", "B", "C"])
def test_variable_elimination_matches_the_definition(target, evidence):
    if target in evidence:
        return
    net = random_network(4)
    assert net.query(target, evidence) == pytest.approx(by_enumeration(net, target, evidence))


def rain_network(rain, wet_if_rain, wet_if_dry):
    return BayesianNetwork(
        [
            Node("Rain", ["yes", "no"], [], np.array([rain, 1 - rain])),
            Node(
                "Wet",
                ["yes", "no"],
                ["Rain"],
                np.array([[wet_if_rain, 1 - wet_if_rain], [wet_if_dry, 1 - wet_if_dry]]),
            ),
        ]
    )


def test_laplace_smoothing_by_hand():
    net = rain_network(0.5, 0.5, 0.5)
    net.learn([{"Rain": "yes", "Wet": "yes"}] * 3, ["Rain", "Wet"])
    assert net.nodes["Rain"].table[0] == pytest.approx((3 + 1) / (3 + 2))
    assert net.nodes["Wet"].table[1, 0] == pytest.approx(0.5)  # never seen, not 0


def test_learning_with_a_hidden_node_fits_the_data_better():
    """Made-up data from a known network. This tests the code, not the stress model."""
    rng = np.random.default_rng(0)

    def hidden(first, second):
        return BayesianNetwork(
            [
                Node("X", ["0", "1"], [], np.array([0.5, 0.5])),
                Node("H", ["0", "1"], ["X"], np.array([[1 - first, first], [first, 1 - first]])),
                Node("Y", ["0", "1"], ["H"], np.array([[1 - second, second], [second, 1 - second]])),
            ]
        )

    truth, net = hidden(0.1, 0.1), hidden(0.4, 0.4)
    rows = []
    for _ in range(3000):
        x = rng.choice(["0", "1"])
        y = "1" if rng.random() < truth.query("Y", {"X": x})["1"] else "0"
        rows.append({"X": x, "Y": y})
    net.learn(rows, ["H", "Y"])
    for x in "01":
        assert net.query("Y", {"X": x})["1"] == pytest.approx(truth.query("Y", {"X": x})["1"], abs=0.04)
