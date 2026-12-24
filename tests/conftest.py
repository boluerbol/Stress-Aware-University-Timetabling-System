from pathlib import Path

import pytest

from timetabler.instance import Course, Instance, Room

DATA = Path(__file__).parent.parent / "data" / "itc2007"


@pytest.fixture
def comp01_path():
    return DATA / "comp01.ctt"


@pytest.fixture
def tiny():
    """Two days of three slots; A and B share students, B and C share a teacher."""
    return Instance(
        name="tiny",
        days=2,
        slots=3,
        courses=[
            Course("A", "t1", 2, 2, 30),
            Course("B", "t2", 2, 1, 20),
            Course("C", "t2", 1, 1, 10),
        ],
        rooms=[Room("big", 30), Room("small", 15)],
        curricula={"q1": ["A", "B"], "q2": ["C"]},
        unavailable=[("C", 0, 0)],
    )
