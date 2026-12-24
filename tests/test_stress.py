import numpy as np
import pytest

from timetabler.bayes import BayesianNetwork, Node
from timetabler.stress import (
    SURVEY_COLUMNS,
    DayClock,
    build_network,
    describe_day,
    learn_from_survey,
    stress_table,
)


def test_inference_matches_a_hand_calculation():
    net = BayesianNetwork(
        [
            Node("Rain", ["yes", "no"], [], np.array([0.2, 0.8])),
            Node("Wet", ["yes", "no"], ["Rain"], np.array([[0.9, 0.1], [0.1, 0.9]])),
        ]
    )
    assert net.query("Wet", {})["yes"] == pytest.approx(0.26)
    assert net.query("Rain", {"Wet": "yes"})["yes"] == pytest.approx(0.18 / 0.26)


def test_day_description():
    clock = DayClock(8.0, 2.0)
    assert describe_day(0b1010, 6, clock) == {
        "FirstClass": "10",
        "ClassHours": "3-4",
        "IdleHours": "1-2",
    }
    assert describe_day(0, 6, clock)["FirstClass"] == "none"


def test_stress_moves_in_the_expected_direction():
    table = stress_table(build_network(), 6, DayClock(8.0, 2.0))
    assert table[0b000000] < table[0b000010] < table[0b000001]  # free, 10:00, 08:00
    assert table[0b000110] < table[0b001010]  # gap is worse
    assert table[0b000110] < table[0b011110]  # longer day is worse
    assert ((0 <= table) & (table <= 1)).all()


def test_survey_answers_move_the_tables(tmp_path):
    path = tmp_path / "survey.csv"
    row = "8,4,0,5,heavy,35\n"
    path.write_text(",".join(SURVEY_COLUMNS) + "\n" + row * 200)
    net = build_network()
    facts = {"FirstClass": "08", "ClassHours": "3-4", "IdleHours": "0"}
    before = net.query("Stress", facts)["high"]
    assert learn_from_survey(net, path) == 200
    assert net.query("Stress", facts)["high"] > max(before, 0.7)


def test_survey_errors_name_the_line(tmp_path):
    path = tmp_path / "survey.csv"
    path.write_text(",".join(SURVEY_COLUMNS) + "\n8,4,0,5,heavy,99\n")
    with pytest.raises(ValueError, match="line 2"):
        learn_from_survey(build_network(), path)
