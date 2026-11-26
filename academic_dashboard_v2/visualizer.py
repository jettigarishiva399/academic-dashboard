"""Charts (Matplotlib, no pyplot state) and Markdown report generation."""
from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from analytics import compute_executive_summary, student_report
from config import EXPORT_DIR, LOGGER_NAME, PASS_MARK, SUBJECT_RISK_AVG
from models import StudentRecord

log = logging.getLogger(f"{LOGGER_NAME}.visualizer")

try:  # matplotlib is optional: the app degrades gracefully without it
    from matplotlib.figure import Figure
except ImportError:  # pragma: no cover
    Figure = None  # type: ignore[assignment,misc]


def md_escape(text: Any) -> str:
    """Escape characters that would break a Markdown table cell."""
    return str(text).replace("\\", "\\\\").replace("|", "\\|").replace("`", "\\`").replace("\n", " ")


def build_dashboard_figure(records: Sequence[StudentRecord]) -> Any | None:
    """2x2 analytics dashboard: subject averages, score distribution, pass/fail share, class trend."""
    if Figure is None or not records:
        return None
    summary = compute_executive_summary(records)
    stats = summary["subject_stats"]
    subjects = list(stats)
    avgs = [stats[s]["avg_pct"] for s in subjects]

    fig = Figure(figsize=(14, 9))
    fig.suptitle("Academic Performance Dashboard - Visual Analytics", fontsize=15, fontweight="bold")
    ax1, ax2, ax3, ax4 = fig.subplots(2, 2).flatten()

    colors = ["#1a7f7a" if a >= SUBJECT_RISK_AVG else "#d64545" for a in avgs]
    bars = ax1.bar(subjects, avgs, color=colors, edgecolor="black", alpha=0.9)
    ax1.axhline(PASS_MARK, color="red", linestyle="--", linewidth=1, label=f"Pass mark ({PASS_MARK:g}%)")
    ax1.set(title="Subject-Wise Average (%)", ylim=(0, 105))
    ax1.tick_params(axis="x", rotation=25)
    ax1.legend()
    for bar, val in zip(bars, avgs, strict=True):
        ax1.text(bar.get_x() + bar.get_width() / 2, val + 1.5, f"{val:.1f}", ha="center", fontsize=8)

    ax2.hist([r.percentage for r in records], bins=[0, 40, 50, 60, 70, 80, 90, 100.01], color="#4a90e2", edgecolor="black")
    ax2.set(title="Overall Score Distribution", xlabel="Percentage band", ylabel="Entries")

    sizes = [(summary["pass_count"], "Pass", "#2e9e6b"), (summary["fail_count"], "Fail", "#d64545")]
    sizes = [s for s in sizes if s[0] > 0]
    ax3.pie([s[0] for s in sizes], labels=[f"{s[1]} ({s[0]})" for s in sizes], colors=[s[2] for s in sizes],
            autopct="%1.1f%%", startangle=140)
    ax3.set_title("Pass / Fail Ratio")

    trend = summary["trend"]
    ax4.plot([d for d, _ in trend], [v for _, v in trend], marker="o", color="#f5a524")
    ax4.set(title="Class Average Over Time (%)", ylim=(0, 100))
    ax4.tick_params(axis="x", rotation=30)
    ax4.grid(alpha=0.3)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    return fig


def build_student_figure(records: Sequence[StudentRecord], student_id: str) -> Any | None:
    """Bar chart of one student's subject averages next to the class average for each subject."""
    report = student_report(records, student_id)
    if Figure is None or report is None:
        return None
    class_stats = compute_executive_summary(records)["subject_stats"]
    subjects = list(report["subjects"])
    mine = [report["subjects"][s]["avg_pct"] for s in subjects]
    cls = [class_stats[s]["avg_pct"] for s in subjects]
    fig = Figure(figsize=(9, 4.5))
    ax = fig.subplots()
    xs = range(len(subjects))
    ax.bar([x - 0.2 for x in xs], mine, width=0.4, label=report["student_name"], color="#1a7f7a")
    ax.bar([x + 0.2 for x in xs], cls, width=0.4, label="Class average", color="#bbbbbb")
    ax.axhline(PASS_MARK, color="red", linestyle="--", linewidth=1)
    ax.set_xticks(list(xs), subjects, rotation=20)
    ax.set(title=f"{report['student_name']} vs class average (%)", ylim=(0, 105))
    ax.legend()
    fig.tight_layout()
    return fig


def generate_performance_charts(records: Sequence[StudentRecord], output_dir: Path | str = EXPORT_DIR) -> str | None:
    fig = build_dashboard_figure(records)
    if fig is None:
        log.warning("No chart generated (no records or matplotlib missing)")
        return None
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"performance_dashboard_{datetime.now():%Y%m%d_%H%M%S}.png"
    fig.savefig(path, dpi=150)
    return str(path)


def build_markdown_report(records: Sequence[StudentRecord]) -> str:
    s = compute_executive_summary(records)
    lines = [
        "# Academic Performance Dashboard - Executive Report",
        f"**Generated:** {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
        "## 1. Key Performance Indicators",
        f"- **Total Records:** {s.get('total_records', 0)}",
        f"- **Unique Students:** {s.get('unique_students', 0)}",
        f"- **Subjects Tracked:** {s.get('unique_subjects', 0)}",
        f"- **Overall Average:** {s.get('overall_avg_pct', 0)}%",
        f"- **Median Score:** {s.get('median_pct', 0)}%",
        f"- **Pass Rate:** {s.get('pass_rate', 0)}% ({s.get('pass_count', 0)} Pass / {s.get('fail_count', 0)} Fail)",
        "",
        "## 2. Subject-Wise Breakdown",
        "| Subject | Entries | Avg (%) | Min (%) | Max (%) | Pass Rate (%) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for subj, st in s.get("subject_stats", {}).items():
        lines.append(f"| {md_escape(subj)} | {st['count']} | {st['avg_pct']} | {st['min_pct']} | {st['max_pct']} | {st['pass_rate']} |")
    lines += ["", "## 3. Top Students", "| Rank | Student | ID | Avg (%) |", "| :---: | :--- | :--- | :---: |"]
    for i, t in enumerate(s.get("top_students", []), start=1):
        lines.append(f"| {i} | {md_escape(t['student_name'])} | {md_escape(t['student_id'])} | {t['avg_pct']} |")
    lines += ["", "## 4. Threshold Warning Flags"]
    warnings = s.get("warnings", [])
    lines += [f"- WARNING: {md_escape(w)}" for w in warnings] if warnings else ["- No critical warnings detected."]
    return "\n".join(lines) + "\n"


def export_markdown_report(records: Sequence[StudentRecord], output_dir: Path | str = EXPORT_DIR) -> str:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"executive_summary_{datetime.now():%Y%m%d_%H%M%S}.md"
    path.write_text(build_markdown_report(records), encoding="utf-8")
    return str(path)


def build_student_markdown(records: Sequence[StudentRecord], student_id: str) -> str | None:
    r = student_report(records, student_id)
    if r is None:
        return None
    lines = [
        f"# Report Card - {md_escape(r['student_name'])} ({md_escape(r['student_id'])})",
        f"**Generated:** {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
        f"- **Average:** {r['avg_pct']}%  |  **Grade:** {r['grade']}  |  **Status:** {r['status']}",
        f"- **Class rank:** {r['rank']} of {r['class_size']}",
        f"- **Weakest subject:** {md_escape(r['weakest_subject'])}",
        "",
        "## Subjects",
        "| Subject | Avg (%) | Best (%) | Attempts |",
        "| :--- | :---: | :---: | :---: |",
    ]
    lines += [f"| {md_escape(s)} | {v['avg_pct']} | {v['best_pct']} | {v['attempts']} |" for s, v in r["subjects"].items()]
    lines += ["", "## History", "| Date | Subject | Exam | Score (%) |", "| :--- | :--- | :--- | :---: |"]
    lines += [f"| {d} | {md_escape(s)} | {md_escape(e)} | {p} |" for d, s, e, p in r["history"]]
    if r["warnings"]:
        lines += ["", "## Warnings"] + [f"- WARNING: {md_escape(w)}" for w in r["warnings"]]
    return "\n".join(lines) + "\n"


def export_student_report(records: Sequence[StudentRecord], student_id: str,
                          output_dir: Path | str = EXPORT_DIR) -> str | None:
    text = build_student_markdown(records, student_id)
    if text is None:
        return None
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"report_card_{student_id.strip().upper()}_{datetime.now():%Y%m%d_%H%M%S}.md"
    path.write_text(text, encoding="utf-8")
    return str(path)
