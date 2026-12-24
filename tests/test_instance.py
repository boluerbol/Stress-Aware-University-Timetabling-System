import pytest

from timetabler.instance import load_ctt


def test_reads_comp01(comp01_path):
    inst = load_ctt(comp01_path)
    assert (len(inst.courses), len(inst.rooms), len(inst.curricula)) == (30, 6, 14)
    assert (inst.days, inst.slots) == (5, 6)
    assert inst.courses[0].teacher == "t000"
    assert inst.blocked.sum() == 53


def test_clash_covers_students_and_teachers(tiny):
    assert tiny.clash[0, 1] and tiny.clash[1, 2]
    assert not tiny.clash[0, 2]
    assert not tiny.clash.diagonal().any()


def test_rejects_truncated_file(comp01_path, tmp_path):
    text = comp01_path.read_text().replace("Courses: 30", "Courses: 31")
    bad = tmp_path / "bad.ctt"
    bad.write_text(text)
    with pytest.raises(ValueError, match="header promises"):
        load_ctt(bad)


def test_room_sizes_are_relaxed_only_when_unavoidable(tiny, comp01_path):
    assert tiny.seats_short == 0
    assert load_ctt(comp01_path).seats_short == 1
