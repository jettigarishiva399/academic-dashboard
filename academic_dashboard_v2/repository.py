"""Repository: the single place that mutates records. Every change is saved transactionally."""
from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path

from config import JSON_PATH, LOGGER_NAME
from models import Student, StudentRecord
from storage import bulk_import_csv, import_csv_bytes, load_with_report, save_records
from validators import parse_finite_float

log = logging.getLogger(f"{LOGGER_NAME}.repository")


class RepositoryError(Exception):
    """Base class for domain-level errors raised by the repository."""


class DuplicateRecordError(RepositoryError):
    pass


class StudentConflictError(RepositoryError):
    pass


class RecordNotFoundError(RepositoryError):
    pass


class RecordRepository:
    def __init__(self, json_path: Path | str = JSON_PATH, csv_path: Path | str | None = None) -> None:
        self.json_path = Path(json_path)
        self.csv_path = Path(csv_path) if csv_path else self.json_path.with_suffix(".csv")
        self._records: list[StudentRecord] = []
        self.load_issues: list[str] = []
        self.reload()

    # ---- reading --------------------------------------------------------------------------
    def reload(self) -> None:
        self._records, self.load_issues = load_with_report(self.json_path)

    @property
    def records(self) -> list[StudentRecord]:
        return list(self._records)

    def students(self) -> list[Student]:
        seen: dict[str, str] = {}
        for rec in self._records:
            seen.setdefault(rec.student_id, rec.student_name)
        return [Student(k, v) for k, v in sorted(seen.items())]

    def subjects(self) -> list[str]:
        return sorted({r.subject for r in self._records})

    def name_for(self, student_id: str) -> str | None:
        return next((r.student_name for r in self._records if r.student_id == student_id.upper()), None)

    def search(self, keyword: str = "", status: str = "ALL", subject: str = "ALL") -> list[StudentRecord]:
        kw = keyword.strip().lower()
        found = self._records
        if kw:
            found = [r for r in found if kw in r.student_id.lower() or kw in r.student_name.lower()
                     or kw in r.subject.lower() or kw in r.exam_type.lower()]
        if status.upper() != "ALL":
            found = [r for r in found if r.status == status.upper()]
        if subject.upper() != "ALL":
            found = [r for r in found if r.subject.lower() == subject.lower()]
        return list(found)

    # ---- writing (save first, then commit to memory) ----------------------------------------
    def _commit(self, new_records: list[StudentRecord]) -> None:
        save_records(new_records, self.json_path, self.csv_path)
        self._records = new_records

    def add(self, record: StudentRecord) -> None:
        if record.key in {r.key for r in self._records}:
            raise DuplicateRecordError(
                f"{record.student_id} already has a {record.exam_type} mark for {record.subject}. Edit it instead.")
        existing = self.name_for(record.student_id)
        if existing and existing.lower() != record.student_name.lower():
            raise StudentConflictError(f"Student ID {record.student_id} already belongs to '{existing}'.")
        self._commit([*self._records, record])
        log.info("Added record %s", record.key)

    def update_marks(self, student_id: str, subject: str, exam_type: str, marks: float) -> StudentRecord:
        key = (student_id.lower(), subject.lower(), exam_type.lower())
        for idx, rec in enumerate(self._records):
            if rec.key == key:
                value = parse_finite_float(marks, "marks")
                updated = replace(rec, marks_obtained=value)  # re-validates range
                self._commit([*self._records[:idx], updated, *self._records[idx + 1:]])
                log.info("Updated marks for %s", key)
                return updated
        raise RecordNotFoundError("No such record.")

    def delete_record(self, student_id: str, subject: str, exam_type: str) -> None:
        key = (student_id.lower(), subject.lower(), exam_type.lower())
        remaining = [r for r in self._records if r.key != key]
        if len(remaining) == len(self._records):
            raise RecordNotFoundError("No such record.")
        self._commit(remaining)
        log.info("Deleted record %s", key)

    def delete_student(self, student_id: str) -> int:
        sid = student_id.strip().upper()
        remaining = [r for r in self._records if r.student_id != sid]
        removed = len(self._records) - len(remaining)
        if removed:
            self._commit(remaining)
            log.info("Deleted %d record(s) for %s", removed, sid)
        return removed

    # ---- bulk import --------------------------------------------------------------------------
    def import_csv(self, path: Path | str) -> tuple[int, list[str]]:
        working = list(self._records)
        added, errors = bulk_import_csv(path, working)
        if added:
            self._commit(working)
        return added, errors

    def import_bytes(self, data: bytes) -> tuple[int, list[str]]:
        working = list(self._records)
        added, errors = import_csv_bytes(data, working)
        if added:
            self._commit(working)
        return added, errors
