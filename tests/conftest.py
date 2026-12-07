"""Shared fixtures for the benchmark tests."""

import pytest

from examsched import anneal, bench, tabu
from examsched.greedy import dsatur
from examsched.instance import Result, Status

QUICK_ITERS = 300


@pytest.fixture
def quick_solvers(monkeypatch):
    """Benchmark dispatch with small heuristic budgets and an in-process stand-in for the MILP."""
    real = bench.run_solver

    def quick(name, inst, run_seed, timeout_s):
        if name == "milp":  # the real MILP runs in a child process; keep it out of fast tests
            res = dsatur(inst)
            return Result(res.assignment, res.slots_used, 0.1, None, Status.OPTIMAL, None)
        if name == "tabu":
            return tabu.solve(inst, run_seed, timeout_s, max_iters_per_k=QUICK_ITERS)
        if name == "anneal":
            return anneal.solve(inst, run_seed, timeout_s, max_iters_per_k=QUICK_ITERS)
        if name == "tabu_cpp":
            extra = ["--max-iters-per-k", str(QUICK_ITERS)]
            return bench.run_cpp("tabu", inst, run_seed, timeout_s, extra)
        return real(name, inst, run_seed, timeout_s)

    monkeypatch.setattr(bench, "run_solver", quick)
