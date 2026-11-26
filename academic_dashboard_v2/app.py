"""Streamlit web interface for the Academic Performance Dashboard. Run: streamlit run app.py"""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from analytics import compute_executive_summary, student_report
from config import setup_logging
from models import StudentRecord
from repository import RecordRepository, RepositoryError
from storage import StorageError, records_to_csv_text
from validators import validate_record_dict
from visualizer import (
    build_dashboard_figure,
    build_markdown_report,
    build_student_figure,
    build_student_markdown,
)

st.set_page_config(page_title="Academic Performance Dashboard", page_icon="📊", layout="wide")
setup_logging()


def get_repo() -> RecordRepository:
    if "repo" not in st.session_state:
        st.session_state.repo = RecordRepository()
    return st.session_state.repo


def to_df(records: list[StudentRecord]) -> pd.DataFrame:
    cols = ["ID", "Student Name", "Subject", "Exam Type", "Marks", "Max Marks", "Percentage", "Grade", "Status", "Date"]
    rows = [[r.student_id, r.student_name, r.subject, r.exam_type, r.marks_obtained, r.max_marks,
             r.percentage, r.grade, r.status, r.date_recorded] for r in records]
    return pd.DataFrame(rows, columns=cols)


def main() -> None:
    try:
        repo = get_repo()
    except StorageError as exc:
        st.error(f"Cannot open the data store: {exc}")
        return
    records = repo.records
    summary = compute_executive_summary(records)

    st.title("📊 Academic Performance Dashboard")
    st.caption("SmartCommunity Hack - Project #5 | Streamlit interface")
    for issue in repo.load_issues:
        st.warning(issue)

    with st.sidebar:
        st.header("Controls")
        st.metric("Loaded records", len(records))
        if st.button("Reload from disk", width="stretch"):
            repo.reload()
            st.rerun()

    if summary.get("total_records"):
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Records", summary["total_records"])
        c2.metric("Students", summary["unique_students"])
        c3.metric("Class average", f"{summary['overall_avg_pct']}%")
        c4.metric("Median", f"{summary['median_pct']}%")
        c5.metric("Pass rate", f"{summary['pass_rate']}%", f"{summary['pass_count']}P / {summary['fail_count']}F")
    else:
        st.info("No records yet. Add one or import a CSV.")

    tabs = st.tabs(["📈 Analytics", "📋 Records", "➕ Add", "✏️ Edit / Delete", "🎓 Student report", "📥 Import / 📤 Export"])

    with tabs[0]:
        if not records:
            st.write("Add records to see analytics.")
        else:
            fig = build_dashboard_figure(records)
            if fig is not None:
                st.pyplot(fig)
            left, right = st.columns([2, 1])
            with left:
                st.subheader("Subject-wise performance")
                sdf = pd.DataFrame.from_dict(summary["subject_stats"], orient="index")
                sdf.index.name = "Subject"
                st.dataframe(sdf.rename(columns={"count": "Entries", "avg_pct": "Avg (%)", "min_pct": "Min (%)",
                                                 "max_pct": "Max (%)", "pass_rate": "Pass rate (%)"}), width="stretch")
            with right:
                st.subheader("Top students")
                for i, t in enumerate(summary["top_students"], start=1):
                    st.write(f"**{i}. {t['student_name']}** (`{t['student_id']}`) - {t['avg_pct']}%")
                st.subheader("Threshold warnings")
                if summary["warnings"]:
                    for w in summary["warnings"]:
                        st.error(w)
                else:
                    st.success("No threshold breaches.")

    with tabs[1]:
        f1, f2, f3 = st.columns(3)
        keyword = f1.text_input("Keyword (ID, name, subject, exam)")
        status = f2.selectbox("Status", ["ALL", "PASS", "FAIL"])
        subject = f3.selectbox("Subject", ["ALL", *repo.subjects()])
        df = to_df(repo.search(keyword, status, subject))
        st.dataframe(df, width="stretch", hide_index=True)

    with tabs[2]:
        with st.form("add_form", clear_on_submit=True):
            a, b = st.columns(2)
            sid = a.text_input("Student ID (e.g. STU113)").strip().upper()
            name = b.text_input("Student name (blank = use the existing name for this ID)").strip()
            subject_in = a.text_input("Subject").strip()
            exam = b.text_input("Exam type (e.g. Midterm)").strip()
            max_marks = a.number_input("Maximum marks", min_value=1.0, max_value=1000.0, value=100.0, step=1.0)
            marks = b.number_input("Marks obtained", min_value=0.0, max_value=1000.0, value=0.0, step=0.5)
            when = st.date_input("Date recorded", value=datetime.now().date()).strftime("%Y-%m-%d")
            if st.form_submit_button("Validate & save", type="primary"):
                row = {"student_id": sid, "student_name": name or repo.name_for(sid) or "", "subject": subject_in,
                       "exam_type": exam, "marks_obtained": marks, "max_marks": max_marks, "date_recorded": when}
                ok, msg = validate_record_dict(row)
                if not ok:
                    st.error(f"Validation failed: {msg}")
                else:
                    try:
                        rec = StudentRecord.from_dict(row)
                        repo.add(rec)
                        st.success(f"Saved {rec.student_name} - {rec.subject}: {rec.percentage}% ({rec.grade}, {rec.status})")
                        st.rerun()
                    except (RepositoryError, ValueError, StorageError) as exc:
                        st.error(str(exc))

    with tabs[3]:
        if not records:
            st.info("Nothing to edit.")
        else:
            labels = {f"{r.student_id} | {r.student_name} | {r.subject} | {r.exam_type} | {r.marks_obtained:g}/{r.max_marks:g}": r
                      for r in records}
            choice = labels[st.selectbox("Select a record", list(labels))]
            new_marks = st.number_input("New marks", min_value=0.0, max_value=float(choice.max_marks),
                                        value=float(choice.marks_obtained), step=0.5)
            e1, e2, e3 = st.columns(3)
            try:
                if e1.button("Update marks"):
                    repo.update_marks(choice.student_id, choice.subject, choice.exam_type, new_marks)
                    st.rerun()
                if e2.button("Delete this record"):
                    repo.delete_record(choice.student_id, choice.subject, choice.exam_type)
                    st.rerun()
                if e3.button(f"Delete ALL for {choice.student_id}"):
                    repo.delete_student(choice.student_id)
                    st.rerun()
            except (RepositoryError, ValueError, StorageError) as exc:
                st.error(str(exc))

    with tabs[4]:
        students = repo.students()
        if not students:
            st.info("No students yet.")
        else:
            pick = st.selectbox("Student", [f"{s.student_id} - {s.student_name}" for s in students])
            sid = pick.split(" - ")[0]
            rep = student_report(records, sid)
            if rep:
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Average", f"{rep['avg_pct']}%")
                m2.metric("Grade", rep["grade"])
                m3.metric("Class rank", f"{rep['rank']} of {rep['class_size']}")
                m4.metric("Weakest subject", rep["weakest_subject"])
                fig = build_student_figure(records, sid)
                if fig is not None:
                    st.pyplot(fig)
                for w in rep["warnings"]:
                    st.warning(w)
                st.download_button("Download report card (Markdown)", build_student_markdown(records, sid) or "",
                                   file_name=f"report_card_{sid}.md", mime="text/markdown")

    with tabs[5]:
        st.subheader("Bulk CSV import")
        st.caption("Required columns: student_id, student_name, subject, marks_obtained, max_marks, exam_type "
                   "(date_recorded optional). Max 2 MB. Duplicates are rejected.")
        upload = st.file_uploader("Choose a CSV file", type=["csv"])
        if upload is not None and st.button("Import file", type="primary"):
            added, errors = repo.import_bytes(upload.getvalue())
            st.success(f"Imported {added} record(s).")
            if errors:
                with st.expander(f"{len(errors)} row(s) rejected"):
                    for e in errors:
                        st.warning(e)
        st.divider()
        st.subheader("Export")
        if records:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            d1, d2 = st.columns(2)
            d1.download_button("Download records (CSV)", records_to_csv_text(records), f"records_{stamp}.csv", "text/csv")
            d2.download_button("Download executive report (Markdown)", build_markdown_report(records),
                               f"executive_summary_{stamp}.md", "text/markdown")


main()
