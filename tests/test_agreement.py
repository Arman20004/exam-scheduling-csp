"""Cross-solver agreement on small instances.

Backtracking, MILP (CBC) and CP-SAT must report the same optimal slot count,
and the incomplete solvers must be valid and never below it.
"""

import pytest

from examsched import anneal, backtracking, milp, tabu
from examsched.generator import generate_instance
from examsched.instance import Instance, Status
from examsched.validator import validate
from graphs import KNOWN

TIMEOUT_S = 30.0
HEURISTIC_ITERS = 3000


def tight(inst: Instance) -> Instance:
    """Same enrollments with a capacity that is likely to bind."""
    cap = max(max(inst.sizes), sum(inst.sizes) // 3)
    return Instance(inst.n_exams, cap, inst.students)


def random_cases() -> list[tuple[str, Instance]]:
    cases = []
    for seed in range(8):
        n = 10 + seed
        density = [0.15, 0.3, 0.5, 0.7][seed % 4]
        inst = generate_instance(n, 80, density, seed=seed)
        cases.append((f"rand{seed}", inst))
        if seed % 2 == 0:
            cases.append((f"rand{seed}-tight", tight(inst)))
    return cases


CASES = [(name, factory()) for name, factory, _ in KNOWN] + random_cases()


def check(inst, res):
    report = validate(inst, res.assignment, claimed_slots=res.slots_used)
    assert report.ok, report.errors


@pytest.mark.parametrize("name,inst", CASES, ids=[c[0] for c in CASES])
def test_exact_solvers_agree_and_heuristics_never_beat_them(name, inst):
    bt = backtracking.solve(inst, timeout_s=TIMEOUT_S)
    mip = milp.solve(inst, timeout_s=TIMEOUT_S)
    sat = milp.solve_cpsat(inst, timeout_s=TIMEOUT_S)
    for res in (bt, mip, sat):
        check(inst, res)
        assert res.status == Status.OPTIMAL
    assert bt.slots_used == mip.slots_used == sat.slots_used

    for heuristic in (tabu, anneal):
        for seed in range(2):
            res = heuristic.solve(
                inst, seed=seed, timeout_s=TIMEOUT_S, max_iters_per_k=HEURISTIC_ITERS
            )
            check(inst, res)
            assert res.slots_used >= bt.slots_used
