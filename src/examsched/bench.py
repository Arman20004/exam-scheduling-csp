"""Benchmark runner that writes CSV files under results/.

Commands (python -m examsched.bench <command>):

  hardware   record CPU, cores, RAM, OS and package versions in hardware.json
  smoke      short run on small sizes, then print the estimated time of the full run
  run        main benchmark: sizes x densities, writes runs_<density>.csv
  ablation   backtracking with each speedup toggled, on instances it can finish
  dimacs     coloring instances with known optimum (Mycielski graphs)
  sweep      fine density sweep for the hardest-density analysis
  cpp        the C++ backtracking and tabu on the same instances, writes runs_cpp_<density>.csv
             (build first: cmake -S cpp -B cpp/build && cmake --build cpp/build)

Protocol: the per-run timeout is the same for every solver. Deterministic solvers
(DSATUR, largest-degree-first, backtracking, MILP) run on several instance seeds
per (n, density) cell; randomized solvers (tabu, annealing) also run with several
run seeds per instance. Skip rule: if an exact solver times out on every instance
of a cell, larger n of the same density are recorded as TIMEOUT without running
(column skipped = 1). Every result goes through the validator. Runs are sequential
so timings are not disturbed. Rows are appended as the run goes, so an interrupted
run resumes where it stopped.
"""

from __future__ import annotations

import argparse
import csv
import importlib.metadata as metadata
import json
import math
import multiprocessing as mp
import os
import platform
import queue
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from examsched import anneal, backtracking, greedy, tabu
from examsched.backtracking import Options
from examsched.generator import (
    DEFAULT_CAPACITY_FRACTION,
    generate_instance,
    load_dimacs,
    mycielski,
)
from examsched.instance import Instance, Result, Status, format_instance, parse_instance
from examsched.validator import validate

RESULTS_DIR = Path("results")
DIMACS_DIR = Path("benchmarks") / "dimacs"

SIZES = (20, 50, 100, 200, 500, 1000)
DENSITIES = {"sparse": 0.05, "medium": 0.20, "dense": 0.50}
STUDENTS_PER_EXAM = 10
INSTANCE_SEEDS = 5
RUN_SEEDS = 10
TIMEOUT_S = 60.0
SEED_BASE = 20260000

GREEDY = ("dsatur", "ldf")
DETERMINISTIC = (*GREEDY, "backtracking", "milp")
RANDOMIZED = ("tabu", "anneal")
EXACT = ("backtracking", "milp")
SOLVERS = DETERMINISTIC + RANDOMIZED


@dataclass(frozen=True)
class SolverSet:
    """Solvers of one benchmark stage and the stem of its CSV files."""

    deterministic: tuple[str, ...]
    randomized: tuple[str, ...]
    exact: tuple[str, ...]
    stem: str


PYTHON_SOLVERS = SolverSet(DETERMINISTIC, RANDOMIZED, EXACT, "runs")
CPP_SOLVERS = SolverSet(("backtracking_cpp",), ("tabu_cpp",), ("backtracking_cpp",), "runs_cpp")
CPP_BUILD_DIR = Path("cpp") / "build"
CPP_GRACE_S = 15.0  # extra wall time before a stalled C++ process is killed

MILP_GRACE_S = 15.0  # extra wall time before a stalled MILP child process is killed
MILP_MAX_ROWS = 2_000_000  # larger models cannot be built within the timeout
ABLATION_MAX_N = 100
ABLATION_PER_CELL = 3
SWEEP_SIZES = (30, 50)
SWEEP_DENSITIES = tuple(round(0.05 * i, 2) for i in range(1, 20))
SMOKE_SIZES = (20, 50, 100, 200)
SMOKE_INSTANCE_SEEDS = 2
SMOKE_RUN_SEEDS = 2
SMOKE_TIMEOUT_S = 10.0
DIMACS_MYCIEL = (3, 4, 5, 6)  # file myciel<j> has chromatic number j + 1

RUN_FIELDS = [
    "instance", "n", "density_label", "density_target", "density_actual", "n_edges",
    "capacity", "inst_seed", "solver", "run_seed", "status", "slots_used", "runtime_s",
    "nodes", "valid", "skipped", "note",
]  # fmt: skip
ABLATION_FIELDS = [
    "instance", "n", "density_label", "inst_seed", "config", "status", "slots_used",
    "runtime_s", "nodes", "valid",
]  # fmt: skip
DIMACS_FIELDS = [
    "instance", "n", "n_edges", "known_optimum", "solver", "run_seed", "status",
    "slots_used", "runtime_s", "nodes", "valid", "skipped", "note",
]  # fmt: skip
SWEEP_FIELDS = [
    "n", "density_target", "density_actual", "inst_seed", "status", "slots_used",
    "runtime_s", "nodes", "valid",
]  # fmt: skip

ABLATION_CONFIGS: dict[str, Options] = {
    "full": Options(),
    "no_mrv": Options(mrv=False),
    "no_degree_tiebreak": Options(degree_tiebreak=False),
    "no_forward_checking": Options(forward_checking=False),
    "no_symmetry_breaking": Options(symmetry_breaking=False),
    "no_branch_and_bound": Options(branch_and_bound=False),
    "with_ac3": Options(ac3=True),
    "bound_only": Options(
        mrv=False, degree_tiebreak=False, forward_checking=False, symmetry_breaking=False
    ),
}
EMPTY_CELLS = {
    "status": Status.TIMEOUT.value,
    "slots_used": "",
    "runtime_s": "",
    "nodes": "",
    "valid": "",
}


# ---------------------------------------------------------------- CSV helpers


def load_rows(path: Path) -> list[dict[str, str]]:
    """Rows of a CSV file as dicts of strings; empty list if the file does not exist."""
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def append_row(path: Path, fields: list[str], row: dict) -> None:
    """Append one row, writing the header first if the file is new."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if new:
            writer.writeheader()
        writer.writerow(row)


def fmt(value: float | None) -> str:
    """Compact text for a float cell; empty for None."""
    return "" if value is None else f"{value:.6g}"


# ------------------------------------------------------------------- hardware


def _run_text(cmd: list[str], timeout: float = 30.0) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return (out.stdout or out.stderr).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _cpu_model() -> str | None:
    system = platform.system()
    try:
        if system == "Windows":
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            )
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        if system == "Linux":
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
        if system == "Darwin":
            return _run_text(["sysctl", "-n", "machdep.cpu.brand_string"])
    except (OSError, ImportError):
        pass
    return platform.processor() or None


def _physical_cores() -> int | None:
    system = platform.system()
    if system == "Windows":
        cmd = "(Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum"
        text = _run_text(["powershell", "-NoProfile", "-Command", cmd])
    elif system == "Darwin":
        text = _run_text(["sysctl", "-n", "hw.physicalcpu"])
    else:
        text = _run_text(["lscpu", "-p=CORE,SOCKET"])
        if text:
            text = str(len({ln for ln in text.splitlines() if not ln.startswith("#")}))
    try:
        return int(text) if text else None
    except ValueError:
        return None


def _ram_gb() -> float | None:
    system = platform.system()
    try:
        if system == "Windows":
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [  # noqa: RUF012
                    ("length", ctypes.c_ulong),
                    ("load", ctypes.c_ulong),
                    ("total_phys", ctypes.c_ulonglong),
                    ("avail_phys", ctypes.c_ulonglong),
                    ("total_page", ctypes.c_ulonglong),
                    ("avail_page", ctypes.c_ulonglong),
                    ("total_virt", ctypes.c_ulonglong),
                    ("avail_virt", ctypes.c_ulonglong),
                    ("avail_ext", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.length = ctypes.sizeof(MemoryStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))  # type: ignore[attr-defined]
            return round(status.total_phys / 2**30, 1)
        if system == "Linux":
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal"):
                    return round(int(line.split()[1]) / 2**20, 1)
        if system == "Darwin":
            text = _run_text(["sysctl", "-n", "hw.memsize"])
            return round(int(text) / 2**30, 1) if text else None
    except (OSError, ValueError):
        pass
    return None


def _cbc_version() -> str | None:
    try:
        import pulp

        path = pulp.PULP_CBC_CMD(msg=False).path
    except (ImportError, AttributeError):
        return None
    text = _run_text([path, "-quit"], timeout=20.0) or ""
    for line in text.splitlines():
        if "Version" in line:
            return line.split(":", 1)[-1].strip()
    return None


def _cpp_build_info() -> dict:
    """Compiler, version and release flags of the C++ build, read from its CMake files."""
    info: dict = {"compiler_id": None, "compiler_version": None, "build_type": None,
                  "release_flags": None, "driver": None}  # fmt: skip
    cache = CPP_BUILD_DIR / "CMakeCache.txt"
    if not cache.exists():
        return info
    for line in cache.read_text(encoding="utf-8", errors="replace").splitlines():
        key, _, value = line.partition("=")
        if key.startswith("CMAKE_CXX_COMPILER:"):
            info["driver"] = Path(value.split(";")[0]).name  # the directory is not recorded
        elif key.startswith("CMAKE_BUILD_TYPE:"):
            info["build_type"] = value
        elif key.startswith("CMAKE_CXX_FLAGS_RELEASE:"):
            info["release_flags"] = value
    for f in CPP_BUILD_DIR.glob("CMakeFiles/*/CMakeCXXCompiler.cmake"):
        text = f.read_text(encoding="utf-8", errors="replace")
        for key, name in (("compiler_id", "CMAKE_CXX_COMPILER_ID"),
                          ("compiler_version", "CMAKE_CXX_COMPILER_VERSION"),
                          ("driver_args", "CMAKE_CXX_COMPILER_ARG1")):  # fmt: skip
            m = re.search(rf'set\({name} "([^"]*)"\)', text)
            if m:
                info[key] = m.group(1)
    return info


def detect_hardware() -> dict:
    """Describe the machine and the software; compile flags stay null until a C++ build exists."""
    packages: dict[str, str | None] = {}
    for name in (
        "numpy",
        "pandas",
        "matplotlib",
        "pulp",
        "ortools",
        "pytest",
        "ruff",
        "ziglang",
        "cmake",
    ):
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = None
    compilers: dict[str, str | None] = {}
    for name in ("g++", "clang++", "cl", "cmake"):
        path = shutil.which(name)
        if path and name != "cl":
            text = _run_text([path, "--version"])
            compilers[name] = text.splitlines()[0] if text else path
        else:
            compilers[name] = path
    return {
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "cpu_model": _cpu_model(),
        "logical_cores": os.cpu_count(),
        "physical_cores": _physical_cores(),
        "ram_gb": _ram_gb(),
        "os": platform.platform(),
        "machine": platform.machine(),
        "python": {
            "version": platform.python_version(),
            "implementation": platform.python_implementation(),
        },
        "packages": packages,
        "cbc_version": _cbc_version(),
        "cpp": {"compilers_on_path": compilers, "build": _cpp_build_info()},
        "benchmark": {
            "timeout_s": TIMEOUT_S,
            "sizes": list(SIZES),
            "densities": DENSITIES,
            "students_per_exam": STUDENTS_PER_EXAM,
            "instance_seeds": INSTANCE_SEEDS,
            "run_seeds": RUN_SEEDS,
            "milp_max_rows": MILP_MAX_ROWS,
            "capacity_fraction_of_total_enrollment": DEFAULT_CAPACITY_FRACTION,
        },
        "solver_parameters": {
            "backtracking": {
                "clique_starts": backtracking.CLIQUE_STARTS,
                "timeout_check_every_nodes": backtracking.TIMEOUT_CHECK_MASK + 1,
            },
            "tabu": {
                "tenure_random_range": tabu.TENURE_RANGE,
                "tenure_cost_factor": tabu.TENURE_COST_FACTOR,
                "max_iterations_per_k": tabu.DEFAULT_MAX_ITERS_PER_K,
                "timeout_check_every_iterations": tabu.TIME_CHECK_MASK + 1,
            },
            "anneal": {"start_temperature": anneal.START_TEMP, "end_temperature": anneal.END_TEMP},
        },
    }


# ------------------------------------------------------------------ one run


@dataclass
class Config:
    """Benchmark parameters; the defaults are the protocol values."""

    out_dir: Path = RESULTS_DIR
    sizes: tuple[int, ...] = SIZES
    densities: tuple[str, ...] = tuple(DENSITIES)
    inst_seeds: int = INSTANCE_SEEDS
    run_seeds: int = RUN_SEEDS
    timeout_s: float = TIMEOUT_S
    log: bool = field(default=True, repr=False)


def make_instance(n: int, density: str, inst_seed: int) -> Instance:
    """Deterministic benchmark instance for a cell and instance seed."""
    dens_index = list(DENSITIES).index(density)
    seed = SEED_BASE + 1000 * n + 100 * dens_index + inst_seed
    return generate_instance(n, STUDENTS_PER_EXAM * n, DENSITIES[density], seed)


def _milp_child(text: str, timeout_s: float, out: mp.Queue) -> None:
    """Worker process: solve with CBC and send back the schedule."""
    from examsched import milp

    res = milp.solve(parse_instance(text), timeout_s=timeout_s)
    out.put((list(res.assignment), res.slots_used, res.runtime_s, res.status.value))


def run_milp_guarded(inst: Instance, timeout_s: float) -> Result:
    """Run the MILP in a child process that is killed if it outlives the timeout.

    Model building is not covered by CBC's own time limit and the solver binary can
    stall, so the parent enforces the limit. A killed run has no schedule.
    """
    ctx = mp.get_context("spawn")
    out: mp.Queue = ctx.Queue()
    proc = ctx.Process(target=_milp_child, args=(format_instance(inst), timeout_s, out))
    start = time.perf_counter()
    proc.start()
    try:
        assignment, slots, runtime, status = out.get(timeout=timeout_s + MILP_GRACE_S)
        proc.join()
        return Result(tuple(assignment), slots, runtime, None, Status(status), None)
    except queue.Empty:
        proc.kill()
        proc.join()
        return Result((), -1, time.perf_counter() - start, None, Status.TIMEOUT, None)


def cpp_exe(name: str) -> Path:
    """Path of a built C++ solver (set EXAMSCHED_CPP_DIR to use another build directory)."""
    base = Path(os.environ.get("EXAMSCHED_CPP_DIR", CPP_BUILD_DIR))
    path = (base / name).with_suffix(".exe" if sys.platform == "win32" else "")
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found; build it with: cmake -S cpp -B cpp/build "
            "-DCMAKE_BUILD_TYPE=Release && cmake --build cpp/build"
        )
    return path.resolve()


def run_cpp(
    name: str, inst: Instance, run_seed: int, timeout_s: float, extra: Sequence[str] = ()
) -> Result:
    """Run a C++ solver ("backtracking" or "tabu") on an instance and parse its JSON Result.

    Extra command-line flags (for example "--ac3") are passed through. The instance goes
    through a temporary file in the shared text format. The process
    is killed if it outlives the timeout plus a grace period; a killed run has no schedule.
    """
    args = [str(cpp_exe(name)), "", "--timeout", str(timeout_s), *extra]
    if name == "tabu":
        args += ["--seed", str(run_seed)]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "instance.txt"
        path.write_text(format_instance(inst), encoding="utf-8", newline="\n")
        args[1] = str(path)
        start = time.perf_counter()
        try:
            proc = subprocess.run(
                args, capture_output=True, text=True, timeout=timeout_s + CPP_GRACE_S, check=False
            )
        except subprocess.TimeoutExpired:
            return Result((), -1, time.perf_counter() - start, None, Status.TIMEOUT, None)
    if proc.returncode != 0:
        raise RuntimeError(f"{name} failed: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    return Result(
        tuple(data["assignment"]), data["slots_used"], data["runtime_s"], data["nodes"],
        Status(data["status"]), data["seed"],
    )  # fmt: skip


def milp_rows(inst: Instance) -> int:
    """Rough constraint count of the MILP, used to skip models too large to build."""
    return (inst.n_edges + inst.n_exams) * greedy.dsatur(inst).slots_used


def run_solver(name: str, inst: Instance, run_seed: int, timeout_s: float) -> Result:
    """Dispatch to a solver by name."""
    if name == "dsatur":
        return greedy.dsatur(inst)
    if name == "ldf":
        return greedy.largest_degree_first(inst)
    if name == "backtracking":
        return backtracking.solve(inst, timeout_s=timeout_s)
    if name == "milp":
        return run_milp_guarded(inst, timeout_s)
    if name == "backtracking_cpp":
        return run_cpp("backtracking", inst, run_seed, timeout_s)
    if name == "tabu_cpp":
        return run_cpp("tabu", inst, run_seed, timeout_s)
    if name == "tabu":
        return tabu.solve(inst, seed=run_seed, timeout_s=timeout_s)
    if name == "anneal":
        return anneal.solve(inst, seed=run_seed, timeout_s=timeout_s)
    raise ValueError(name)


def result_cells(inst: Instance, res: Result) -> dict:
    """Common result columns; the schedule is checked by the validator."""
    has_schedule = len(res.assignment) == inst.n_exams and res.slots_used >= 0
    valid = None
    if has_schedule:
        valid = validate(inst, res.assignment, claimed_slots=res.slots_used).ok
        if not valid:
            print(f"INVALID SCHEDULE on an instance with {inst.n_exams} exams", flush=True)
    return {
        "status": res.status.value,
        "slots_used": res.slots_used if has_schedule else "",
        "runtime_s": fmt(res.runtime_s),
        "nodes": "" if res.nodes is None else res.nodes,
        "valid": "" if valid is None else int(valid),
    }


# ----------------------------------------------------------------- main runs


def cell_all_timeout(rows: list[dict], n: int, solver: str) -> bool:
    """True if the solver has rows for size n and every one is a TIMEOUT."""
    cell = [r for r in rows if int(r["n"]) == n and r["solver"] == solver]
    return bool(cell) and all(r["status"] == Status.TIMEOUT.value for r in cell)


def run_density(cfg: Config, density: str, solvers: SolverSet = PYTHON_SOLVERS) -> None:
    """Run the grid for one density, sizes in increasing order, appending to its CSV."""
    path = cfg.out_dir / f"{solvers.stem}_{density}.csv"
    rows = load_rows(path)
    done = {(r["instance"], r["solver"], int(r["run_seed"])) for r in rows}
    wanted = [(s, 0) for s in solvers.deterministic]
    wanted += [(s, k) for s in solvers.randomized for k in range(cfg.run_seeds)]

    def record(base: dict, solver: str, run_seed: int, cells: dict, note: str = "") -> None:
        row = {**base, "solver": solver, "run_seed": run_seed, "skipped": int(bool(note)),
               "note": note, **cells}  # fmt: skip
        append_row(path, RUN_FIELDS, row)
        rows.append({k: str(v) for k, v in row.items()})

    for n in cfg.sizes:
        dead = {
            s for s in solvers.exact for m in cfg.sizes if m < n and cell_all_timeout(rows, m, s)
        }
        for i in range(cfg.inst_seeds):
            label = f"n{n}_{density}_s{i}"
            todo = [(s, k) for s, k in wanted if (label, s, k) not in done]
            if not todo:
                continue
            inst = make_instance(n, density, i)
            base = {
                "instance": label, "n": n, "density_label": density,
                "density_target": DENSITIES[density], "density_actual": fmt(inst.density),
                "n_edges": inst.n_edges, "capacity": inst.capacity, "inst_seed": i,
            }  # fmt: skip
            too_large = ("milp", 0) in todo and milp_rows(inst) > MILP_MAX_ROWS
            for solver, run_seed in todo:
                note = ""
                if solver in dead:
                    note = f"skip rule: {solver} timed out on every instance of a smaller n"
                elif solver == "milp" and too_large:
                    note = f"model has more than {MILP_MAX_ROWS} rows"
                if note:
                    record(base, solver, run_seed, EMPTY_CELLS, note)
                    continue
                res = run_solver(solver, inst, run_seed, cfg.timeout_s)
                record(base, solver, run_seed, result_cells(inst, res))
                if cfg.log:
                    print(f"{label} {solver} seed={run_seed} {res.status.value} "
                          f"slots={res.slots_used} {res.runtime_s:.2f}s", flush=True)  # fmt: skip


# ------------------------------------------------------------- other stages


def run_ablation(cfg: Config) -> None:
    """Backtracking with each speedup toggled, on instances the full solver finished."""
    path = cfg.out_dir / "ablation.csv"
    done = {(r["instance"], r["config"]) for r in load_rows(path)}
    for density in cfg.densities:
        rows = load_rows(cfg.out_dir / f"runs_{density}.csv")
        for n in (m for m in cfg.sizes if m <= ABLATION_MAX_N):
            seeds = sorted(
                int(r["inst_seed"])
                for r in rows
                if int(r["n"]) == n and r["solver"] == "backtracking"
                and r["status"] == Status.OPTIMAL.value
            )[:ABLATION_PER_CELL]  # fmt: skip
            for i in seeds:
                label = f"n{n}_{density}_s{i}"
                inst = make_instance(n, density, i)
                for name, opts in ABLATION_CONFIGS.items():
                    if (label, name) in done:
                        continue
                    res = backtracking.solve(inst, opts, timeout_s=cfg.timeout_s)
                    row = {"instance": label, "n": n, "density_label": density, "inst_seed": i,
                           "config": name, **result_cells(inst, res)}  # fmt: skip
                    append_row(path, ABLATION_FIELDS, row)
                    print(f"ablation {label} {name} {res.status.value} {res.nodes} nodes "
                          f"{res.runtime_s:.2f}s", flush=True)  # fmt: skip


def prepare_dimacs() -> list[tuple[str, int]]:
    """Write the Mycielski coloring files and return (path, chromatic number) pairs."""
    DIMACS_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for j in DIMACS_MYCIEL:
        n, edges = mycielski(j + 1)
        path = DIMACS_DIR / f"myciel{j}.col"
        lines = [f"c Mycielski graph, chromatic number {j + 1}", f"p edge {n} {len(edges)}"]
        lines += [f"e {u + 1} {v + 1}" for u, v in sorted(edges)]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        out.append((str(path), j + 1))
    return out


def run_dimacs(cfg: Config) -> None:
    """All solvers on the coloring instances, whose optimum is known."""
    path = cfg.out_dir / "dimacs.csv"
    done = {(r["instance"], r["solver"], int(r["run_seed"])) for r in load_rows(path)}
    for file, chi in prepare_dimacs():
        label = Path(file).stem
        inst = load_dimacs(file)
        base = {"instance": label, "n": inst.n_exams, "n_edges": inst.n_edges, "known_optimum": chi}
        for solver in SOLVERS:
            for run_seed in range(cfg.run_seeds if solver in RANDOMIZED else 1):
                if (label, solver, run_seed) in done:
                    continue
                if solver == "milp" and milp_rows(inst) > MILP_MAX_ROWS:
                    cells = {**EMPTY_CELLS, "skipped": 1, "note": "model too large"}
                else:
                    res = run_solver(solver, inst, run_seed, cfg.timeout_s)
                    cells = {**result_cells(inst, res), "skipped": 0, "note": ""}
                    print(f"{label} {solver} seed={run_seed} {res.status.value} "
                          f"slots={res.slots_used} (known {chi})", flush=True)  # fmt: skip
                row = {**base, "solver": solver, "run_seed": run_seed, **cells}
                append_row(path, DIMACS_FIELDS, row)


def run_sweep(cfg: Config) -> None:
    """Backtracking over a fine grid of densities at fixed n, to locate the hardest density."""
    path = cfg.out_dir / "density_sweep.csv"
    done = {(int(r["n"]), float(r["density_target"]), int(r["inst_seed"])) for r in load_rows(path)}
    for n in SWEEP_SIZES:
        for dens in SWEEP_DENSITIES:
            for i in range(cfg.inst_seeds):
                if (n, dens, i) in done:
                    continue
                seed = SEED_BASE + 500_000 + 1000 * n + int(dens * 100) * 10 + i
                inst = generate_instance(n, STUDENTS_PER_EXAM * n, dens, seed)
                res = backtracking.solve(inst, timeout_s=cfg.timeout_s)
                row = {"n": n, "density_target": dens, "density_actual": fmt(inst.density),
                       "inst_seed": i, **result_cells(inst, res)}  # fmt: skip
                append_row(path, SWEEP_FIELDS, row)
                print(f"sweep n={n} d={dens} s={i} {res.status.value} {res.nodes} nodes "
                      f"{res.runtime_s:.2f}s", flush=True)  # fmt: skip


# ---------------------------------------------------------- smoke + estimate


def estimate_full_run(smoke_rows: list[dict], cfg: Config) -> dict[str, dict[str, float]]:
    """Extrapolate smoke timings to the full protocol; seconds per solver.

    Expected: the mean smoke runtime per (solver, density, n), where a smoke timeout
    counts as a full-protocol timeout. Sizes beyond the measured ones use a power-law
    through the last two measured sizes (the full timeout if the last one timed out).
    Worst case: every non-greedy run uses the whole timeout. For exact solvers both
    estimates stop after the first all-timeout cell (skip rule).
    """
    full = cfg.timeout_s
    expected: dict[str, float] = dict.fromkeys(SOLVERS, 0.0)
    worst: dict[str, float] = dict.fromkeys(SOLVERS, 0.0)
    measured_sizes = sorted({int(r["n"]) for r in smoke_rows})
    for density in DENSITIES:
        for solver in SOLVERS:
            runs = (cfg.run_seeds if solver in RANDOMIZED else 1) * cfg.inst_seeds
            mean_t: dict[int, float] = {}
            all_timeout: dict[int, bool] = {}
            for n in measured_sizes:
                cell = [r for r in smoke_rows if int(r["n"]) == n and r["solver"] == solver
                        and r["density_label"] == density and r["skipped"] == "0"]  # fmt: skip
                if cell:
                    times = [
                        full if r["status"] == "TIMEOUT" else float(r["runtime_s"]) for r in cell
                    ]
                    mean_t[n] = statistics.fmean(times)
                    all_timeout[n] = all(r["status"] == "TIMEOUT" for r in cell)
            known = sorted(mean_t)
            stop_expected = stop_worst = False
            for n in cfg.sizes:
                if n in mean_t:
                    t = mean_t[n]
                elif not known or all_timeout[known[-1]]:
                    t = full
                else:
                    last = known[-1]
                    slope = 1.0
                    if len(known) >= 2 and mean_t[known[-2]] > 0 and mean_t[last] > 0:
                        ratio = mean_t[last] / mean_t[known[-2]]
                        slope = max(1.0, math.log(ratio) / math.log(last / known[-2]))
                    t = min(full, mean_t[last] * (n / last) ** slope)
                if solver in GREEDY:
                    expected[solver] += runs * t
                    continue
                if not stop_expected:
                    expected[solver] += runs * t
                    stop_expected = solver in EXACT and t >= 0.99 * full
                if not stop_worst:
                    worst[solver] += runs * full
                    stop_worst = solver in EXACT and any(
                        all_timeout.get(m, False) for m in known if m <= n
                    )
    return {"expected_s": expected, "worst_s": worst}


def run_smoke(cfg: Config) -> None:
    """Short run on small sizes, then print the estimate for the full protocol."""
    with tempfile.TemporaryDirectory() as tmp:
        small = Config(Path(tmp), SMOKE_SIZES, cfg.densities, SMOKE_INSTANCE_SEEDS,
                       SMOKE_RUN_SEEDS, SMOKE_TIMEOUT_S, log=False)  # fmt: skip
        start = time.perf_counter()
        for density in small.densities:
            run_density(small, density)
            print(f"smoke {density} done", flush=True)
        smoke_s = time.perf_counter() - start
        rows = [r for d in small.densities for r in load_rows(small.out_dir / f"runs_{d}.csv")]
    invalid = sum(r["valid"] == "0" for r in rows)
    est = estimate_full_run(rows, cfg)
    print(f"\nsmoke: {len(rows)} runs in {smoke_s / 60:.1f} min, invalid schedules: {invalid}")
    print(f"\nEstimated full run ({cfg.inst_seeds} instance seeds, {cfg.run_seeds} run seeds, "
          f"{cfg.timeout_s:.0f} s timeout, sequential):")  # fmt: skip
    print(f"{'solver':14s}{'expected h':>12s}{'worst case h':>14s}")
    for s in SOLVERS:
        print(f"{s:14s}{est['expected_s'][s] / 3600:12.2f}{est['worst_s'][s] / 3600:14.2f}")
    exp, wor = sum(est["expected_s"].values()), sum(est["worst_s"].values())
    print(f"{'main run':14s}{exp / 3600:12.2f}{wor / 3600:14.2f}")
    abl = len(DENSITIES) * ABLATION_PER_CELL * 2 * len(ABLATION_CONFIGS)
    swp = len(SWEEP_SIZES) * len(SWEEP_DENSITIES) * cfg.inst_seeds
    print(f"also: ablation up to {abl} runs (worst case {abl * cfg.timeout_s / 3600:.1f} h), "
          f"density sweep up to {swp} runs (worst case {swp * cfg.timeout_s / 3600:.1f} h), "
          "dimacs small")  # fmt: skip


# --------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="examsched.bench")
    parser.add_argument(
        "command", choices=["hardware", "smoke", "run", "ablation", "dimacs", "sweep", "cpp"]
    )
    parser.add_argument("--out-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--sizes", type=int, nargs="+", default=list(SIZES))
    parser.add_argument("--densities", nargs="+", default=list(DENSITIES), choices=list(DENSITIES))
    parser.add_argument("--inst-seeds", type=int, default=INSTANCE_SEEDS)
    parser.add_argument("--run-seeds", type=int, default=RUN_SEEDS)
    parser.add_argument("--timeout", type=float, default=TIMEOUT_S)
    parser.add_argument(
        "--jobs", type=int, default=1, help="one process per density; timings get noisier"
    )
    args = parser.parse_args(argv)
    cfg = Config(args.out_dir, tuple(args.sizes), tuple(args.densities), args.inst_seeds,
                 args.run_seeds, args.timeout)  # fmt: skip

    if args.command == "hardware":
        cfg.out_dir.mkdir(parents=True, exist_ok=True)
        path = cfg.out_dir / "hardware.json"
        path.write_text(json.dumps(detect_hardware(), indent=2) + "\n", encoding="utf-8")
        print(f"wrote {path}")
    elif args.command == "smoke":
        run_smoke(cfg)
    elif args.command == "run":
        if args.jobs > 1 and len(cfg.densities) > 1:
            procs = []
            for d in cfg.densities:
                cmd = [sys.executable, "-m", "examsched.bench", "run", "--densities", d,
                       "--out-dir", str(cfg.out_dir), "--inst-seeds", str(cfg.inst_seeds),
                       "--run-seeds", str(cfg.run_seeds), "--timeout", str(cfg.timeout_s),
                       "--sizes", *map(str, cfg.sizes)]  # fmt: skip
                procs.append(subprocess.Popen(cmd))
            for p in procs:
                p.wait()
        else:
            for d in cfg.densities:
                run_density(cfg, d)
    elif args.command == "ablation":
        run_ablation(cfg)
    elif args.command == "dimacs":
        run_dimacs(cfg)
    elif args.command == "sweep":
        run_sweep(cfg)
    elif args.command == "cpp":
        for d in cfg.densities:
            run_density(cfg, d, CPP_SOLVERS)


if __name__ == "__main__":
    main()
