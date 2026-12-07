"""Tests for the seeded generator and the DIMACS loader."""

import pytest

from examsched.generator import generate_instance, load_dimacs
from examsched.instance import format_instance


def test_same_seed_same_instance():
    a = generate_instance(30, 200, 0.3, seed=7)
    b = generate_instance(30, 200, 0.3, seed=7)
    assert format_instance(a) == format_instance(b)


def test_different_seed_differs():
    a = generate_instance(30, 200, 0.3, seed=1)
    b = generate_instance(30, 200, 0.3, seed=2)
    assert a != b


@pytest.mark.parametrize("target", [0.1, 0.3, 0.6])
def test_density_close_to_target(target):
    inst = generate_instance(60, 400, target, seed=3)
    assert inst.density == pytest.approx(target, abs=0.08)


def test_dimensions_and_capacity_fits_largest_exam():
    inst = generate_instance(20, 50, 0.2, seed=0)
    assert inst.n_exams == 20 and inst.n_students == 50
    assert inst.capacity >= max(inst.sizes)


def test_explicit_capacity_is_kept():
    assert generate_instance(10, 20, 0.2, seed=0, capacity=99).capacity == 99


def test_bad_arguments():
    with pytest.raises(ValueError):
        generate_instance(0, 5, 0.2, seed=0)
    with pytest.raises(ValueError):
        generate_instance(5, 5, 1.5, seed=0)


def test_load_dimacs(tmp_path):
    path = tmp_path / "c5.col"
    path.write_text(
        "c five-cycle\np edge 5 6\ne 1 2\ne 2 3\ne 3 4\ne 4 5\ne 5 1\ne 2 1\n",
        encoding="utf-8",
    )
    inst = load_dimacs(path)
    assert inst.n_exams == 5
    assert inst.n_edges == 5
    assert inst.adjacency[0] == frozenset({1, 4})
    assert inst.capacity >= max(inst.sizes)


def test_load_dimacs_requires_header(tmp_path):
    path = tmp_path / "bad.col"
    path.write_text("e 1 2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_dimacs(path)
