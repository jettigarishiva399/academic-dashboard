import pytest

from repository import DuplicateRecordError, RecordNotFoundError, RecordRepository, StudentConflictError
from storage import load_records
from tests.conftest import make_record


@pytest.fixture
def repo(tmp_path):
    return RecordRepository(tmp_path / "records.json")


def test_add_persists_across_instances(repo, tmp_path):
    repo.add(make_record())
    assert len(RecordRepository(tmp_path / "records.json").records) == 1
    assert (tmp_path / "records.csv").exists()


def test_duplicate_rejected(repo):
    repo.add(make_record())
    with pytest.raises(DuplicateRecordError):
        repo.add(make_record(marks=10))
    assert len(repo.records) == 1


def test_student_id_name_conflict_rejected(repo):
    repo.add(make_record(sid="STU1", name="Asha Rao"))
    with pytest.raises(StudentConflictError):
        repo.add(make_record(sid="STU1", name="Someone Else", subject="Physics"))
    repo.add(make_record(sid="STU1", name="asha rao", subject="Physics"))  # same name, different case: allowed
    assert repo.name_for("stu1") == "Asha Rao"


def test_update_marks(repo):
    repo.add(make_record(marks=50))
    updated = repo.update_marks("stu1", "mathematics", "midterm", 75)
    assert updated.marks_obtained == 75 and repo.records[0].marks_obtained == 75
    with pytest.raises(ValueError):
        repo.update_marks("STU1", "Mathematics", "Midterm", 500)
    with pytest.raises(ValueError):
        repo.update_marks("STU1", "Mathematics", "Midterm", "nan")
    assert repo.records[0].marks_obtained == 75  # failed updates change nothing
    with pytest.raises(RecordNotFoundError):
        repo.update_marks("NOPE", "x", "y", 1)


def test_delete_record_and_student(repo, sample_records):
    for r in sample_records:
        repo.add(r)
    repo.delete_record("STU1", "Physics", "Midterm")
    assert len(repo.records) == 4
    with pytest.raises(RecordNotFoundError):
        repo.delete_record("STU1", "Physics", "Midterm")
    assert repo.delete_student("stu2") == 2 and repo.delete_student("STU2") == 0
    assert {s.student_id for s in repo.students()} == {"STU1", "STU3"}


def test_search_filters(repo, sample_records):
    for r in sample_records:
        repo.add(r)
    assert len(repo.search("asha")) == 2
    assert {r.student_id for r in repo.search(status="FAIL")} == {"STU2"}
    assert len(repo.search(subject="physics")) == 2
    assert len(repo.search("ravi", "PASS", "Physics")) == 1
    assert repo.subjects() == ["Mathematics", "Physics"]


def test_failed_save_does_not_change_memory(repo, monkeypatch):
    repo.add(make_record())
    import repository
    monkeypatch.setattr(repository, "save_records", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        repo.add(make_record(subject="Physics"))
    assert len(repo.records) == 1


def test_import_csv_and_bytes(repo, tmp_path):
    header = "student_id,student_name,subject,marks_obtained,max_marks,exam_type\n"
    p = tmp_path / "in.csv"
    p.write_text(header + "S1,Asha Rao,Maths,60,100,Quiz\nS2,Bad,Maths,999,100,Quiz\n")
    added, errors = repo.import_csv(p)
    assert added == 1 and len(errors) == 1
    added, errors = repo.import_bytes((header + "S1,Asha Rao,Maths,60,100,Quiz\n").encode())
    assert added == 0 and "duplicate" in errors[0]  # re-importing the same file cannot create duplicates
    assert len(load_records(tmp_path / "records.json")) == 1


def test_corrupt_file_reported_via_load_issues(tmp_path):
    path = tmp_path / "records.json"
    path.write_text("not json")
    repo = RecordRepository(path)
    assert repo.records == [] and repo.load_issues
