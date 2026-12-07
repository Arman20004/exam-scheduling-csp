"""MILP model solved with PuLP/CBC, and an optional OR-Tools CP-SAT reference.

Both models use the slot set {0..K-1} with K the DSATUR slot count, which is
always enough. The formulation is written out in report/report.pdf.

Symmetry breaking (slots are interchangeable): the exams of a greedy clique
are fixed to slots 0..c-1, and slots are opened in order, y[t] >= y[t+1].
Both are valid because any optimal schedule can be relabeled to satisfy them.
"""

from __future__ import annotations

import time

import pulp

from examsched.backtracking import greedy_clique
from examsched.greedy import check_feasible, compact_slots, dsatur
from examsched.instance import Instance, Result, Status

DEFAULT_TIMEOUT_S = 60.0


def _clique_aligned_start(assignment: tuple[int, ...], clique: list[int]) -> list[int]:
    """Relabel a schedule so clique exam i sits in slot i (valid start for the model)."""
    slot_of = {assignment[e]: i for i, e in enumerate(clique)}
    nxt = len(clique)
    for t in sorted(set(assignment)):
        if t not in slot_of:
            slot_of[t] = nxt
            nxt += 1
    return [slot_of[t] for t in assignment]


def solve(
    inst: Instance,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    seed: int | None = None,
) -> Result:
    """Minimize the number of slots with the x[e,t], y[t] model and CBC.

    If CBC finds no schedule in time, the DSATUR schedule is returned with status
    TIMEOUT. nodes is None: CBC does not report it. No warm start is given: on
    Windows PuLP can only pass one by leaving solver files in the working directory.
    The thread option is not set: with it the bundled Windows CBC binary can hang
    and ignore its time limit. CBC's default is a single thread.
    """
    start = time.perf_counter()
    check_feasible(inst)
    n = inst.n_exams
    if n == 0:
        return Result((), 0, 0.0, None, Status.OPTIMAL, seed)
    greedy = dsatur(inst)
    k = greedy.slots_used
    clique = greedy_clique(inst)
    slots, exams = range(k), range(n)
    edges = [(e, f) for e in exams for f in inst.adjacency[e] if e < f]

    prob = pulp.LpProblem("exam_scheduling", pulp.LpMinimize)
    x = pulp.LpVariable.dicts("x", (exams, slots), cat=pulp.LpBinary)
    y = pulp.LpVariable.dicts("y", slots, cat=pulp.LpBinary)
    prob += pulp.lpSum(y[t] for t in slots)
    for e in exams:
        prob += pulp.lpSum(x[e][t] for t in slots) == 1  # each exam gets one slot
    for e, f in edges:
        for t in slots:
            prob += x[e][t] + x[f][t] <= y[t]  # H1, strengthened by y
    for t in slots:
        prob += pulp.lpSum(inst.sizes[e] * x[e][t] for e in exams) <= inst.capacity * y[t]  # H2
        for e in exams:
            prob += x[e][t] <= y[t]
    for t in range(k - 1):
        prob += y[t] >= y[t + 1]  # slots are opened in order
    for i, e in enumerate(clique):
        prob += x[e][i] == 1  # clique exams take distinct slots, fixed by symmetry

    solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=timeout_s, warmStart=False)
    prob.solve(solver)

    values = {e: [t for t in slots if (x[e][t].value() or 0) > 0.5] for e in exams}
    if prob.sol_status in (pulp.LpSolutionOptimal, pulp.LpSolutionIntegerFeasible) and all(
        len(v) == 1 for v in values.values()
    ):
        assignment = compact_slots([values[e][0] for e in exams])
        proven = prob.sol_status == pulp.LpSolutionOptimal
    else:
        assignment, proven = greedy.assignment, False
    return Result(
        assignment=tuple(assignment),
        slots_used=len(set(assignment)),
        runtime_s=time.perf_counter() - start,
        nodes=None,
        status=Status.OPTIMAL if proven else Status.TIMEOUT,
        seed=seed,
    )


def solve_cpsat(
    inst: Instance,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    seed: int | None = None,
) -> Result:
    """Optional reference: the same model in OR-Tools CP-SAT (single worker).

    Integer variable per exam, not-equal constraints on conflicts, boolean
    channeling for the capacity sums, and the number of slots as 1 + the
    largest slot index. nodes is the solver's branch count.
    """
    from ortools.sat.python import cp_model

    start = time.perf_counter()
    check_feasible(inst)
    n = inst.n_exams
    if n == 0:
        return Result((), 0, 0.0, 0, Status.OPTIMAL, seed)
    greedy = dsatur(inst)
    k = greedy.slots_used
    clique = greedy_clique(inst)

    model = cp_model.CpModel()
    slot = [model.NewIntVar(0, k - 1, f"slot_{e}") for e in range(n)]
    on = [[model.NewBoolVar(f"on_{e}_{t}") for t in range(k)] for e in range(n)]
    for e in range(n):
        model.AddExactlyOne(on[e])
        model.Add(slot[e] == sum(t * on[e][t] for t in range(k)))
        for f in inst.adjacency[e]:
            if e < f:
                model.Add(slot[e] != slot[f])
    for t in range(k):
        model.Add(sum(inst.sizes[e] * on[e][t] for e in range(n)) <= inst.capacity)
    for i, e in enumerate(clique):
        model.Add(slot[e] == i)
    top = model.NewIntVar(0, k - 1, "top")
    model.AddMaxEquality(top, slot)
    model.Minimize(top)
    hint = _clique_aligned_start(greedy.assignment, clique)
    for e in range(n):
        model.AddHint(slot[e], hint[e])

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = timeout_s
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = seed or 0
    status = solver.Solve(model)
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        assignment = compact_slots([solver.Value(slot[e]) for e in range(n)])
        proven = status == cp_model.OPTIMAL
    else:
        assignment, proven = greedy.assignment, False
    return Result(
        assignment=tuple(assignment),
        slots_used=len(set(assignment)),
        runtime_s=time.perf_counter() - start,
        nodes=int(solver.NumBranches()),
        status=Status.OPTIMAL if proven else Status.TIMEOUT,
        seed=seed,
    )
