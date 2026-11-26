"""Analytics: executive summary, rankings, trends, per-student report cards and threshold warnings."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from statistics import mean, median
from typing import Any

from config import PASS_MARK, SCORE_DROP_ALERT, STUDENT_RISK_AVG, SUBJECT_RISK_AVG
from models import StudentRecord, grade_for, status_for


def _student_averages(records: Sequence[StudentRecord]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[float]] = defaultdict(list)
    for r in records:
        groups[(r.student_id, r.student_name)].append(r.percentage)
    rows = [
        {"student_id": sid, "student_name": name, "avg_pct": round(mean(scores), 2), "exams": len(scores)}
        for (sid, name), scores in groups.items()
    ]
    rows.sort(key=lambda x: (-x["avg_pct"], x["student_id"]))
    return rows


def score_drop_warnings(records: Sequence[StudentRecord]) -> list[str]:
    """Flag a student whose percentage fell sharply between consecutive exams in a subject."""
    groups: dict[tuple[str, str], list[StudentRecord]] = defaultdict(list)
    for r in records:
        groups[(r.student_id, r.subject)].append(r)
    warnings = []
    for recs in groups.values():
        recs.sort(key=lambda r: r.date_recorded)
        for prev, cur in zip(recs, recs[1:], strict=False):
            if prev.percentage - cur.percentage >= SCORE_DROP_ALERT:
                warnings.append(
                    f"SCORE DROP: {cur.student_name} ({cur.student_id}) fell {prev.percentage - cur.percentage:.1f} points "
                    f"in {cur.subject} ({prev.exam_type} to {cur.exam_type})")
    return warnings


def trend_by_date(records: Sequence[StudentRecord]) -> list[tuple[str, float]]:
    by_date: dict[str, list[float]] = defaultdict(list)
    for r in records:
        by_date[r.date_recorded].append(r.percentage)
    return [(d, round(mean(v), 2)) for d, v in sorted(by_date.items())]


def compute_executive_summary(records: Sequence[StudentRecord]) -> dict[str, Any]:
    if not records:
        return {"total_records": 0}

    percentages = [r.percentage for r in records]
    pass_count = sum(1 for r in records if r.status == "PASS")
    subject_groups: dict[str, list[float]] = defaultdict(list)
    for r in records:
        subject_groups[r.subject].append(r.percentage)

    subject_stats = {
        subj: {
            "count": len(scores),
            "avg_pct": round(mean(scores), 2),
            "min_pct": round(min(scores), 2),
            "max_pct": round(max(scores), 2),
            "pass_rate": round(100 * sum(1 for s in scores if s >= PASS_MARK) / len(scores), 1),
        }
        for subj, scores in sorted(subject_groups.items())
    }
    student_averages = _student_averages(records)

    warnings = [
        f"FAIL ALERT: {r.student_name} ({r.student_id}) scored {r.percentage}% in {r.subject} ({r.exam_type})"
        for r in records if r.percentage < PASS_MARK
    ]
    warnings += [
        f"SUBJECT RISK: {subj} class average is low at {st['avg_pct']}%"
        for subj, st in subject_stats.items() if st["avg_pct"] < SUBJECT_RISK_AVG
    ]
    warnings += score_drop_warnings(records)

    return {
        "total_records": len(records),
        "unique_students": len({r.student_id for r in records}),
        "unique_subjects": len(subject_stats),
        "overall_avg_pct": round(mean(percentages), 2),
        "median_pct": round(median(percentages), 2),
        "highest_pct": round(max(percentages), 2),
        "lowest_pct": round(min(percentages), 2),
        "pass_count": pass_count,
        "fail_count": len(records) - pass_count,
        "pass_rate": round(100 * pass_count / len(records), 1),
        "subject_stats": subject_stats,
        "top_students": student_averages[:5],
        "at_risk_students": [s for s in student_averages if s["avg_pct"] < STUDENT_RISK_AVG],
        "warnings": warnings,
        "trend": trend_by_date(records),
    }


def student_report(records: Sequence[StudentRecord], student_id: str) -> dict[str, Any] | None:
    """Report card for one student: average, class rank, per-subject results and score history."""
    sid = student_id.strip().upper()
    mine = sorted((r for r in records if r.student_id == sid), key=lambda r: (r.date_recorded, r.subject))
    if not mine:
        return None
    ranking = _student_averages(records)
    position = next(i for i, s in enumerate(ranking, start=1) if s["student_id"] == sid)
    avg = round(mean(r.percentage for r in mine), 2)
    per_subject: dict[str, list[float]] = defaultdict(list)
    for r in mine:
        per_subject[r.subject].append(r.percentage)
    return {
        "student_id": sid,
        "student_name": mine[0].student_name,
        "exams": len(mine),
        "avg_pct": avg,
        "grade": grade_for(avg),
        "status": status_for(avg),
        "rank": position,
        "class_size": len(ranking),
        "subjects": {s: {"avg_pct": round(mean(v), 2), "best_pct": max(v), "attempts": len(v)}
                     for s, v in sorted(per_subject.items())},
        "history": [(r.date_recorded, r.subject, r.exam_type, r.percentage) for r in mine],
        "weakest_subject": min(per_subject.items(), key=lambda kv: mean(kv[1]))[0],
        "warnings": [w for w in score_drop_warnings(mine)]
        + [f"FAIL ALERT: {r.subject} ({r.exam_type}) {r.percentage}%" for r in mine if r.percentage < PASS_MARK],
    }
