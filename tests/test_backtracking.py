"""Tests for the exact solver: known optima, flag combinations, timeout."""

import itertools
import random

import pytest

from examsched.backtracking import Options, greedy_clique_size, lower_bound, solve
from examsched.generator import generate_instance
from examsched.greedy import dsatur
from examsched.instance import Instance, Status
from examsched.validator import validate
from graphs import KNOWN, myciel

FLAG_NAMES = [
    "mrv",
    "degree_tiebreak",
    "forward_checking",
    "ac3",
    "symmetry_breaking",
    "branch_and_bound",
]
ALL_OPTIONS = [
    Options(**dict(zip(FLAG_NAMES, bits, strict=True)))
    for bits in itertools.product([True, False], repeat=6)
]
TIMEOUT_S = 60.0


def check(inst: Instance, res) -> None:
    """Every solver output goes through the independent validator."""
    report = validate(inst, res.assignment, claimed_slots=res.slots_used)
    assert report.ok, report.errors


def oracle_optimum(inst: Instance) -> int:
    """Reference answer for tiny instances: enumerate restricted growth strings (test only)."""
    best = inst.n_exams

    def rec(i: int, assign: list[int], k: int) -> None:
        nonlocal best
        if k >= best:
            return
        if i == inst.n_exams:
            if validate(inst, assign).ok:
                best = k
            return
        for t in range(k + 1):
            rec(i + 1, [*assign, t], max(k, t + 1))

    rec(0, [], 0)
    return best


@pytest.mark.parametrize("name,factory,chi", KNOWN)
def test_known_optima_default_options(name, factory, chi):
    inst = factory()
    res = solve(inst, timeout_s=TIMEOUT_S)
    check(inst, res)
    assert res.status == Status.OPTIMAL
    assert res.slots_used == chi
    assert res.nodes is not None and res.nodes >= 0


def test_myciel5_default_options():
    inst = myciel(5)
    res = solve(inst, timeout_s=TIMEOUT_S)
    check(inst, res)
    assert res.status == Status.OPTIMAL and res.slots_used == 5


@pytest.mark.parametrize(
    "opts", ALL_OPTIONS, ids=lambda o: "".join("1" if getattr(o, f) else "0" for f in FLAG_NAMES)
)
@pytest.mark.parametrize(
    "name,factory,chi", [k for k in KNOWN if k[0] in {"C5", "C7", "petersen", "K5", "myciel3"}]
)
def test_every_flag_combination_finds_the_optimum(opts, name, factory, chi):
    inst = factory()
    res = solve(inst, opts, timeout_s=TIMEOUT_S)
    check(inst, res)
    assert res.status == Status.OPTIMAL
    assert res.slots_used == chi


@pytest.mark.parametrize(
    "opts",
    ALL_OPTIONS[::5],
    ids=lambda o: "".join("1" if getattr(o, f) else "0" for f in FLAG_NAMES),
)
def test_flag_combinations_on_myciel4(opts):
    inst = myciel(4)
    res = solve(inst, opts, timeout_s=TIMEOUT_S)
    check(inst, res)
    assert res.status == Status.OPTIMAL and res.slots_used == 4


@pytest.mark.parametrize("seed", range(6))
def test_matches_oracle_with_binding_capacity(seed):
    rng = random.Random(seed)
    inst = generate_instance(8, 12, rng.choice([0.2, 0.4]), seed=seed)
    inst = Instance(inst.n_exams, max(max(inst.sizes), sum(inst.sizes) // 3), inst.students)
    expected = oracle_optimum(inst)
    for opts in ALL_OPTIONS:
        res = solve(inst, opts, timeout_s=TIMEOUT_S)
        check(inst, res)
        assert res.status == Status.OPTIMAL
        assert res.slots_used == expected, opts


# (n_exams, density, seed, DSATUR slots, optimum): DSATUR is not optimal here, so the
# search has to improve the incumbent, in one step or several.
BEATS_DSATUR = [(12, 0.2, 19, 4, 3), (12, 0.3, 8, 5, 4), (14, 0.3, 23, 6, 4), (14, 0.5, 0, 6, 5)]


@pytest.mark.parametrize("n,density,seed,greedy_slots,optimum", BEATS_DSATUR)
def test_improves_on_dsatur_under_every_flag_combination(n, density, seed, greedy_slots, optimum):
    inst = generate_instance(n, 300, density, seed=seed, capacity=10**6)
    assert dsatur(inst).slots_used == greedy_slots
    for opts in ALL_OPTIONS:
        res = solve(inst, opts, timeout_s=TIMEOUT_S)
        check(inst, res)
        assert res.status == Status.OPTIMAL
        assert res.slots_used == optimum, opts


def test_capacity_only_instance():
    inst = Instance(6, 4, tuple((e,) * 1 for e in range(6) for _ in range(2)))
    res = solve(inst)
    check(inst, res)
    assert res.slots_used == 3 and res.status == Status.OPTIMAL


def test_timeout_returns_valid_incumbent():
    inst = myciel(5)
    res = solve(inst, timeout_s=0.0)
    check(inst, res)
    assert res.status == Status.TIMEOUT


def test_node_counter_and_pruning_help():
    inst = myciel(4)
    plain = solve(
        inst,
        Options(False, False, False, False, False, True),
        timeout_s=TIMEOUT_S,
    )
    full = solve(inst, Options(), timeout_s=TIMEOUT_S)
    assert full.nodes < plain.nodes


def test_lower_bound_never_exceeds_optimum():
    for _, factory, chi in KNOWN:
        inst = factory()
        assert greedy_clique_size(inst) <= chi
        assert lower_bound(inst) <= chi


def test_oversized_exam_rejected():
    with pytest.raises(ValueError):
        solve(Instance(1, 1, ((0,), (0,))))


def test_empty_instance():
    res = solve(Instance(0, 5, ()))
    assert res.slots_used == 0 and res.status == Status.OPTIMAL


@pytest.mark.parametrize("seed", [0, 1, 9, 15, 21])
def test_branch_and_bound_matches_restart_search_on_random_instances(seed):
    """One-pass branch and bound and restart search must report the same optimum."""
    inst = generate_instance(35, 200, 0.3, seed=seed)
    one_pass = solve(inst, Options(), timeout_s=TIMEOUT_S)
    restarts = solve(inst, Options(branch_and_bound=False), timeout_s=TIMEOUT_S)
    check(inst, one_pass)
    check(inst, restarts)
    assert one_pass.status == restarts.status == Status.OPTIMAL
    assert one_pass.slots_used == restarts.slots_used
