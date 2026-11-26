import pytest

from models import StudentRecord, grade_for, status_for
from tests.conftest import make_record


@pytest.mark.parametrize("pct,grade", [(100, "A+"), (90, "A+"), (89.99, "A"), (80, "A"), (70, "B"), (60, "C"),
                                       (40, "D"), (39.99, "F"), (0, "F")])
def test_grade_boundaries(pct, grade):
    assert grade_for(pct) == grade


@pytest.mark.parametrize("pct,status", [(40, "PASS"), (39.99, "FAIL"), (0, "FAIL"), (100, "PASS")])
def test_status_boundary(pct, status):
    assert status_for(pct) == status


def test_percentage_uses_max_marks():
    assert make_record(marks=45, max_marks=50).percentage == 90.0


def test_key_is_case_insensitive():
    assert make_record(subject="Physics").key == make_record(subject="physics").key


@pytest.mark.parametrize("marks,max_marks", [(-1, 100), (101, 100), (5, 0), (5, -3), (5, 5000), (float("nan"), 100)])
def test_invalid_values_rejected(marks, max_marks):
    with pytest.raises(ValueError):
        make_record(marks=marks, max_marks=max_marks)


def test_records_are_immutable():
    rec = make_record()
    with pytest.raises(AttributeError):
        rec.marks_obtained = 99  # type: ignore[misc]


def test_from_dict_normalises_text():
    rec = StudentRecord.from_dict({"student_id": " stu9 ", "student_name": "  Asha   Rao ", "subject": "computer  science",
                                   "marks_obtained": "88", "max_marks": "100", "exam_type": "final"})
    assert (rec.student_id, rec.student_name, rec.subject, rec.exam_type) == ("STU9", "Asha Rao", "Computer Science", "Final")
    assert rec.date_recorded  # defaults to today
