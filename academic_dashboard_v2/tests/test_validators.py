import pytest

import validators as v

GOOD = {"student_id": "STU1", "student_name": "Asha Rao", "subject": "Maths", "marks_obtained": 80, "max_marks": 100,
        "exam_type": "Midterm", "date_recorded": "2026-10-01"}


def check(**changes):
    return v.validate_record_dict({**GOOD, **changes})


def test_valid_record_passes():
    assert check() == (True, "OK")


def test_date_is_optional():
    row = {k: val for k, val in GOOD.items() if k != "date_recorded"}
    assert v.validate_record_dict(row)[0]


@pytest.mark.parametrize("field", list(v.REQUIRED_FIELDS))
def test_missing_required_field(field):
    row = {k: val for k, val in GOOD.items() if k != field}
    ok, msg = v.validate_record_dict(row)
    assert not ok and field in msg


@pytest.mark.parametrize("changes", [
    {"student_id": "S"}, {"student_id": "-bad"}, {"student_id": "has space"}, {"student_name": "R0han!!"},
    {"student_name": "A"}, {"subject": "=cmd|' /C calc'!A0"}, {"subject": "x"}, {"exam_type": "<script>"},
    {"marks_obtained": "abc"}, {"marks_obtained": -1}, {"marks_obtained": 101}, {"marks_obtained": "nan"},
    {"marks_obtained": "inf"}, {"max_marks": 0}, {"max_marks": 5000}, {"date_recorded": "2026-02-31"},
    {"date_recorded": "31/10/2026"},
])
def test_invalid_records_rejected(changes):
    assert check(**changes)[0] is False


def test_boundary_marks_accepted():
    assert check(marks_obtained=0)[0] and check(marks_obtained=100)[0]


@pytest.mark.parametrize("text,expected", [("2026-10-01", True), ("2024-02-29", True), ("2026-02-29", False), ("2026-13-01", False),
                                           ("26-10-01", False), ("", False)])
def test_is_valid_date(text, expected):
    assert v.is_valid_date(text) is expected


def test_parse_finite_float_rejects_nan_and_text():
    for bad in ("nan", "inf", "-inf", "abc", None):
        with pytest.raises(ValueError):
            v.parse_finite_float(bad, "x")
    assert v.parse_finite_float(" 12.5 ", "x") == 12.5


def test_prompt_helpers_loop_until_valid(monkeypatch):
    answers = iter(["", "abc", "150", "75"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    assert v.get_valid_float("m: ", 0, 100) == 75.0

    answers = iter(["", "R0han!", "Rohan"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    assert v.get_valid_string("n: ", v.NAME_PATTERN) == "Rohan"

    answers = iter(["31-02-2026", "2026-03-01"])
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    assert v.get_valid_date("d: ") == "2026-03-01"
