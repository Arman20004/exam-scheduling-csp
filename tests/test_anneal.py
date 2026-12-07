"""Tests for the anneal solver: valid output, never below the proven optimum, determinism."""

import pytest

from examsched import anneal
from examsched.backtracking import solve as exact_solve
from examsched.generator import generate_instance
from examsched.greedy import dsatur
from examsched.instance import Instance, Status
from examsched.validator import validate
from graphs import KNOWN, myciel

MAX_ITERS = 5000
TIMEOUT_S = 20.0


def run(inst, seed=0):
    return anneal.solve(inst, seed=seed, timeout_s=TIMEOUT_S, max_iters_per_k=MAX_ITERS)


def check(inst, res):
    report = validate(inst, res.assignment, claimed_slots=res.slots_used)
    assert report.ok, report.errors


@pytest.mark.parametrize("name,factory,chi", KNOWN + [("myciel5", lambda: myciel(5), 5)])
def test_known_graphs(name, factory, chi):
    inst = factory()
    res = run(inst)
    check(inst, res)
    assert res.slots_used >= chi
    assert res.slots_used == chi  # these are easy enough to be solved to optimality


@pytest.mark.parametrize("seed", range(6))
def test_valid_never_below_exact_optimum_never_worse_than_dsatur(seed):
    inst = generate_instance(30, 150, [0.15, 0.3, 0.5][seed % 3], seed=seed)
    exact = exact_solve(inst, timeout_s=TIMEOUT_S)
    assert exact.status == Status.OPTIMAL
    for run_seed in range(3):
        res = run(inst, run_seed)
        check(inst, res)
        assert exact.slots_used <= res.slots_used <= dsatur(inst).slots_used


def test_capacity_binding_instance_stays_valid():
    inst = Instance(6, 4, tuple((e,) for e in range(6) for _ in range(2)))
    res = run(inst)
    check(inst, res)
    assert res.slots_used == 3


def test_same_seed_same_schedule():
    inst = generate_instance(40, 200, 0.3, seed=4)
    a, b = run(inst, seed=7), run(inst, seed=7)
    assert a.assignment == b.assignment and a.nodes == b.nodes and a.seed == 7


def test_timeout_returns_valid_schedule():
    inst = generate_instance(60, 300, 0.3, seed=0)
    res = anneal.solve(inst, seed=0, timeout_s=0.0)
    check(inst, res)
    assert res.status in {Status.TIMEOUT, Status.OPTIMAL}


def test_oversized_exam_rejected():
    with pytest.raises(ValueError):
        run(Instance(1, 1, ((0,), (0,))))
