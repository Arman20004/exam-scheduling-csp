"""Tests for the DSATUR and largest-degree-first heuristics."""

import pytest

from examsched.generator import generate_instance
from examsched.greedy import compact_slots, dsatur, largest_degree_first
from examsched.instance import Instance, Status
from examsched.validator import validate
from graphs import KNOWN, complete, cycle

HEURISTICS = [dsatur, largest_degree_first]


@pytest.mark.parametrize("heuristic", HEURISTICS)
@pytest.mark.parametrize("name,factory,chi", KNOWN)
def test_valid_and_not_below_chromatic_number(heuristic, name, factory, chi):
    inst = factory()
    res = heuristic(inst)
    assert validate(inst, res.assignment, claimed_slots=res.slots_used).ok
    assert res.slots_used >= chi
    assert res.status == Status.FEASIBLE


def test_dsatur_exact_on_cliques_and_even_cycles():
    assert dsatur(complete(7)).slots_used == 7
    assert dsatur(cycle(10)).slots_used == 2


@pytest.mark.parametrize("heuristic", HEURISTICS)
@pytest.mark.parametrize("seed", range(5))
def test_valid_on_random_instances_with_capacity(heuristic, seed):
    inst = generate_instance(40, 150, 0.2, seed=seed)
    res = heuristic(inst)
    assert validate(inst, res.assignment, claimed_slots=res.slots_used).ok
    max_degree = max(len(a) for a in inst.adjacency)
    assert res.slots_used >= -(-sum(inst.sizes) // inst.capacity)
    assert res.slots_used <= inst.n_exams
    assert max_degree < inst.n_exams


@pytest.mark.parametrize("heuristic", HEURISTICS)
def test_capacity_forces_extra_slots(heuristic):
    inst = Instance(4, 2, ((0,), (0,), (1,), (1,), (2,), (2,), (3,), (3,)))
    res = heuristic(inst)
    assert res.slots_used == 4
    assert validate(inst, res.assignment).ok


@pytest.mark.parametrize("heuristic", HEURISTICS)
def test_exam_larger_than_capacity_rejected(heuristic):
    with pytest.raises(ValueError):
        heuristic(Instance(1, 1, ((0,), (0,))))


def test_compact_slots():
    assert compact_slots([5, 2, 5, 9]) == (1, 0, 1, 2)
