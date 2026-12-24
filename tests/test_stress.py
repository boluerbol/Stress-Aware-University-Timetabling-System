import numpy as np
import pytest

from timetabler.stress import FEATURES, WeekModel, build_network


@pytest.fixture(scope="module")
def model():
    return WeekModel(build_network(), slots=6)


def week(*days):
    """Days are written in order of time: "110000" is busy in the first two slots."""
    return np.array([int(day[::-1], 2) for day in days])


def test_features_by_hand(model):
    busy = week("110000", "010110", "000000", "111101", "000001")
    hard = week("110000", "000010", "000000", "111000", "000000")
    assert [int(v) for v in model.features(busy, hard)] == [5, 2, 4, 4, 3]


@pytest.mark.parametrize("feature", range(5))
def test_every_feature_can_only_raise_stress(model, feature):
    assert (np.diff(model.table, axis=feature) > 0).all()


def test_scores_match_the_network(model):
    net = build_network()
    worst = {f: states[-1] for f, (states, _) in FEATURES.items()}
    p = net.query("Stress", worst)
    assert model.table[2, 2, 2, 2, 2] == pytest.approx(p["high"] + 0.5 * p["moderate"])
    # Nobody can be more stressed than the poor sleepers of the source study.
    assert p["high"] < net.query("Stress", {"Overload": "yes"})["high"] < 0.38
