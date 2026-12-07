"""Tests for the instance model and its text format."""

import pytest

from examsched.instance import (
    Instance,
    format_instance,
    from_edges,
    load_instance,
    parse_instance,
    save_instance,
)

SMALL = Instance(4, 10, ((0, 1), (1, 2), (3,), ()))


def test_sizes_and_conflict_graph():
    assert SMALL.sizes == (1, 2, 1, 1)
    assert SMALL.adjacency == (frozenset({1}), frozenset({0, 2}), frozenset({1}), frozenset())
    assert SMALL.n_edges == 2
    assert SMALL.density == pytest.approx(2 / 6)


def test_text_round_trip(tmp_path):
    assert parse_instance(format_instance(SMALL)) == SMALL
    path = tmp_path / "a.txt"
    save_instance(SMALL, path)
    assert load_instance(path) == SMALL


def test_format_is_token_stream():
    assert format_instance(SMALL) == "4 4 10\n2 0 1\n2 1 2\n1 3\n0\n"
    assert parse_instance("4 4 10 2 0 1 2 1 2 1 3 0") == SMALL


@pytest.mark.parametrize(
    "text",
    ["", "3 1", "3 1 5 2 0", "3 1 5 1 0 9", "3 1 5 1 7", "3 1 5 2 1 1", "3 0 5 1"],
)
def test_malformed_input_rejected(text):
    with pytest.raises(ValueError):
        parse_instance(text)


def test_from_edges_deduplicates_and_ignores_loops():
    inst = from_edges(3, [(0, 1), (1, 0), (2, 2), (1, 2)])
    assert inst.n_students == 2
    assert inst.n_edges == 2
    assert inst.capacity >= max(inst.sizes)
