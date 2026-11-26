"""Domain entities: Student and StudentRecord (one exam mark)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from config import GRADE_BANDS, MAX_MARKS_LIMIT, PASS_MARK


def grade_for(pct: float) -> str:
    """Letter grade for a percentage."""
    for cutoff, label in GRADE_BANDS:
        if pct >= cutoff:
            return label
    return "F"


def status_for(pct: float) -> str:
    return "PASS" if pct >= PASS_MARK else "FAIL"


@dataclass(frozen=True)
class Student:
    """A student entity. The student table is keyed by ``student_id``."""

    student_id: str
    student_name: str


@dataclass(frozen=True)
class StudentRecord:
    """One mark for one student in one subject and exam. Immutable and self-validating."""

    student_id: str
    student_name: str
    subject: str
    marks_obtained: float
    max_marks: float
    exam_type: str
    date_recorded: str

    def __post_init__(self) -> None:
        if not (math.isfinite(self.max_marks) and 0 < self.max_marks <= MAX_MARKS_LIMIT):
            raise ValueError(f"max_marks must be between 0 and {MAX_MARKS_LIMIT:g}")
        if not (math.isfinite(self.marks_obtained) and 0 <= self.marks_obtained <= self.max_marks):
            raise ValueError(f"marks_obtained must be between 0 and {self.max_marks:g}")

    @property
    def key(self) -> tuple[str, str, str]:
        """Identity of a record: one mark per student, subject and exam."""
        return (self.student_id.lower(), self.subject.lower(), self.exam_type.lower())

    @property
    def percentage(self) -> float:
        return round((self.marks_obtained / self.max_marks) * 100, 2)

    @property
    def grade(self) -> str:
        return grade_for(self.percentage)

    @property
    def status(self) -> str:
        return status_for(self.percentage)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StudentRecord:
        today = datetime.now().strftime("%Y-%m-%d")
        return cls(
            student_id=str(data["student_id"]).strip().upper(),
            student_name=" ".join(str(data["student_name"]).split()),
            subject=" ".join(str(data["subject"]).split()).title(),
            marks_obtained=float(data["marks_obtained"]),
            max_marks=float(data["max_marks"]),
            exam_type=" ".join(str(data["exam_type"]).split()).title(),
            date_recorded=str(data.get("date_recorded") or today).strip(),
        )
