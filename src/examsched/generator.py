"""Seeded random instance generator and loaders for DIMACS coloring files."""

from __future__ import annotations

import math
import random
from pathlib import Path

from examsched.instance import Instance, from_edges

# Default capacity as a fraction of total enrollment (sum of exam sizes).
DEFAULT_CAPACITY_FRACTION = 0.25
MIN_EXAMS_PER_STUDENT = 1


def exams_per_student(n_exams: int, n_students: int, density: float) -> float:
    """Mean enrollment per student that yields the target conflict density.

    A student with k exams makes a given pair conflict with probability
    q = k(k-1) / (n(n-1)). With m independent students the pair density is
    1 - (1-q)^m. Solving for q and then k gives the value below.
    """
    if density <= 0 or n_exams < 2:
        return float(MIN_EXAMS_PER_STUDENT)
    if density >= 1:
        return float(n_exams)
    q = 1.0 - (1.0 - density) ** (1.0 / max(n_students, 1))
    k = (1.0 + math.sqrt(1.0 + 4.0 * q * n_exams * (n_exams - 1))) / 2.0
    return min(max(k, MIN_EXAMS_PER_STUDENT), float(n_exams))


def generate_instance(
    n_exams: int,
    n_students: int,
    density: float,
    seed: int,
    capacity: int | None = None,
) -> Instance:
    """Random instance with approximately the requested conflict density.

    Each student picks k exams uniformly without replacement, where k is the
    floor or ceiling of the mean from exams_per_student (chosen at random so
    the mean is matched). The achieved density is available as Instance.density;
    it is close to the target when there are enough students and may fall short
    if the target is too high for the student count. Without an explicit
    capacity it is DEFAULT_CAPACITY_FRACTION of the total enrollment, but at
    least the largest exam so every exam fits in a slot.
    """
    if n_exams < 1 or n_students < 0:
        raise ValueError("need n_exams >= 1 and n_students >= 0")
    if not 0.0 <= density <= 1.0:
        raise ValueError("density must be in [0, 1]")
    rng = random.Random(seed)
    mean_k = exams_per_student(n_exams, n_students, density)
    low = math.floor(mean_k)
    frac = mean_k - low
    students = []
    for _ in range(n_students):
        k = min(low + (rng.random() < frac), n_exams)
        students.append(tuple(sorted(rng.sample(range(n_exams), k))))
    inst = Instance(n_exams, 0, tuple(students))
    if capacity is None:
        total = sum(inst.sizes)
        capacity = max(max(inst.sizes, default=0), math.ceil(DEFAULT_CAPACITY_FRACTION * total))
    return Instance(n_exams, capacity, inst.students)


def load_dimacs(path: str | Path, capacity: int | None = None) -> Instance:
    """Load a DIMACS graph-coloring file (.col) as an instance.

    Lines: 'c' comment, 'p edge N M' (or 'p col N M') header, 'e u v' edge with
    1-based vertices. Each edge becomes a two-exam student, see from_edges.
    """
    n_vertices = None
    edges: list[tuple[int, int]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if not parts or parts[0] == "c":
            continue
        if parts[0] == "p":
            n_vertices = int(parts[2])
        elif parts[0] == "e":
            edges.append((int(parts[1]) - 1, int(parts[2]) - 1))
    if n_vertices is None:
        raise ValueError("missing 'p' header line")
    return from_edges(n_vertices, edges, capacity)


def mycielski(k: int) -> tuple[int, list[tuple[int, int]]]:
    """Mycielski graph M_k as (n_vertices, edges): triangle-free, chromatic number k.

    M_2 is a single edge. Each step adds a shadow copy of every vertex and one
    apex joined to all shadows, which raises the chromatic number by one. The
    DIMACS file myciel<j> belongs to this family with k = j + 1.
    """
    n, edges = 2, [(0, 1)]
    for _ in range(k - 2):
        shadow = [(u + n, v) for u, v in edges] + [(u, v + n) for u, v in edges]
        apex = 2 * n
        hub = [(i + n, apex) for i in range(n)]
        n, edges = 2 * n + 1, edges + shadow + hub
    return n, edges
