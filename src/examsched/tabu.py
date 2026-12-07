"""Incomplete solver: TabuCol-style tabu search with decreasing number of slots.

Starting from the DSATUR schedule, the solver removes one slot, then searches
with a fixed number of slots K for a schedule with zero violations. A state
may break H1 (two conflicting exams in one slot) and H2 (slot over capacity);
its cost is the number of conflicting exam pairs plus the total overload in
students. A move re-assigns one violating exam to another slot. The best
non-tabu move is taken; undoing a move is tabu for a random tenure that grows
with the cost, unless the move beats the best cost seen in this run
(aspiration). When K slots succeed the search continues with K - 1, and it
stops when a run fails, the time is up, or the lower bound is reached.

The Coloring state and the descend loop are shared with anneal.py.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Sequence

from examsched.backtracking import lower_bound
from examsched.greedy import check_feasible, compact_slots, dsatur
from examsched.instance import Instance, Result, Status

DEFAULT_TIMEOUT_S = 60.0
DEFAULT_MAX_ITERS_PER_K = 100_000
TENURE_RANGE = 10  # random part of the tabu tenure
TENURE_COST_FACTOR = 0.6  # tenure grows with the current cost
TIME_CHECK_MASK = 0x3F  # check the clock every 64 iterations


class SearchTimeout(Exception):
    """Raised inside a fixed-K search when the wall-clock limit is reached."""


class Coloring:
    """Schedule over K slots that may violate H1 and H2, with incremental cost."""

    def __init__(self, inst: Instance, k: int, assignment: Sequence[int]):
        self.n = inst.n_exams
        self.k = k
        self.adj = [tuple(a) for a in inst.adjacency]
        self.size = inst.sizes
        self.cap = inst.capacity
        self.slot = list(assignment)
        self.iters = 0
        self.gamma = [[0] * k for _ in range(self.n)]  # neighbors of e in each slot
        self.load = [0] * k
        for e in range(self.n):
            self.load[self.slot[e]] += self.size[e]
            for f in self.adj[e]:
                self.gamma[e][self.slot[f]] += 1
        self.conflicts = sum(self.gamma[e][self.slot[e]] for e in range(self.n)) // 2
        self.overload = sum(self._over(t) for t in self.load)

    def _over(self, load: int) -> int:
        return max(0, load - self.cap)

    @property
    def cost(self) -> int:
        return self.conflicts + self.overload

    def delta(self, e: int, b: int) -> int:
        """Change in cost if exam e moves to slot b."""
        a, s = self.slot[e], self.size[e]
        la, lb = self.load[a], self.load[b]
        d = self.gamma[e][b] - self.gamma[e][a]
        return d + self._over(la - s) - self._over(la) + self._over(lb + s) - self._over(lb)

    def move(self, e: int, b: int) -> None:
        """Move exam e to slot b and update all counters."""
        a, s = self.slot[e], self.size[e]
        self.conflicts += self.gamma[e][b] - self.gamma[e][a]
        self.overload -= self._over(self.load[a]) + self._over(self.load[b])
        self.load[a] -= s
        self.load[b] += s
        self.overload += self._over(self.load[a]) + self._over(self.load[b])
        for f in self.adj[e]:
            self.gamma[f][a] -= 1
            self.gamma[f][b] += 1
        self.slot[e] = b

    def candidates(self) -> list[int]:
        """Exams that take part in a conflict or sit in an overloaded slot."""
        full = {t for t, load in enumerate(self.load) if load > self.cap}
        return [e for e in range(self.n) if self.gamma[e][self.slot[e]] > 0 or self.slot[e] in full]


Attempt = Callable[[Coloring, random.Random, float, int], bool]


def _drop_last_slot(
    inst: Instance, assignment: Sequence[int], k: int, rng: random.Random
) -> Coloring:
    """Coloring with k slots: exams of slot k go to their cheapest slot, in random order."""
    displaced = [e for e, t in enumerate(assignment) if t >= k]
    col = Coloring(inst, k, [t if t < k else 0 for t in assignment])
    rng.shuffle(displaced)
    for e in displaced:
        best = min(range(k), key=lambda b: (col.delta(e, b), rng.random()))
        col.move(e, best)
    return col


def descend(
    inst: Instance,
    seed: int,
    timeout_s: float,
    max_iters_per_k: int,
    attempt: Attempt,
) -> Result:
    """Shared outer loop: start from DSATUR and lower K while the attempt succeeds.

    Status is OPTIMAL if the lower bound is reached, TIMEOUT if the clock ran
    out, and FEASIBLE if a fixed-K run used up its iterations (no optimality
    claim). Result.nodes holds the total number of search iterations.
    """
    start = time.perf_counter()
    deadline = start + timeout_s
    check_feasible(inst)
    rng = random.Random(seed)
    incumbent = dsatur(inst)
    best = incumbent.assignment
    k = incumbent.slots_used
    lb = lower_bound(inst)
    iters = 0
    status = Status.FEASIBLE
    while k > lb:
        col = _drop_last_slot(inst, best, k - 1, rng)
        try:
            solved = attempt(col, rng, deadline, max_iters_per_k)
        except SearchTimeout:
            iters += col.iters
            status = Status.TIMEOUT
            break
        iters += col.iters
        if not solved:
            break
        best = compact_slots(col.slot)
        k = len(set(best))
    if k <= lb:
        status = Status.OPTIMAL
    return Result(
        assignment=tuple(best),
        slots_used=len(set(best)),
        runtime_s=time.perf_counter() - start,
        nodes=iters,
        status=status,
        seed=seed,
    )


def _tabu_attempt(col: Coloring, rng: random.Random, deadline: float, max_iters: int) -> bool:
    """Fixed-K tabu search; True when a schedule with zero violations is reached."""
    if col.k < 2:
        return col.cost == 0
    tabu_until = [[0] * col.k for _ in range(col.n)]
    best_cost = col.cost
    for it in range(1, max_iters + 1):
        if col.cost == 0:
            return True
        col.iters += 1
        if col.iters & TIME_CHECK_MASK == 0 and time.perf_counter() > deadline:
            raise SearchTimeout
        cands = col.candidates()
        best_delta = 0
        moves: list[tuple[int, int]] = []
        for e in cands:
            a = col.slot[e]
            for b in range(col.k):
                if b == a:
                    continue
                d = col.delta(e, b)
                if tabu_until[e][b] > it and col.cost + d >= best_cost:
                    continue  # tabu and no aspiration
                if not moves or d < best_delta:
                    best_delta, moves = d, [(e, b)]
                elif d == best_delta:
                    moves.append((e, b))
        if not moves:
            e = rng.choice(cands)
            moves = [(e, rng.choice([b for b in range(col.k) if b != col.slot[e]]))]
        e, b = rng.choice(moves)
        a = col.slot[e]
        col.move(e, b)
        tenure = rng.randrange(TENURE_RANGE) + int(TENURE_COST_FACTOR * col.cost)
        tabu_until[e][a] = it + 1 + tenure
        best_cost = min(best_cost, col.cost)
    return col.cost == 0


def solve(
    inst: Instance,
    seed: int = 0,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    max_iters_per_k: int = DEFAULT_MAX_ITERS_PER_K,
) -> Result:
    """Minimize the number of slots with tabu search; never worse than DSATUR."""
    return descend(inst, seed, timeout_s, max_iters_per_k, _tabu_attempt)
