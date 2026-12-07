"""Tests for the benchmark runner: skip rule, resume, validation and the estimate."""

from pathlib import Path

import pytest

from examsched import bench
from examsched.bench import Config, load_rows, run_density
from examsched.greedy import dsatur
from examsched.instance import Result, Status

TINY = {"sizes": (20, 30), "densities": ("sparse",), "inst_seeds": 2, "run_seeds": 2}


def cfg(tmp_path: Path, timeout: float = 5.0) -> Config:
    return Config(tmp_path, timeout_s=timeout, log=False, **TINY)


def test_every_row_is_valid_and_complete(tmp_path, quick_solvers):
    run_density(cfg(tmp_path), "sparse")
    rows = load_rows(tmp_path / "runs_sparse.csv")
    per_instance = len(bench.DETERMINISTIC) + len(bench.RANDOMIZED) * 2
    assert len(rows) == 2 * 2 * per_instance
    assert all(r["valid"] == "1" for r in rows)
    assert all(r["skipped"] == "0" for r in rows)


def test_skip_rule_marks_larger_sizes_and_resume_adds_nothing(tmp_path, monkeypatch):
    def fake(name, inst, run_seed, timeout_s):
        res = dsatur(inst)
        status = Status.TIMEOUT if name in bench.EXACT else Status.FEASIBLE
        return Result(res.assignment, res.slots_used, 1.0, None, status, None)

    monkeypatch.setattr(bench, "run_solver", fake)
    c = cfg(tmp_path)
    run_density(c, "sparse")
    rows = load_rows(tmp_path / "runs_sparse.csv")
    for solver in bench.EXACT:
        small = [r for r in rows if r["solver"] == solver and r["n"] == "20"]
        large = [r for r in rows if r["solver"] == solver and r["n"] == "30"]
        assert small and all(r["skipped"] == "0" for r in small)
        assert large and all(r["skipped"] == "1" and r["status"] == "TIMEOUT" for r in large)
        assert all("skip rule" in r["note"] for r in large)
    assert all(r["skipped"] == "0" for r in rows if r["solver"] in bench.RANDOMIZED)
    run_density(c, "sparse")  # resume: nothing left to do
    assert len(load_rows(tmp_path / "runs_sparse.csv")) == len(rows)


def test_instances_are_deterministic():
    a = bench.make_instance(20, "medium", 1)
    b = bench.make_instance(20, "medium", 1)
    assert a == b
    assert a != bench.make_instance(20, "medium", 2)


def test_hardware_description_has_the_required_fields():
    info = bench.detect_hardware()
    for key in ("cpu_model", "logical_cores", "ram_gb", "os", "python", "packages", "cpp"):
        assert key in info
    assert info["logical_cores"] >= 1
    assert "pulp" in info["packages"] and "ortools" in info["packages"]


def test_estimate_counts_the_protocol_runs(tmp_path):
    rows = [
        {"n": "20", "solver": s, "density_label": d, "skipped": "0", "status": "OPTIMAL",
         "runtime_s": "0.5"}
        for d in bench.DENSITIES
        for s in bench.SOLVERS
    ]  # fmt: skip
    est = bench.estimate_full_run(rows, Config(tmp_path, sizes=(20,)))
    # tabu: 3 densities x 5 instances x 10 run seeds x 0.5 s
    assert est["expected_s"]["tabu"] == pytest.approx(3 * 5 * 10 * 0.5)
    assert est["worst_s"]["tabu"] == pytest.approx(3 * 5 * 10 * bench.TIMEOUT_S)
    assert est["expected_s"]["backtracking"] == pytest.approx(3 * 5 * 0.5)


def test_dimacs_files_have_known_chromatic_number(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "DIMACS_DIR", tmp_path)
    files = bench.prepare_dimacs()
    assert [chi for _, chi in files] == [4, 5, 6, 7]
    from examsched.generator import load_dimacs

    inst = load_dimacs(files[0][0])
    assert inst.n_exams == 11 and inst.n_edges == 20
