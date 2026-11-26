"""Persistence layer: normalised JSON (schema v2), CSV export, atomic writes, file locking, safe import."""
from __future__ import annotations

import csv
import io
import json
import logging
import os
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from config import (
    CSV_PATH,
    JSON_PATH,
    LOCK_STALE_S,
    LOCK_TIMEOUT_S,
    LOGGER_NAME,
    MAX_IMPORT_BYTES,
    MAX_IMPORT_ROWS,
    SCHEMA_VERSION,
)
from models import StudentRecord
from validators import validate_record_dict

log = logging.getLogger(f"{LOGGER_NAME}.storage")

CSV_FIELDS = ["student_id", "student_name", "subject", "marks_obtained", "max_marks", "exam_type", "date_recorded"]
REQUIRED_CSV_COLUMNS = {"student_id", "student_name", "subject", "marks_obtained", "max_marks", "exam_type"}
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class StorageError(RuntimeError):
    """Raised when data cannot be read or written safely."""


class LockTimeoutError(StorageError):
    """Raised when the data file stays locked by another process."""


# ------------------------------------------------------------------ safety helpers -----------
def sanitize_cell(value: Any) -> Any:
    """Neutralise spreadsheet formula injection (=, +, -, @) in exported text cells."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


@contextmanager
def file_lock(target: Path, timeout: float = LOCK_TIMEOUT_S, stale_after: float = LOCK_STALE_S) -> Iterator[None]:
    """Cross-platform advisory lock using an exclusive lock file; stale locks are cleaned up."""
    lock_path = target.with_name(target.name + ".lock")
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                if time.time() - lock_path.stat().st_mtime > stale_after:
                    log.warning("Removing stale lock %s", lock_path)
                    lock_path.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() >= deadline:
                raise LockTimeoutError(f"{target.name} is locked by another process") from None
            time.sleep(0.05)
            continue
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        break
    try:
        yield
    finally:
        lock_path.unlink(missing_ok=True)


def atomic_write_text(path: Path, text: str) -> None:
    """Write to a temp file, fsync, then replace: readers never see a half-written file."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


# ------------------------------------------------------------------ schema v2 ---------------
def records_to_document(records: Iterable[StudentRecord]) -> dict[str, Any]:
    """Normalise flat records into students / subjects / records tables."""
    records = list(records)
    students: dict[str, str] = {}
    for rec in records:
        students.setdefault(rec.student_id, rec.student_name)
    return {
        "schema_version": SCHEMA_VERSION,
        "students": [{"student_id": k, "student_name": v} for k, v in sorted(students.items())],
        "subjects": sorted({r.subject for r in records}),
        "records": [
            {
                "student_id": r.student_id, "subject": r.subject, "exam_type": r.exam_type,
                "marks_obtained": r.marks_obtained, "max_marks": r.max_marks, "date_recorded": r.date_recorded,
            }
            for r in records
        ],
    }


def document_to_records(raw: Any) -> tuple[list[StudentRecord], list[str]]:
    """Accept legacy v1 (flat list) and v2 (normalised) documents. Returns (records, issues)."""
    issues: list[str] = []
    records: list[StudentRecord] = []
    if isinstance(raw, list):  # legacy flat schema
        rows = raw
        log.info("Legacy flat schema detected; it will be migrated to v2 on the next save")
    elif isinstance(raw, dict) and raw.get("schema_version") == SCHEMA_VERSION:
        names = {s.get("student_id"): s.get("student_name") for s in raw.get("students", []) if isinstance(s, dict)}
        rows = []
        for item in raw.get("records", []):
            if not isinstance(item, dict):
                rows.append({})
                continue
            rows.append({**item, "student_name": names.get(item.get("student_id"), "")})
    else:
        raise ValueError("Unsupported JSON structure (expected a list or a schema_version 2 object)")

    seen: set[tuple[str, str, str]] = set()
    for idx, item in enumerate(rows, start=1):
        ok, msg = validate_record_dict(item) if isinstance(item, dict) else (False, "entry is not an object")
        if not ok:
            issues.append(f"Skipped invalid entry #{idx}: {msg}")
            continue
        try:
            rec = StudentRecord.from_dict(item)
        except (ValueError, KeyError) as exc:
            issues.append(f"Skipped invalid entry #{idx}: {exc}")
            continue
        if rec.key in seen:
            issues.append(f"Skipped duplicate entry #{idx}: {rec.student_id}/{rec.subject}/{rec.exam_type}")
            continue
        seen.add(rec.key)
        records.append(rec)
    for issue in issues:
        log.warning(issue)
    return records, issues


# ------------------------------------------------------------------ load / save -------------
def records_to_csv_text(records: Iterable[StudentRecord]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for rec in records:
        writer.writerow({k: sanitize_cell(v) for k, v in rec.to_dict().items()})
    return buffer.getvalue()


def ensure_storage_files(json_path: Path | str = JSON_PATH, csv_path: Path | str = CSV_PATH) -> None:
    json_path, csv_path = Path(json_path), Path(csv_path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    if not json_path.exists():
        atomic_write_text(json_path, json.dumps(records_to_document([]), indent=2))
    if not csv_path.exists():
        atomic_write_text(csv_path, records_to_csv_text([]))


def load_with_report(json_path: Path | str = JSON_PATH) -> tuple[list[StudentRecord], list[str]]:
    """Load records and return (records, issues). A corrupted file is backed up, never deleted."""
    path = Path(json_path)
    ensure_storage_files(path, path.with_suffix(".csv"))
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return document_to_records(raw)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
        backup = path.with_name(f"{path.stem}.corrupt-{datetime.now():%Y%m%d_%H%M%S}.bak")
        os.replace(path, backup)
        atomic_write_text(path, json.dumps(records_to_document([]), indent=2))
        message = f"Data file was unreadable ({exc}). Backed up to {backup.name} and started a clean store."
        log.error(message)
        return [], [message]


def load_records(json_path: Path | str = JSON_PATH) -> list[StudentRecord]:
    return load_with_report(json_path)[0]


def save_records(records: Iterable[StudentRecord], json_path: Path | str = JSON_PATH,
                 csv_path: Path | str = CSV_PATH) -> None:
    """Persist JSON (source of truth) and CSV (export) under a lock using atomic writes."""
    json_path, csv_path = Path(json_path), Path(csv_path)
    records = list(records)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(json_path):
        atomic_write_text(json_path, json.dumps(records_to_document(records), indent=2))
        atomic_write_text(csv_path, records_to_csv_text(records))
    log.info("Saved %d record(s) to %s", len(records), json_path.name)


# ------------------------------------------------------------------ bulk import -------------
def import_reader(reader: csv.DictReader, existing: list[StudentRecord],
                  max_rows: int = MAX_IMPORT_ROWS) -> tuple[int, list[str]]:
    """Validate rows one by one and append valid, non-duplicate records to ``existing``."""
    headers = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
    missing = REQUIRED_CSV_COLUMNS - headers
    if missing:
        return 0, [f"Missing required column(s): {', '.join(sorted(missing))}"]
    keys = {r.key for r in existing}
    names = {r.student_id: r.student_name for r in existing}
    added, errors = 0, []
    for row_num, raw_row in enumerate(reader, start=2):
        if row_num - 1 > max_rows:
            errors.append(f"Stopped at row {row_num}: import limit of {max_rows} rows exceeded")
            break
        row = {k.strip().lower(): ("" if v is None else str(v).strip()) for k, v in raw_row.items() if k is not None}
        ok, reason = validate_record_dict(row)
        if not ok:
            errors.append(f"Row {row_num}: {reason}")
            continue
        try:
            rec = StudentRecord.from_dict(row)
        except ValueError as exc:
            errors.append(f"Row {row_num}: {exc}")
            continue
        if rec.key in keys:
            errors.append(f"Row {row_num}: duplicate of existing record {rec.student_id}/{rec.subject}/{rec.exam_type}")
            continue
        if names.get(rec.student_id, rec.student_name).lower() != rec.student_name.lower():
            errors.append(f"Row {row_num}: student_id {rec.student_id} already belongs to '{names[rec.student_id]}'")
            continue
        keys.add(rec.key)
        names[rec.student_id] = rec.student_name
        existing.append(rec)
        added += 1
    return added, errors


def bulk_import_csv(import_path: Path | str, existing_records: list[StudentRecord]) -> tuple[int, list[str]]:
    path = Path(import_path).expanduser()
    if not path.is_file():
        return 0, [f"File not found: {path}"]
    if path.suffix.lower() != ".csv":
        return 0, ["Only .csv files can be imported"]
    if path.stat().st_size > MAX_IMPORT_BYTES:
        return 0, [f"File too large (limit {MAX_IMPORT_BYTES // 1024} KB)"]
    try:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            return import_reader(csv.DictReader(handle), existing_records)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        return 0, [f"CSV read failure: {exc}"]


def import_csv_bytes(data: bytes, existing_records: list[StudentRecord]) -> tuple[int, list[str]]:
    """Import from uploaded bytes (used by the Streamlit upload widget)."""
    if len(data) > MAX_IMPORT_BYTES:
        return 0, [f"File too large (limit {MAX_IMPORT_BYTES // 1024} KB)"]
    try:
        text = data.decode("utf-8-sig")
        return import_reader(csv.DictReader(io.StringIO(text, newline="")), existing_records)
    except (UnicodeDecodeError, csv.Error) as exc:
        return 0, [f"CSV read failure: {exc}"]
