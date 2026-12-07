"""Small graphs with known chromatic number, used as test instances."""

from examsched.instance import Instance, from_edges


def cycle(n: int) -> Instance:
    return from_edges(n, [(i, (i + 1) % n) for i in range(n)])


def complete(n: int) -> Instance:
    return from_edges(n, [(i, j) for i in range(n) for j in range(i + 1, n)])


def petersen() -> Instance:
    outer = [(i, (i + 1) % 5) for i in range(5)]
    spokes = [(i, i + 5) for i in range(5)]
    inner = [(5 + i, 5 + (i + 2) % 5) for i in range(5)]
    return from_edges(10, outer + spokes + inner)


def myciel(k: int) -> Instance:
    """Mycielski graph M_k: triangle-free with chromatic number k (M_2 = K2, M_3 = C5)."""
    n, edges = 2, [(0, 1)]
    for _ in range(k - 2):
        shadow = [(u + n, v) for u, v in edges] + [(u, v + n) for u, v in edges]
        apex = 2 * n
        hub = [(i + n, apex) for i in range(n)]
        n, edges = 2 * n + 1, edges + shadow + hub
    return from_edges(n, edges)


# (name, factory, chromatic number)
KNOWN = [
    ("C5", lambda: cycle(5), 3),
    ("C6", lambda: cycle(6), 2),
    ("C7", lambda: cycle(7), 3),
    ("K5", lambda: complete(5), 5),
    ("K6", lambda: complete(6), 6),
    ("petersen", petersen, 3),
    ("myciel3", lambda: myciel(3), 3),
    ("myciel4", lambda: myciel(4), 4),
]
