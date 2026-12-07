"""Optional simulated annealing solver.

Same scheme as tabu.py (start from DSATUR, remove a slot, search for zero
violations with fixed K, repeat) but a fixed-K run is a Metropolis walk: pick
a violating exam and a random other slot, accept the move if it does not
increase the cost or with probability exp(-delta / T). T cools geometrically
from START_TEMP to END_TEMP over the iteration budget of one run.
"""

from __future__ import annotations

import math
import random
import time

from examsched.instance import Instance, Result
from examsched.tabu import (
    DEFAULT_MAX_ITERS_PER_K,
    DEFAULT_TIMEOUT_S,
    TIME_CHECK_MASK,
    Coloring,
    SearchTimeout,
    descend,
)

START_TEMP = 0.6
END_TEMP = 0.05


def _anneal_attempt(col: Coloring, rng: random.Random, deadline: float, max_iters: int) -> bool:
    """Fixed-K annealing run; True when a schedule with zero violations is reached."""
    if col.k < 2:
        return col.cost == 0
    cooling = (END_TEMP / START_TEMP) ** (1.0 / max(max_iters, 1))
    temp = START_TEMP
    for _ in range(max_iters):
        if col.cost == 0:
            return True
        col.iters += 1
        if col.iters & TIME_CHECK_MASK == 0 and time.perf_counter() > deadline:
            raise SearchTimeout
        e = rng.choice(col.candidates())
        b = rng.randrange(col.k - 1)
        b += b >= col.slot[e]  # uniform over the other slots
        d = col.delta(e, b)
        if d <= 0 or rng.random() < math.exp(-d / temp):
            col.move(e, b)
        temp *= cooling
    return col.cost == 0


def solve(
    inst: Instance,
    seed: int = 0,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    max_iters_per_k: int = DEFAULT_MAX_ITERS_PER_K,
) -> Result:
    """Minimize the number of slots with simulated annealing; never worse than DSATUR."""
    return descend(inst, seed, timeout_s, max_iters_per_k, _anneal_attempt)
