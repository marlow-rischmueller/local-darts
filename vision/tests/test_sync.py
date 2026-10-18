"""Zeitbasierte Gruppierung (`group_by_time`) unabhängig von Dateien."""

from dataclasses import dataclass

import pytest

from localdarts_vision.recording import Frame, frame_sets, group_by_time


@dataclass(frozen=True)
class Item:
    camera_id: str
    t_mono_ns: int


def _groups(items, cams=("a", "b", "c"), tol=5):
    return [{cam: it.t_mono_ns for cam, it in g.items()} for g in group_by_time(items, cams, tol)]


def test_aligned_streams_form_complete_groups():
    items = [Item(cam, t) for t in (0, 33, 66) for cam in "abc"]
    assert _groups(items) == [{"a": 0, "b": 0, "c": 0}, {"a": 33, "b": 33, "c": 33},
                              {"a": 66, "b": 66, "c": 66}]


def test_each_item_is_used_exactly_once_and_groups_are_camera_ordered():
    items = [Item("c", 1), Item("a", 3), Item("b", 38), Item("a", 36), Item("c", 34)]
    groups = list(group_by_time(items, ("a", "b", "c"), 5))
    assert [list(g) for g in groups] == [["a", "c"], ["a", "b", "c"]]
    assert sorted(id(it) for g in groups for it in g.values()) == sorted(id(it) for it in items)


def test_frames_beyond_tolerance_are_not_combined():
    items = [Item("a", 0), Item("b", 6), Item("a", 33), Item("b", 39)]
    assert _groups(items, ("a", "b")) == [{"a": 0}, {"b": 6}, {"a": 33}, {"b": 39}]


def test_nearest_frame_is_chosen_when_tolerance_below_half_period():
    # b liegt 14 nach a0 und 19 vor a1 -> gehört zu a0 (Toleranz 16 < halbe Periode 16,5).
    items = [Item("a", 0), Item("b", 14), Item("a", 33), Item("b", 47)]
    assert _groups(items, ("a", "b"), 16) == [{"a": 0, "b": 14}, {"a": 33, "b": 47}]


def test_input_validation():
    with pytest.raises(ValueError):
        list(group_by_time([], ("a",), -1))
    with pytest.raises(ValueError):
        list(group_by_time([Item("x", 0)], ("a",), 1))
    with pytest.raises(ValueError):
        list(group_by_time([Item("a", 5), Item("a", 4)], ("a",), 1))


def test_frame_set_properties():
    frames = [Frame("a", 0, 100, None, "missing"), Frame("b", 0, 103, None), Frame("c", 0, 101, None)]
    (fs,) = list(frame_sets(frames, ("a", "b", "c", "d"), 10))
    assert fs.t_ref_ns == 100
    assert fs.missing == ("a", "d")
    assert not fs.complete
    assert fs.skew_ns == 2  # nur gültige Bilder (b, c)
    assert fs.offset_ns("b") == 3
