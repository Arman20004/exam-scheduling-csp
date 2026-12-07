"""Tests for the MILP (CBC) and CP-SAT models."""

import pytest

from examsched import milp
from examsched.generator import generate_instance
from examsched.instance import Instance, Status
from examsched.validator import validate
from graphs import KNOWN, myciel

TIMEOUT_S = 30.0
SOLVERS = [milp.solve, milp.solve_cpsat]


def check(inst, res):
    report = validate(inst, res.assignment, claimed_slots=res.slots_used)
    assert report.ok, report.errors


@pytest.mark.parametrize("solver", SOLVERS)
@pytest.mark.parametrize("name,factory,chi", KNOWN + [("myciel5", lambda: myciel(5), 5)])
def test_known_optima(solver, name, factory, chi):
    inst = factory()
    res = solver(inst, timeout_s=TIMEOUT_S)
    check(inst, res)
    assert res.status == Status.OPTIMAL
    assert res.slots_used == chi


@pytest.mark.parametrize("solver", SOLVERS)
def test_capacity_forces_extra_slots(solver):
    inst = Instance(6, 4, tuple((e,) for e in range(6) for _ in range(2)))
    res = solver(inst, timeout_s=TIMEOUT_S)
    check(inst, res)
    assert res.slots_used == 3 and res.status == Status.OPTIMAL


@pytest.mark.parametrize("solver", SOLVERS)
def test_seed_is_echoed(solver):
    assert solver(generate_instance(8, 20, 0.3, seed=1), timeout_s=TIMEOUT_S, seed=5).seed == 5


@pytest.mark.parametrize("solver", SOLVERS)
def test_tiny_time_limit_still_returns_a_valid_schedule(solver):
    inst = generate_instance(40, 150, 0.3, seed=2)
    res = solver(inst, timeout_s=0.01)
    check(inst, res)
    assert res.status in {Status.OPTIMAL, Status.TIMEOUT}


@pytest.mark.parametrize("solver", SOLVERS)
def test_oversized_exam_rejected(solver):
    with pytest.raises(ValueError):
        solver(Instance(1, 1, ((0,), (0,))))


@pytest.mark.parametrize("solver", SOLVERS)
def test_empty_instance(solver):
    res = solver(Instance(0, 5, ()))
    assert res.slots_used == 0 and res.status == Status.OPTIMAL
