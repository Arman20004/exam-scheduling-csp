# Exam Scheduling as a Constraint Satisfaction Problem

Advanced Algorithmics, UFAR 2026-2027, individual final assignment.

Exams are assigned to timeslots so that no student has two exams in the same slot, no slot exceeds a seating
capacity, and the number of slots used is as small as possible. The problem is modeled as a CSP and solved
with

- an **exact** solver: backtracking with MRV, degree tiebreak, forward checking, optional AC-3, symmetry
  breaking and branch and bound (each speedup can be switched off for ablation);
- **incomplete** solvers: tabu search and simulated annealing, both starting from DSATUR;
- constructive heuristics: DSATUR and largest-degree-first;
- **reference models**: a MILP (PuLP with CBC) and an OR-Tools CP-SAT model;
- a C++17 port of the backtracking solver and of tabu search.

Every schedule from every solver is checked by an independent validator (`validator.py`), which reads only the
raw enrollments. A benchmark runner and plotting code produce the CSV files, figures and tables of the
report.

## Model (core version)

- Variables: one slot `x_e` in `{0..K-1}` per exam `e`.
- H1 (conflict): exams that share a student take different slots.
- H2 (capacity): the total size of the exams in a slot is at most the slot capacity.
- Objective: minimize the number of distinct slots used.

Without H2 this is graph coloring of the conflict graph, hence NP-hard. The full formulation, the reduction and
the algorithms are in the report, `report/report.pdf`.

## Install

Python 3.11 or newer is required. Create and activate a virtual environment, then install the package with the
development tools.

```
python -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows (PowerShell)
.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
```

The C++ solvers need a C++17 compiler and CMake (release build, `-O3`; `/O2` on MSVC):

```
cmake -S cpp -B cpp/build -DCMAKE_BUILD_TYPE=Release
cmake --build cpp/build
```

The report needs a LaTeX distribution with `pdflatex` (and `latexmk` for the build command below); no BibTeX run is needed.

## Run the tests

```
ruff check .
pytest
```

The tests of the C++ solvers are skipped when the programs are not built.

## Instance file format

A plain stream of whitespace-separated non-negative integers. Line breaks carry no meaning, so a C++ reader can
use `std::cin >> x` throughout.

```
n_exams n_students capacity
k e_1 ... e_k        one record per student, repeated n_students times
```

Exam ids are 0-based. A student record is its length `k` followed by the `k` distinct exams the student takes
(`k` may be 0). Exam size is the number of records that list the exam; two exams conflict when some record lists
both. Example with 4 exams, 3 students and capacity 10:

```
4 3 10
2 0 1
2 1 2
1 3
```

DIMACS `.col` files are loaded through `examsched.generator.load_dimacs`. Each distinct edge becomes a two-exam
student and the capacity is set to the total enrollment, so H2 never binds and the instance is plain graph
coloring.

The generator `generate_instance(n_exams, n_students, density, seed)` picks the number of exams per student so
that the expected fraction of conflicting exam pairs matches `density`. The achieved value is
`Instance.density` and can fall short when the student count is too small for the target. The default capacity
is a quarter of the total enrollment, and at least the largest exam.

## Use the solvers

```python
from examsched.generator import generate_instance
from examsched.backtracking import solve, Options
from examsched import tabu
from examsched.validator import validate

inst = generate_instance(n_exams=50, n_students=500, density=0.2, seed=1)
exact = solve(inst, Options(), timeout_s=60)  # status OPTIMAL or TIMEOUT
heuristic = tabu.solve(inst, seed=1, timeout_s=60)  # status FEASIBLE, OPTIMAL or TIMEOUT
assert validate(inst, exact.assignment, claimed_slots=exact.slots_used).ok
```

Every solver returns the same `Result`: assignment, slots used, runtime, nodes (or iterations), status
(`OPTIMAL`, `FEASIBLE`, `TIMEOUT`) and seed.

- `examsched.backtracking.solve(instance, Options(...), timeout_s)` takes one flag per speedup (`mrv`,
  `degree_tiebreak`, `forward_checking`, `ac3`, `symmetry_breaking`, `branch_and_bound`). `ac3` is off by
  default and implies forward checking. The DSATUR schedule is the initial upper bound. On timeout the best
  schedule found so far is returned with status `TIMEOUT`.
- `examsched.tabu.solve` and `examsched.anneal.solve` remove one slot at a time and search with a fixed number
  of slots for a schedule without violations. Violations of both H1 and H2 count in the cost. The status is
  `OPTIMAL` only when the lower bound is reached.
- `examsched.milp.solve` builds the `x[e,t]`, `y[t]` model and solves it with CBC; `examsched.milp.solve_cpsat`
  solves the same problem with CP-SAT. The bundled Windows CBC binary can hang when given a thread option, so
  none is set.

## C++ solvers

`cpp/` holds C++17 versions of the exact solver and of tabu search. They read the instance format above and
print one JSON object with the same fields as the Python `Result`:

```
{"assignment": [0, 1, ...], "slots_used": 3, "runtime_s": 0.0012, "nodes": 23, "status": "OPTIMAL", "seed": null}
```

```
cpp/build/backtracking instance.txt --timeout 60 [--no-mrv] [--no-degree-tiebreak] \
    [--no-forward-checking] [--ac3] [--no-symmetry-breaking] [--no-branch-and-bound]
cpp/build/tabu instance.txt --seed 1 --timeout 60 [--max-iters-per-k 100000]
```

The ports follow the Python code step by step: backtracking visits the same nodes, and tabu search reproduces
Python's random number generator, so the same seed gives the same schedule. The tests check this.
`examsched.bench.run_cpp` runs the programs from Python and validates their output like any other solver.

## Run the benchmarks

```
python -m examsched.bench hardware     # results/hardware.json
python -m examsched.bench smoke        # short run and time estimate for the full run
python -m examsched.bench run          # main benchmark, resumes if interrupted
python -m examsched.bench cpp          # C++ solvers on the same instances
python -m examsched.bench ablation     # backtracking with each speedup toggled
python -m examsched.bench sweep        # density sweep
python -m examsched.bench dimacs       # coloring instances with known optimum
python -m examsched.plots              # figures and tables from results/*.csv
```

The protocol (sizes 20 to 1000 exams, three densities, 60 s timeout for every solver, 5 instance seeds, 10 run
seeds for randomized solvers, skip rule for exact solvers) is described in the report and recorded in
`results/hardware.json`. Runs append to the CSV files and resume where they stopped.

## Report

The final technical report is `report/report.pdf`, with its figures in `report/figures/`.
`python -m examsched.plots` writes the figures to `results/` and copies the ones the report uses into
`report/figures/`. The numbers in the report come from `results/hardware.json`, the CSV files and
`results/tables.md`.

## Results summary

Measured on one machine (see `results/hardware.json`) with a 60 s timeout; details are in the report and in
`results/tables.md`.

- All 2826 recorded schedules pass the validator. Backtracking and the MILP agree on all 35 instances on which
  both proved optimality.
- The Python backtracking solver proves the optimum for every instance up to 50 exams at all three densities, and
  up to 100 exams on sparse instances.
- On the 36 instances with a proven optimum, tabu search reaches it in 80.3 % of runs (mean gap 4.7 %),
  annealing in 38.3 %, DSATUR on 22.2 % of instances.
- With every speedup switched off, backtracking finishes only 12 of 21 ablation runs, and the finished runs take
  a median of about 1000 times longer than with the full solver.
- The C++ ports return the same results as Python, with a median speedup of 10.6 for backtracking and 73 for tabu
  search.

The main run is complete up to 200 exams. It is partial at 500 exams, and 1000 exams were measured on sparse
instances only. Most of the main run used three parallel processes, so runtimes are approximate.

## Repository layout

```
README.md  LICENSE  pyproject.toml  .gitignore
.github/workflows/ci.yml       ruff, C++ build and pytest on push and pull request
src/examsched/
  instance.py                  Instance, Result, text format, conflict graph
  generator.py                 seeded random instances, DIMACS loader, Mycielski graphs
  validator.py                 independent checker for H1, H2 and the slot count
  greedy.py                    DSATUR and largest-degree-first
  backtracking.py              exact solver with switchable speedups
  tabu.py  anneal.py           incomplete solvers
  milp.py                      MILP (CBC) and CP-SAT models
  bench.py                     benchmark runner and hardware record
  plots.py                     figures and tables from the CSV files
cpp/                           CMakeLists.txt, common.hpp, backtracking.cpp, tabu.cpp
tests/                         pytest suite
benchmarks/                    small DIMACS coloring files with known optimum
results/                       hardware.json, CSV files, figures, tables.md (Markdown tables)
report/                        report.pdf and figures/
```

## License

MIT, see `LICENSE`.
