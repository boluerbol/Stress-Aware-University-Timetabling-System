from types import SimpleNamespace

import numpy as np
import pytest

from timetabler.stress import FEATURES, WeekModel, build_network, hard_courses, stress_score


@pytest.fixture(scope="module")
def model():
    return WeekModel(build_network(), slots=6)


def week(*days):
    """Days are written in order of time: "110000" is busy in the first two slots."""
    return np.array([int(day[::-1], 2) for day in days])


def test_features_by_hand(model):
    busy = week("110000", "010110", "000000", "111101", "000001")
    hard = week("110000", "000010", "000000", "111000", "000000")
    assert [int(v) for v in model.features(busy, hard)] == [5, 2, 4, 4, 3, 1, 3, 4, 1, 1]


@pytest.mark.parametrize("feature", range(len(FEATURES)))
def test_every_feature_can_only_raise_stress(model, feature):
    assert (np.diff(model.table, axis=feature) > 0).all()


def test_scores_match_the_network(model):
    net = build_network()
    worst = {f: states[-1] for f, (states, _) in FEATURES.items()}
    p = net.query("Stress", worst)
    assert model.table[(2,) * len(FEATURES)] == pytest.approx(p["high"] + 0.5 * p["moderate"])
    # The quick table gives what asking the network gives, for other weeks too.
    for states in np.random.default_rng(0).integers(3, size=(20, len(FEATURES))):
        p_week = net.query("Stress", {f: FEATURES[f][0][s] for f, s in zip(FEATURES, states)})
        assert model.table[tuple(states)] == pytest.approx(stress_score(p_week))
    # Nobody can be more stressed than the poor sleepers of the source study.
    assert p["high"] < net.query("Stress", {"Overload": "yes"})["high"] < 0.38


def test_what_a_student_would_call_obvious(model):
    """The same lectures, arranged better and worse."""
    nothing = week("000000", "000000")

    def stress(busy, hard=nothing):
        return model.stress(week(*busy), hard)

    # Hard lectures in a row are worse than hard lectures with an easy one between.
    busy = ("011100", "011100")
    assert stress(busy, week("011000", "011000")) > stress(busy, week("010100", "010100"))
    # Three hard lectures on one day are worse than spread over two days.
    assert stress(busy, week("011100", "000000")) > stress(busy, week("010100", "010000"))
    # A hard lecture is worse late in the day, also when the last slot stays free.
    assert stress(busy, week("000100", "000000")) == stress(busy, nothing)
    late = ("001110", "011100")
    assert stress(late, week("000010", "000000")) > stress(late, week("001000", "000000"))
    # Coming in for a single lecture is worse than having two.
    assert stress(("011000", "001000")) > stress(("011000", "011000"))
    # One gap of two is worse than two short ones, although the idle time is the same.
    assert stress(("010010", "011000")) > stress(("010100", "010100"))


def test_hard_subjects():
    def instance(ids, lectures=1, chosen=None):
        courses = [SimpleNamespace(id=i, lectures=lectures, length=1) for i in ids]
        return SimpleNamespace(courses=courses, periods_per_lecture=1, hard_subjects=chosen)

    ids = ["DiscreteMathematics_1", "Physics_12", "PhysicalTraining_1", "Statistics"]
    assert hard_courses(instance(ids)).tolist() == [True, True, False, True]
    assert hard_courses(instance(ids, 9, {"PhysicalTraining"})).tolist() == [False, False, True, False]
    assert not hard_courses(instance(ids, 9, set())).any()  # nothing is hard, if a person says so
    assert hard_courses(instance(["c0001"], 5)).all()  # codes: many lectures count instead
    assert not hard_courses(instance(["c0001"], 4)).any()
