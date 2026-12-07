"""Exact solver: MRV, degree tiebreak, forward checking, optional AC-3, symmetry breaking, B&B.

The search assigns one slot per exam. Slot domains are bitmasks (bit t set
means slot t is still possible). The DSATUR schedule gives the initial upper
bound, a clique and a capacity argument give a lower bound, and the search
looks for schedules with strictly fewer slots than the incumbent until it
either proves none exists or hits the lower bound.

Every speedup can be switched off through Options, which is what the
ablation study uses:

- mrv: branch on the exam with the fewest legal slots. Off: fixed order.
- degree_tiebreak: break ties by larger conflict degree. With mrv off this
  makes the fixed order largest-degree-first.
- forward_checking: keep domains and prune neighbors (and slots that can no
  longer take an exam by capacity) after each assignment, failing on an empty
  domain. Off: legal slots are recomputed from assigned neighbors on demand,
  so a conflict is only noticed when the exam is selected.
- ac3: after forward checking, propagate singleton domains through the
  conflict graph with a queue. For the constraint x_e != x_f, revising e
  against f prunes only when D(f) is a single value, so this is exactly AC-3
  on this constraint. It needs maintained domains and therefore also enables
  forward checking.
- symmetry_breaking: slots are interchangeable, so an exam may use only an
  already opened slot or the next new one (restricted growth).
- branch_and_bound: one search that keeps going after a solution and
  tightens the bound. Off: a decision search for K = best - 1 slots that is
  restarted from scratch after each improvement.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass

from examsched.greedy import check_feasible, compact_slots, dsatur
from examsched.instance import Instance, Result, Status

DEFAULT_TIMEOUT_S = 60.0
TIMEOUT_CHECK_MASK = 0xFF  # check the clock every 256 nodes
CLIQUE_STARTS = 20  # number of start vertices for the greedy clique bound
RECURSION_MARGIN = 1000


@dataclass(frozen=True)
class Options:
    """Switches for the individual speedups. ac3 is off by default."""

    mrv: bool = True
    degree_tiebreak: bool = True
    forward_checking: bool = True
    ac3: bool = False
    symmetry_breaking: bool = True
    branch_and_bound: bool = True


class _Timeout(Exception):
    pass


class _Stop(Exception):
    """Search finished: lower bound reached, or first solution in decision mode."""


def greedy_clique(inst: Instance) -> list[int]:
    """A large clique found greedily; its exams need pairwise distinct slots."""
    adj = inst.adjacency
    order = sorted(range(inst.n_exams), key=lambda e: (-len(adj[e]), e))
    best: list[int] = order[:1]
    for start in order[:CLIQUE_STARTS]:
        clique = [start]
        cand = set(adj[start])
        while cand:
            v = max(cand, key=lambda x: (len(adj[x] & cand), -x))
            clique.append(v)
            cand &= adj[v]
        if len(clique) > len(best):
            best = clique
    return best


def greedy_clique_size(inst: Instance) -> int:
    """Size of the greedy clique; any clique needs that many distinct slots."""
    return len(greedy_clique(inst))


def lower_bound(inst: Instance) -> int:
    """Max of the clique bound and the capacity bound ceil(total size / capacity)."""
    total = sum(inst.sizes)
    cap_bound = -(-total // inst.capacity) if inst.capacity else 0
    return max(greedy_clique_size(inst), cap_bound, 1 if inst.n_exams else 0)


class _Search:
    """Depth-first search state for one run of the solver."""

    def __init__(self, inst: Instance, opts: Options, deadline: float, best_slots: int, lb: int):
        self.n = inst.n_exams
        self.adj = [tuple(sorted(a)) for a in inst.adjacency]
        self.size = inst.sizes
        self.cap = inst.capacity
        self.opts = opts
        self.use_domains = opts.forward_checking or opts.ac3
        self.deadline = deadline
        self.lb = lb
        self.best_slots = best_slots
        self.best_assign: list[int] | None = None
        self.nodes = 0
        degree = [len(a) for a in self.adj]
        self.degree = degree
        if opts.mrv:
            self.order: list[int] = []
        elif opts.degree_tiebreak:
            self.order = sorted(range(self.n), key=lambda e: (-degree[e], e))
        else:
            self.order = list(range(self.n))
        self.reset(best_slots - 1)

    def reset(self, limit: int) -> None:
        """Clear the partial schedule and allow only slots 0..limit-1."""
        self.assign = [-1] * self.n
        self.load = [0] * max(limit, 1)
        self.used = 0  # number of opened slots (max slot + 1)
        self.limit_mask = (1 << limit) - 1
        self.doms = [self.limit_mask] * self.n

    def _legal(self, e: int) -> int:
        """Slots allowed for e given assigned neighbors and capacity (no stored domains)."""
        mask = self.limit_mask
        for f in self.adj[e]:
            t = self.assign[f]
            if t >= 0:
                mask &= ~(1 << t)
        for t in range(min(self.used, len(self.load))):
            if self.load[t] + self.size[e] > self.cap:
                mask &= ~(1 << t)
        return mask

    def _effective(self, e: int) -> int:
        """Branching domain of e: legal slots, restricted by symmetry breaking."""
        mask = (self.doms[e] & self.limit_mask) if self.use_domains else self._legal(e)
        if self.opts.symmetry_breaking:
            mask &= (1 << (self.used + 1)) - 1
        return mask

    def _select(self, depth: int) -> tuple[int, int]:
        """Pick the next exam and its branching domain; an empty domain is a dead end."""
        if not self.opts.mrv:
            e = self.order[depth]
            return e, self._effective(e)
        best_e, best_mask, best_key = -1, 0, None
        for e in range(self.n):
            if self.assign[e] >= 0:
                continue
            mask = self._effective(e)
            count = mask.bit_count()
            if count == 0:
                return e, 0
            key = (count, -self.degree[e]) if self.opts.degree_tiebreak else (count,)
            if best_key is None or key < best_key:
                best_e, best_mask, best_key = e, mask, key
        return best_e, best_mask

    def _prune(self, g: int, bits: int, trail: list[tuple[int, int]], queue: list[int]) -> bool:
        """Remove slot bits from D(g); False on wipeout. Singletons are queued for AC-3."""
        old = self.doms[g]
        if not old & bits:
            return True
        trail.append((g, old))
        new = old & ~bits
        self.doms[g] = new
        live = new & self.limit_mask
        if live == 0:
            return False
        if self.opts.ac3 and live & (live - 1) == 0:
            queue.append(g)
        return True

    def _propagate(self, e: int, t: int, trail: list[tuple[int, int]]) -> bool:
        """Forward checking after e := t, then optional AC-3 on singleton domains."""
        bit = 1 << t
        queue: list[int] = []
        for f in self.adj[e]:
            if self.assign[f] < 0 and not self._prune(f, bit, trail, queue):
                return False
        # Slot t is now fuller: drop it from exams that no longer fit.
        room = self.cap - self.load[t]
        for g in range(self.n):
            if self.assign[g] < 0 and self.size[g] > room and not self._prune(g, bit, trail, queue):
                return False
        while queue:
            f = queue.pop()
            if self.assign[f] >= 0:
                continue
            value = self.doms[f] & self.limit_mask
            for g in self.adj[f]:
                if self.assign[g] < 0 and not self._prune(g, value, trail, queue):
                    return False
        return True

    def _record(self) -> None:
        """Store a complete schedule as the new incumbent and tighten the bound."""
        slots = len(set(self.assign))
        self.best_assign = list(self.assign)
        self.best_slots = slots
        if slots <= self.lb:
            raise _Stop
        if not self.opts.branch_and_bound:
            raise _Stop
        self.limit_mask = (1 << (slots - 1)) - 1

    def dfs(self, depth: int) -> None:
        """Extend the partial schedule by one exam, trying its slots in increasing order."""
        if self.used > self.limit_mask.bit_length():
            return  # the bound shrank after a solution; this partial schedule is now too wide
        self.nodes += 1
        if (self.nodes - 1) & TIMEOUT_CHECK_MASK == 0 and time.perf_counter() > self.deadline:
            raise _Timeout
        if depth == self.n:
            self._record()
            return
        e, mask = self._select(depth)
        size = self.size[e]
        while mask:
            low = mask & -mask
            mask ^= low
            if not low & self.limit_mask:
                break  # the bound shrank after a solution; higher slots are out too
            t = low.bit_length() - 1
            prev_used = self.used
            trail: list[tuple[int, int]] = []
            self.assign[e] = t
            self.load[t] += size
            self.used = max(self.used, t + 1)
            if not self.use_domains or self._propagate(e, t, trail):
                self.dfs(depth + 1)
            for g, old in reversed(trail):
                self.doms[g] = old
            self.used = prev_used
            self.load[t] -= size
            self.assign[e] = -1


def solve(
    inst: Instance,
    options: Options | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    seed: int | None = None,
) -> Result:
    """Minimize the number of slots exactly.

    Returns OPTIMAL when optimality is proven, or TIMEOUT with the best
    schedule found so far (at worst the DSATUR schedule). The search is
    deterministic; seed is only echoed in the result.
    """
    start = time.perf_counter()
    opts = options or Options()
    check_feasible(inst)
    incumbent = dsatur(inst)
    best_assign = list(incumbent.assignment)
    best_slots = incumbent.slots_used
    lb = lower_bound(inst)
    nodes = 0
    status = Status.OPTIMAL
    sys.setrecursionlimit(max(sys.getrecursionlimit(), inst.n_exams + RECURSION_MARGIN))
    deadline = start + timeout_s
    if best_slots > lb:
        search = _Search(inst, opts, deadline, best_slots, lb)
        try:
            while True:
                try:
                    search.dfs(0)
                    break  # search space exhausted: the best schedule found is optimal
                except _Stop:
                    if search.best_slots <= lb or opts.branch_and_bound:
                        break
                    search.reset(search.best_slots - 1)  # decision mode: restart with tighter K
        except _Timeout:
            status = Status.TIMEOUT
        if search.best_assign is not None:
            best_assign, best_slots = search.best_assign, search.best_slots
        nodes = search.nodes
    assignment = compact_slots(best_assign)
    return Result(
        assignment=assignment,
        slots_used=len(set(assignment)),
        runtime_s=time.perf_counter() - start,
        nodes=nodes,
        status=status,
        seed=seed,
    )
