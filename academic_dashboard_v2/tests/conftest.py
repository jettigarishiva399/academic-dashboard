import pytest

from models import StudentRecord


def make_record(sid="STU1", name="Asha Rao", subject="Mathematics", marks=80, max_marks=100, exam="Midterm", date="2026-10-01"):
    return StudentRecord(sid, name, subject, marks, max_marks, exam, date)


@pytest.fixture
def sample_records():
    return [
        make_record("STU1", "Asha Rao", "Mathematics", 90, date="2026-10-01"),
        make_record("STU1", "Asha Rao", "Physics", 80, date="2026-10-02"),
        make_record("STU2", "Ravi Kumar", "Mathematics", 30, date="2026-10-01"),
        make_record("STU2", "Ravi Kumar", "Physics", 55, date="2026-10-02"),
        make_record("STU3", "Meera Nair", "Mathematics", 45, 50, date="2026-10-01"),
    ]
