"""Instance dataclass, text-format loader and saver, and conflict graph construction.

Text format (whitespace-separated non-negative integers, line breaks are not
significant, so it can be read with a plain token reader):

    n_exams n_students capacity
    k e_1 ... e_k          (repeated n_students times, exam ids are 0-based)

Each student record lists the exams the student is enrolled in.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path


class Status(StrEnum):
    """Outcome of a solver run."""

    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    TIMEOUT = "TIMEOUT"


@dataclass(frozen=True)
class Result:
    """Common solver result. On TIMEOUT the assignment is the best schedule found so far."""

    assignment: tuple[int, ...]
    slots_used: int
    runtime_s: float
    nodes: int | None
    status: Status
    seed: int | None


@dataclass(frozen=True)
class Instance:
    """Exam scheduling instance: exams 0..n_exams-1, student enrollments, slot capacity."""

    n_exams: int
    capacity: int
    students: tuple[tuple[int, ...], ...]

    def __post_init__(self) -> None:
        if self.n_exams < 0 or self.capacity < 0:
            raise ValueError("n_exams and capacity must be non-negative")
        for exams in self.students:
            if len(set(exams)) != len(exams):
                raise ValueError(f"student enrolled twice in the same exam: {exams}")
            for e in exams:
                if not 0 <= e < self.n_exams:
                    raise ValueError(f"exam id {e} out of range 0..{self.n_exams - 1}")

    @property
    def n_students(self) -> int:
        return len(self.students)

    @cached_property
    def sizes(self) -> tuple[int, ...]:
        """Exam size = number of students enrolled in the exam."""
        counts = [0] * self.n_exams
        for exams in self.students:
            for e in exams:
                counts[e] += 1
        return tuple(counts)

    @cached_property
    def adjacency(self) -> tuple[frozenset[int], ...]:
        """Conflict graph: exams e and f are adjacent iff they share a student."""
        adj: list[set[int]] = [set() for _ in range(self.n_exams)]
        for exams in self.students:
            for i, e in enumerate(exams):
                for f in exams[i + 1 :]:
                    adj[e].add(f)
                    adj[f].add(e)
        return tuple(frozenset(a) for a in adj)

    @property
    def n_edges(self) -> int:
        return sum(len(a) for a in self.adjacency) // 2

    @property
    def density(self) -> float:
        """Fraction of exam pairs that conflict (0 for fewer than two exams)."""
        pairs = self.n_exams * (self.n_exams - 1) // 2
        return self.n_edges / pairs if pairs else 0.0


def format_instance(inst: Instance) -> str:
    """Serialize an instance to the text format."""
    lines = [f"{inst.n_exams} {inst.n_students} {inst.capacity}"]
    lines += [" ".join(map(str, (len(s), *s))) for s in inst.students]
    return "\n".join(lines) + "\n"


def parse_instance(text: str) -> Instance:
    """Parse the text format; raises ValueError on malformed or truncated input."""
    tokens = iter(text.split())

    def take() -> int:
        try:
            return int(next(tokens))
        except StopIteration:
            raise ValueError("unexpected end of instance data") from None

    n_exams, n_students, capacity = take(), take(), take()
    students = tuple(tuple(take() for _ in range(take())) for _ in range(n_students))
    if next(tokens, None) is not None:
        raise ValueError("trailing data after last student record")
    return Instance(n_exams, capacity, students)


def save_instance(inst: Instance, path: str | Path) -> None:
    """Write an instance to a file in the text format."""
    Path(path).write_text(format_instance(inst), encoding="utf-8", newline="\n")


def load_instance(path: str | Path) -> Instance:
    """Read an instance from a file in the text format."""
    return parse_instance(Path(path).read_text(encoding="utf-8"))


def from_edges(
    n_exams: int, edges: Sequence[tuple[int, int]], capacity: int | None = None
) -> Instance:
    """Build an instance whose conflict graph is the given edge set.

    Every distinct edge becomes one student enrolled in its two endpoints.
    Without an explicit capacity the capacity is the total enrollment, so H2
    never binds and the problem is plain graph coloring.
    """
    unique = sorted({(min(u, v), max(u, v)) for u, v in edges if u != v})
    students = tuple(unique)
    cap = 2 * len(unique) if capacity is None else capacity
    return Instance(n_exams, cap, students)
