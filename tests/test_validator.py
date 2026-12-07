"""Tests for the validator, including deliberately invalid schedules."""

import numpy as np

from examsched.generator import generate_instance
from examsched.instance import Instance
from examsched.validator import validate

# Exams 0, 1, 2 form a triangle of pairwise conflicts; exam 3 conflicts with nothing.
INST = Instance(4, 3, ((0, 1), (1, 2), (0, 2), (3,)))


def test_valid_schedule():
    rep = validate(INST, [0, 1, 2, 0], claimed_slots=3)
    assert rep.ok and rep.slots_used == 3


def test_h1_conflict_detected():
    rep = validate(INST, [0, 0, 1, 2])
    assert not rep.ok
    assert any(e.startswith("H1") for e in rep.errors)


def test_h2_capacity_detected():
    inst = Instance(3, 2, ((0,), (0,), (1,), (1,), (2,), (2,)))  # each exam size 2
    rep = validate(inst, [0, 0, 1])
    assert any(e.startswith("H2") for e in rep.errors)
    assert validate(inst, [0, 1, 2]).ok


def test_wrong_claimed_slot_count():
    rep = validate(INST, [0, 1, 2, 0], claimed_slots=2)
    assert not rep.ok and rep.slots_used == 3


def test_wrong_length_and_negative_slot():
    assert not validate(INST, [0, 1, 2]).ok
    assert not validate(INST, [0, 1, 2, 0, 0]).ok
    assert not validate(INST, [0, 1, -1, 0]).ok


def test_max_slots_bound():
    assert not validate(INST, [0, 1, 5, 0], max_slots=3).ok
    assert validate(INST, [0, 1, 2, 0], max_slots=3).ok


def test_gaps_in_slot_indices_count_distinct_slots():
    rep = validate(INST, [0, 4, 9, 0], claimed_slots=3)
    assert rep.ok


def test_numpy_integers_accepted():
    assert validate(INST, np.array([0, 1, 2, 0])).ok


def test_one_exam_per_slot_is_valid_when_capacity_allows():
    inst = generate_instance(15, 80, 0.4, seed=5, capacity=10**6)
    assert validate(inst, list(range(inst.n_exams)), claimed_slots=inst.n_exams).ok
    assert not validate(inst, [0] * inst.n_exams).ok
