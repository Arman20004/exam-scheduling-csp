"""Constructive heuristics: DSATUR and largest-degree-first.

Both place each exam in the lowest slot that has no conflicting exam and
enough spare capacity, opening a new slot when none fits. Since every exam
fits in an empty slot, the result is always feasible.
"""

from __future__ import annotations

import time
from collections.abc import Sequence

from examsched.instance import Instance, Result, Status


def check_feasible(inst: Instance) -> None:
    """Raise ValueError if some exam is larger than a slot, so no schedule exists."""
    for e, size in enumerate(inst.sizes):
        if size > inst.capacity:
            raise ValueError(f"exam {e} has size {size} > capacity {inst.capacity}")


def compact_slots(assignment: Sequence[int]) -> tuple[int, ...]:
    """Relabel slots to 0..k-1 in increasing order of the original labels."""
    rank = {t: i for i, t in enumerate(sorted(set(assignment)))}
    return tuple(rank[t] for t in assignment)


def _first_fit_slot(inst: Instance, e: int, slot: list[int], load: list[int]) -> int:
    """Lowest slot with no neighbor of e and room for e; len(load) means a new slot."""
    blocked = {slot[f] for f in inst.adjacency[e]}
    size = inst.sizes[e]
    for t, used in enumerate(load):
        if t not in blocked and used + size <= inst.capacity:
            return t
    return len(load)


def _place(inst: Instance, e: int, t: int, slot: list[int], load: list[int]) -> None:
    if t == len(load):
        load.append(0)
    slot[e] = t
    load[t] += inst.sizes[e]


def _result(inst: Instance, slot: list[int], start: float) -> Result:
    assignment = compact_slots(slot)
    return Result(
        assignment=assignment,
        slots_used=len(set(assignment)),
        runtime_s=time.perf_counter() - start,
        nodes=None,
        status=Status.FEASIBLE,
        seed=None,
    )


def dsatur(inst: Instance) -> Result:
    """DSATUR: always color next the exam with most distinct neighbor slots.

    Ties go to the exam with most uncolored neighbors, then to the lowest id.
    Runs in O(n^2 + m) and is exact on bipartite graphs, cycles and cliques.
    """
    start = time.perf_counter()
    check_feasible(inst)
    n = inst.n_exams
    slot = [-1] * n
    load: list[int] = []
    seen: list[set[int]] = [set() for _ in range(n)]
    uncolored_deg = [len(a) for a in inst.adjacency]
    todo = set(range(n))
    while todo:
        e = max(todo, key=lambda x: (len(seen[x]), uncolored_deg[x], -x))
        todo.remove(e)
        t = _first_fit_slot(inst, e, slot, load)
        _place(inst, e, t, slot, load)
        for f in inst.adjacency[e]:
            if slot[f] < 0:
                seen[f].add(t)
                uncolored_deg[f] -= 1
    return _result(inst, slot, start)


def largest_degree_first(inst: Instance) -> Result:
    """Welsh-Powell: first-fit in order of decreasing conflict degree (ties by id)."""
    start = time.perf_counter()
    check_feasible(inst)
    n = inst.n_exams
    slot = [-1] * n
    load: list[int] = []
    for e in sorted(range(n), key=lambda x: (-len(inst.adjacency[x]), x)):
        _place(inst, e, _first_fit_slot(inst, e, slot, load), slot, load)
    return _result(inst, slot, start)
