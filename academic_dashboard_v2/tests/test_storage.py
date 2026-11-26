import csv
import io
import json
import os
import time

import pytest

import storage
from storage import (
    LockTimeoutError,
    atomic_write_text,
    bulk_import_csv,
    document_to_records,
    file_lock,
    import_csv_bytes,
    load_records,
    load_with_report,
    records_to_csv_text,
    records_to_document,
    sanitize_cell,
    save_records,
)
from tests.conftest import make_record


def paths(tmp_path):
    return tmp_path / "records.json", tmp_path / "records.csv"


def test_round_trip(tmp_path, sample_records):
    j, c = paths(tmp_path)
    save_records(sample_records, j, c)
    assert load_records(j) == sample_records
    assert c.read_text().splitlines()[0].startswith("student_id,student_name")


def test_missing_file_is_created(tmp_path):
    j, _ = paths(tmp_path)
    assert load_records(j) == [] and j.exists()
    assert json.loads(j.read_text())["schema_version"] == 2


def test_schema_v2_is_normalised(sample_records):
    doc = records_to_document(sample_records)
    assert [s["student_id"] for s in doc["students"]] == ["STU1", "STU2", "STU3"]
    assert doc["subjects"] == ["Mathematics", "Physics"]
    assert "student_name" not in doc["records"][0]  # names live only in the students table


def test_legacy_flat_schema_is_migrated(tmp_path, sample_records):
    j, c = paths(tmp_path)
    j.write_text(json.dumps([r.to_dict() for r in sample_records]))
    loaded = load_records(j)
    assert loaded == sample_records
    save_records(loaded, j, c)
    assert json.loads(j.read_text())["schema_version"] == 2


def test_corrupted_file_is_backed_up_not_deleted(tmp_path):
    j, _ = paths(tmp_path)
    j.write_text("{ this is not json")
    records, issues = load_with_report(j)
    assert records == [] and issues
    backups = list(tmp_path.glob("records.corrupt-*.bak"))
    assert len(backups) == 1 and backups[0].read_text() == "{ this is not json"
    assert json.loads(j.read_text())["records"] == []


def test_unsupported_structure_is_recovered(tmp_path):
    j, _ = paths(tmp_path)
    j.write_text(json.dumps({"schema_version": 99}))
    assert load_with_report(j)[0] == []
    assert list(tmp_path.glob("*.bak"))


def test_invalid_and_duplicate_entries_are_skipped(sample_records):
    good = sample_records[0].to_dict()
    raw = [good, good, {**good, "subject": "Chem", "marks_obtained": 500}, "garbage", {"student_id": "X"}]
    records, issues = document_to_records(raw)
    assert len(records) == 1 and len(issues) == 4


def test_v2_record_with_unknown_student_is_skipped():
    doc = {"schema_version": 2, "students": [], "subjects": [],
           "records": [{"student_id": "GHOST", "subject": "Maths", "exam_type": "Mid", "marks_obtained": 5, "max_marks": 10}]}
    records, issues = document_to_records(doc)
    assert records == [] and issues


def test_atomic_write_leaves_no_temp_files(tmp_path):
    target = tmp_path / "x.txt"
    atomic_write_text(target, "hello")
    assert target.read_text() == "hello" and [p.name for p in tmp_path.iterdir()] == ["x.txt"]


def test_atomic_write_failure_keeps_old_content(tmp_path, monkeypatch):
    target = tmp_path / "x.txt"
    target.write_text("old")
    monkeypatch.setattr(os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        atomic_write_text(target, "new")
    assert target.read_text() == "old" and [p.name for p in tmp_path.iterdir()] == ["x.txt"]


def test_lock_blocks_second_holder_then_releases(tmp_path):
    target = tmp_path / "data.json"
    with file_lock(target), pytest.raises(LockTimeoutError), file_lock(target, timeout=0.2):
        pass
    with file_lock(target, timeout=0.2):  # released after the first block
        pass
    assert not (tmp_path / "data.json.lock").exists()


def test_stale_lock_is_cleared(tmp_path):
    target = tmp_path / "data.json"
    lock = tmp_path / "data.json.lock"
    lock.write_text("999999")
    old = time.time() - 120
    os.utime(lock, (old, old))
    with file_lock(target, timeout=0.5, stale_after=30):
        assert lock.exists()


@pytest.mark.parametrize("value,expected", [("=SUM(A1)", "'=SUM(A1)"), ("+1", "'+1"), ("-1", "'-1"), ("@x", "'@x"),
                                            ("Alice", "Alice"), (5, 5)])
def test_sanitize_cell(value, expected):
    assert sanitize_cell(value) == expected


def test_csv_export_neutralises_formulas():
    rec = make_record()
    object.__setattr__(rec, "subject", "=HYPERLINK(\"http://evil\")")  # bypass validation to test export defence
    assert "'=HYPERLINK" in records_to_csv_text([rec])


CSV_HEADER = "student_id,student_name,subject,marks_obtained,max_marks,exam_type,date_recorded\n"


def write_csv(tmp_path, body, header=CSV_HEADER, name="in.csv"):
    p = tmp_path / name
    p.write_text(header + body, encoding="utf-8")
    return p


def test_import_reports_row_level_errors(tmp_path, sample_records):
    existing = list(sample_records)
    p = write_csv(tmp_path, "\n".join([
        "STU9,New Person,Maths,70,100,Quiz,2026-10-05",          # ok
        "STU9,New Person,Maths,70,100,Quiz,2026-10-05",          # duplicate of previous row
        "STU1,Asha Rao,Physics,10,100,Midterm,2026-10-02",       # duplicate of existing
        "STU1,Someone Else,Chemistry,10,100,Quiz,2026-10-02",    # id/name conflict
        "STU8,Bad Marks,Maths,105,100,Quiz,2026-10-02",          # out of range
        "STU7,Bad Date,Maths,50,100,Quiz,2026-02-31",            # bad date
        "STU6,Short Row",                                        # missing fields
    ]) + "\n")
    added, errors = bulk_import_csv(p, existing)
    assert added == 1 and len(existing) == len(sample_records) + 1
    assert len(errors) == 6 and all(e.startswith("Row ") for e in errors)
    assert "duplicate" in errors[0] and "duplicate" in errors[1] and "belongs to" in errors[2]


def test_import_rejects_missing_columns_and_bad_files(tmp_path):
    assert "Missing required column" in bulk_import_csv(write_csv(tmp_path, "a,b\n", header="x,y\n"), [])[1][0]
    assert "not found" in bulk_import_csv(tmp_path / "nope.csv", [])[1][0]
    txt = tmp_path / "data.txt"
    txt.write_text("hi")
    assert "Only .csv" in bulk_import_csv(txt, [])[1][0]


def test_import_enforces_size_and_row_limits(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "MAX_IMPORT_BYTES", 50)
    assert "too large" in bulk_import_csv(write_csv(tmp_path, "x" * 200), [])[1][0]
    assert "too large" in import_csv_bytes(b"x" * 200, [])[1][0]
    rows = "".join(f"S{i:03d},Name Here,Maths,50,100,Quiz,2026-10-01\n" for i in range(5))
    reader = csv.DictReader(io.StringIO(CSV_HEADER + rows))
    added, errors = storage.import_reader(reader, [], max_rows=3)
    assert added == 3 and "limit" in errors[-1]


def test_import_bytes_handles_bom_and_bad_encoding():
    data = ("\ufeff" + CSV_HEADER + "STU5,Kiran Kumar,Maths,66,100,Quiz,2026-10-01\n").encode("utf-8")
    existing = []
    assert import_csv_bytes(data, existing)[0] == 1
    assert "failure" in import_csv_bytes(b"\xff\xfe\x00bad", [])[1][0]
