import pytest

from analytics import compute_executive_summary, score_drop_warnings, student_report, trend_by_date
from tests.conftest import make_record


def test_empty_dataset():
    assert compute_executive_summary([]) == {"total_records": 0}
    assert student_report([], "STU1") is None


def test_summary_values(sample_records):
    s = compute_executive_summary(sample_records)
    assert (s["total_records"], s["unique_students"], s["unique_subjects"]) == (5, 3, 2)
    assert s["overall_avg_pct"] == pytest.approx((90 + 80 + 30 + 55 + 90) / 5)
    assert (s["pass_count"], s["fail_count"], s["pass_rate"]) == (4, 1, 80.0)
    assert s["highest_pct"] == 90 and s["lowest_pct"] == 30
    assert s["subject_stats"]["Mathematics"]["pass_rate"] == pytest.approx(66.7, abs=0.1)
    assert s["top_students"][0]["student_id"] in {"STU1", "STU3"}


def test_fail_alert_and_boundary():
    recs = [make_record("A1", "Al Bo", marks=40), make_record("A2", "Cy Di", marks=39.9)]
    warnings = compute_executive_summary(recs)["warnings"]
    assert any("A2" in w and w.startswith("FAIL ALERT") for w in warnings)
    assert not any("A1" in w for w in warnings)


def test_subject_risk_warning():
    recs = [make_record("A1", "Al Bo", marks=55), make_record("A2", "Cy Di", marks=50)]
    assert any(w.startswith("SUBJECT RISK") for w in compute_executive_summary(recs)["warnings"])


def test_at_risk_students(sample_records):
    risk = compute_executive_summary(sample_records)["at_risk_students"]
    assert [s["student_id"] for s in risk] == ["STU2"]


def test_score_drop_detection():
    recs = [make_record(marks=90, exam="Midterm", date="2026-10-01"), make_record(marks=60, exam="Final", date="2026-11-01")]
    assert "30.0 points" in score_drop_warnings(recs)[0]
    assert not score_drop_warnings([recs[0], make_record(marks=85, exam="Final", date="2026-11-01")])


def test_trend_is_sorted_by_date(sample_records):
    assert trend_by_date(sample_records) == [("2026-10-01", 70.0), ("2026-10-02", 67.5)]


def test_student_report(sample_records):
    r = student_report(sample_records, "stu1")
    assert r["student_name"] == "Asha Rao" and r["rank"] in (1, 2) and r["class_size"] == 3
    assert r["avg_pct"] == 85.0 and r["grade"] == "A" and r["weakest_subject"] == "Physics"
    assert len(r["history"]) == 2 and r["warnings"] == []
    weak = student_report(sample_records, "STU2")
    assert weak["rank"] == 3 and any(w.startswith("FAIL ALERT") for w in weak["warnings"])
