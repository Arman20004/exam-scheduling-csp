"""Independent checker for conflicts (H1), capacity (H2) and slot count of a schedule.

This module reads only the raw enrollments of an instance. It does not use the
conflict graph, the generator or any solver code, so it can serve as an
unbiased oracle for every solver output.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from numbers import Integral

from examsched.instance import Instance


@dataclass
class ValidationReport:
    """Outcome of a check: the violations found and the recomputed slot count."""

    errors: list[str] = field(default_factory=list)
    slots_used: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors


def validate(
    inst: Instance,
    assignment: Sequence[int],
    claimed_slots: int | None = None,
    max_slots: int | None = None,
) -> ValidationReport:
    """Check a schedule (slot index per exam) against the instance.

    Checks: shape and slot range, H1 (no student has two exams in one slot),
    H2 (slot load at most capacity), and that claimed_slots, if given, equals
    the number of distinct slots actually used. If max_slots is given, every
    slot index must be below it.
    """
    report = ValidationReport()
    errs = report.errors

    if len(assignment) != inst.n_exams:
        errs.append(f"assignment has {len(assignment)} entries, expected {inst.n_exams}")
        return report
    bad = [e for e, t in enumerate(assignment) if not isinstance(t, Integral) or t < 0]
    if bad:
        errs.append(f"exams with a missing or negative slot: {bad}")
        return report
    if max_slots is not None:
        over = [e for e, t in enumerate(assignment) if t >= max_slots]
        if over:
            errs.append(f"exams outside slots 0..{max_slots - 1}: {over}")

    for sid, exams in enumerate(inst.students):
        seen: dict[int, int] = {}
        for e in exams:
            t = assignment[e]
            if t in seen:
                errs.append(f"H1: student {sid} has exams {seen[t]} and {e} in slot {t}")
            else:
                seen[t] = e

    load: dict[int, int] = defaultdict(int)
    for exams in inst.students:
        for e in exams:
            load[assignment[e]] += 1
    for t, total in sorted(load.items()):
        if total > inst.capacity:
            errs.append(f"H2: slot {t} has load {total} > capacity {inst.capacity}")

    report.slots_used = len(set(assignment))
    if claimed_slots is not None and claimed_slots != report.slots_used:
        errs.append(f"claimed {claimed_slots} slots but {report.slots_used} are used")
    return report
