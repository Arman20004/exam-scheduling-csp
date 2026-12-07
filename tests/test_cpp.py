"""Tests for the C++ solvers: same results as the Python solvers, valid output.

The port follows the Python search step by step, so node counts, schedules and
iteration counts are expected to be identical, not just the slot counts. The
tests are skipped when the C++ programs have not been built.
"""

import itertools

import pytest

from examsched import bench, tabu
from examsched.backtracking import Options, solve
from examsched.generator import generate_instance
from examsched.greedy import dsatur
from examsched.instance import Instance, Status
from examsched.validator import validate
from graphs import KNOWN, myciel

try:
    bench.cpp_exe("backtracking")
    bench.cpp_exe("tabu")
except FileNotFoundError:
    pytest.skip("C++ solvers are not built", allow_module_level=True)

TIMEOUT_S = 30.0
FLAGS = {
    "mrv": "--no-mrv",
    "degree_tiebreak": "--no-degree-tiebreak",
    "forward_checking": "--no-forward-checking",
    "symmetry_breaking": "--no-symmetry-breaking",
    "branch_and_bound": "--no-branch-and-bound",
}


def run(name, inst, seed=0, extra=()):
    """Run a C++ solver through the same wrapper the benchmark uses."""
    return bench.run_cpp(name, inst, seed, TIMEOUT_S, extra)


def check(inst, res):
    report = validate(inst, res.assignment, claimed_slots=res.slots_used)
    assert report.ok, report.errors


def tight(inst):
    cap = max(max(inst.sizes), sum(inst.sizes) // 3)
    return Instance(inst.n_exams, cap, inst.students)


CASES = [(name, factory()) for name, factory, _ in KNOWN] + [("myciel5", myciel(5))]
CASES += [(f"rand{s}", generate_instance(30, 150, 0.3, seed=s)) for s in range(4)]
CASES += [(f"rand{s}-tight", tight(generate_instance(20, 80, 0.4, seed=s))) for s in range(3)]


@pytest.mark.parametrize("name,inst", CASES, ids=[c[0] for c in CASES])
def test_backtracking_matches_python_exactly(name, inst):
    py = solve(inst, timeout_s=TIMEOUT_S)
    cpp = run("backtracking", inst)
    check(inst, cpp)
    assert cpp.status == Status.OPTIMAL
    assert (cpp.slots_used, cpp.nodes) == (py.slots_used, py.nodes)


@pytest.mark.parametrize("name,factory,chi", KNOWN)
def test_known_optima(name, factory, chi):
    res = run("backtracking", factory())
    assert res.status == Status.OPTIMAL and res.slots_used == chi


@pytest.mark.parametrize("off", list(FLAGS))
def test_backtracking_flags_match_python(off):
    inst = myciel(5)
    options = Options(**{off: False})
    py = solve(inst, options, timeout_s=TIMEOUT_S)
    cpp = run("backtracking", inst, extra=[FLAGS[off]])
    check(inst, cpp)
    assert (cpp.slots_used, cpp.nodes) == (py.slots_used, py.nodes)


def test_ac3_matches_python():
    inst = myciel(5)
    py = solve(inst, Options(ac3=True), timeout_s=TIMEOUT_S)
    cpp = run("backtracking", inst, extra=["--ac3"])
    assert (cpp.slots_used, cpp.nodes) == (py.slots_used, py.nodes)


def test_every_flag_combination_finds_the_optimum_on_a_small_graph():
    inst = myciel(4)
    for bits in itertools.product([False, True], repeat=len(FLAGS)):
        extra = [flag for flag, keep in zip(FLAGS.values(), bits, strict=True) if not keep]
        res = run("backtracking", inst, extra=extra)
        check(inst, res)
        assert res.slots_used == 4 and res.status == Status.OPTIMAL


def test_backtracking_with_more_than_64_slots():
    # DSATUR needs 82 slots here, so every domain spans two 64-bit words; the search must
    # stay valid and improve on DSATUR within the time limit
    inst = generate_instance(300, 3000, 0.8, seed=1)
    greedy_slots = dsatur(inst).slots_used
    assert greedy_slots > 64
    res = bench.run_cpp("backtracking", inst, 0, 3.0)
    check(inst, res)
    assert res.slots_used < greedy_slots and res.nodes > 0


@pytest.mark.parametrize("seed", [0, 1, 7])
@pytest.mark.parametrize("name,inst", CASES[8:], ids=[c[0] for c in CASES[8:]])
def test_tabu_follows_the_python_search(name, inst, seed):
    py = tabu.solve(inst, seed=seed, timeout_s=TIMEOUT_S, max_iters_per_k=2000)
    cpp = run("tabu", inst, seed, extra=["--max-iters-per-k", "2000"])
    check(inst, cpp)
    assert cpp.assignment == py.assignment
    assert cpp.nodes == py.nodes and cpp.seed == seed


def test_timeouts_return_valid_schedules():
    inst = generate_instance(60, 300, 0.3, seed=0)
    bt = bench.run_cpp("backtracking", inst, 0, 0.0)
    tb = bench.run_cpp("tabu", inst, 0, 0.0)
    for res in (bt, tb):
        check(inst, res)
        assert res.status in {Status.TIMEOUT, Status.OPTIMAL}


@pytest.mark.parametrize("name", ["backtracking", "tabu"])
def test_oversized_exam_is_an_error(name):
    with pytest.raises(RuntimeError):
        run(name, Instance(1, 1, ((0,), (0,))))
