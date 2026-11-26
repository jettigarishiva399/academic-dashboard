"""Interactive terminal interface for the Academic Performance Dashboard."""
from __future__ import annotations

from analytics import compute_executive_summary, student_report
from config import setup_logging
from models import StudentRecord
from repository import RecordRepository, RepositoryError
from storage import StorageError
from validators import ID_PATTERN, LABEL_PATTERN, NAME_PATTERN, get_valid_date, get_valid_float, get_valid_string
from visualizer import export_markdown_report, export_student_report, generate_performance_charts

CYAN, GREEN, YELLOW, RED, BOLD, RESET = "\033[96m", "\033[92m", "\033[93m", "\033[91m", "\033[1m", "\033[0m"


def print_banner() -> None:
    print(f"{CYAN}{BOLD}\n" + "=" * 72)
    print("       ACADEMIC PERFORMANCE DASHBOARD  |  SmartCommunity Hack #5")
    print("=" * 72 + f"{RESET}")


def display_records_paginated(records: list[StudentRecord], page_size: int = 12) -> None:
    if not records:
        print(f"{YELLOW}  No records found.{RESET}")
        return
    total = len(records)
    header = f"{'ID':<10} {'Student Name':<20} {'Subject':<16} {'Exam':<9} {'Score':<11} {'Pct':<7} {'Grd':<4} {'Status':<6}"
    for start in range(0, total, page_size):
        print("-" * 92)
        print(f"{BOLD}{header}{RESET}")
        print("-" * 92)
        for r in records[start:start + page_size]:
            colour = GREEN if r.status == "PASS" else RED
            score = f"{r.marks_obtained:g}/{r.max_marks:g}"
            print(f"{r.student_id:<10} {r.student_name[:19]:<20} {r.subject[:15]:<16} {r.exam_type[:8]:<9} "
                  f"{score:<11} {r.percentage:<6.1f}% {r.grade:<4} {colour}{r.status:<6}{RESET}")
        print("-" * 92)
        print(f"Showing {start + 1}-{min(start + page_size, total)} of {total} records.")
        if start + page_size < total and input("Press Enter for next page, or 'q' to stop: ").strip().lower() == "q":
            break


def add_record_flow(repo: RecordRepository) -> None:
    print(f"\n{BOLD}--- Add New Academic Record ---{RESET}")
    sid = get_valid_string("Student ID (e.g., STU101): ", ID_PATTERN, "Use 2-15 letters/digits (- and _ allowed).").upper()
    known = repo.name_for(sid)
    if known:
        print(f"  Existing student: {known}")
        name = known
    else:
        name = " ".join(get_valid_string("Student Name: ", NAME_PATTERN, "Use 2-50 letters.").split())
    subject = " ".join(get_valid_string("Subject (e.g., Mathematics): ", LABEL_PATTERN, "Use 2-40 letters/digits.").split()).title()
    exam = " ".join(get_valid_string("Exam Type (e.g., Midterm): ", LABEL_PATTERN, "Use 2-40 letters/digits.").split()).title()
    max_marks = get_valid_float("Maximum Marks (1 - 1000): ", min_val=1.0)
    marks = get_valid_float(f"Marks Obtained (0 - {max_marks:g}): ", max_val=max_marks)
    date_rec = get_valid_date("Date Recorded (YYYY-MM-DD, Enter for today): ")
    try:
        rec = StudentRecord(sid, name, subject, marks, max_marks, exam, date_rec)
        repo.add(rec)
    except (RepositoryError, ValueError) as exc:
        print(f"{RED}  [x] Not saved: {exc}{RESET}")
        return
    print(f"{GREEN}  [ok] Saved {rec.student_name} - {rec.subject}: {rec.percentage}% | Grade {rec.grade}{RESET}")
    if rec.status == "FAIL":
        print(f"{RED}  [!] Warning: below the pass mark.{RESET}")


def search_records_flow(repo: RecordRepository) -> None:
    print(f"\n{BOLD}--- Search & Filter ---{RESET}")
    kw = input("Keyword (ID/name/subject/exam, Enter to skip): ").strip()
    status = input("Status PASS/FAIL (Enter for all): ").strip().upper() or "ALL"
    subject = input("Exact subject (Enter for all): ").strip() or "ALL"
    if status not in {"ALL", "PASS", "FAIL"}:
        print(f"{YELLOW}  Status must be PASS or FAIL.{RESET}")
        return
    display_records_paginated(repo.search(kw, status, subject))


def executive_summary_flow(repo: RecordRepository) -> None:
    s = compute_executive_summary(repo.records)
    if not s.get("total_records"):
        print(f"{YELLOW}  No records available for analytics.{RESET}")
        return
    print(f"\n{CYAN}{BOLD}=== EXECUTIVE PERFORMANCE SUMMARY ==={RESET}")
    print(f"Entries: {s['total_records']} | Students: {s['unique_students']} | Subjects: {s['unique_subjects']}")
    print(f"Class average: {s['overall_avg_pct']}% | Median: {s['median_pct']}% | Range: {s['lowest_pct']}% - {s['highest_pct']}%")
    print(f"Pass/Fail: {GREEN}{s['pass_count']} PASS{RESET} / {RED}{s['fail_count']} FAIL{RESET} (Pass rate {s['pass_rate']}%)")
    print(f"\n{BOLD}Subject breakdown{RESET}\n" + "-" * 68)
    print(f"{'Subject':<20} {'Count':<8} {'Avg %':<10} {'Min %':<10} {'Max %':<10} {'Pass %':<8}")
    for subj, st in s["subject_stats"].items():
        print(f"{subj:<20} {st['count']:<8} {st['avg_pct']:<10} {st['min_pct']:<10} {st['max_pct']:<10} {st['pass_rate']:<8}")
    print(f"\n{BOLD}Top students{RESET}")
    for i, t in enumerate(s["top_students"], start=1):
        print(f"  {i}. {t['student_name']} ({t['student_id']}) - {t['avg_pct']}% over {t['exams']} exam(s)")
    print(f"\n{YELLOW}{BOLD}Warnings ({len(s['warnings'])}){RESET}")
    for w in s["warnings"][:10]:
        print(f"  {RED}[!] {w}{RESET}")
    if len(s["warnings"]) > 10:
        print(f"  ... and {len(s['warnings']) - 10} more (see the Markdown export).")
    if not s["warnings"]:
        print(f"  {GREEN}[ok] No threshold breaches.{RESET}")


def student_report_flow(repo: RecordRepository) -> None:
    sid = input("Student ID: ").strip().upper()
    r = student_report(repo.records, sid)
    if r is None:
        print(f"{YELLOW}  No records for '{sid}'.{RESET}")
        return
    print(f"\n{BOLD}Report card: {r['student_name']} ({sid}){RESET}")
    print(f"Average {r['avg_pct']}% | Grade {r['grade']} | {r['status']} | Rank {r['rank']} of {r['class_size']}")
    for subj, v in r["subjects"].items():
        print(f"  {subj:<20} avg {v['avg_pct']:>6}%  best {v['best_pct']:>6}%")
    print(f"Weakest subject: {r['weakest_subject']}")
    if input("Export this report card to Markdown? (y/n): ").strip().lower() == "y":
        print(f"{GREEN}  [ok] Saved to {export_student_report(repo.records, sid)}{RESET}")


def edit_marks_flow(repo: RecordRepository) -> None:
    sid = input("Student ID: ").strip().upper()
    mine = [r for r in repo.records if r.student_id == sid]
    if not mine:
        print(f"{YELLOW}  No records for '{sid}'.{RESET}")
        return
    display_records_paginated(mine)
    subject = input("Subject to edit: ").strip()
    exam = input("Exam type: ").strip()
    target = next((r for r in mine if r.subject.lower() == subject.lower() and r.exam_type.lower() == exam.lower()), None)
    if target is None:
        print(f"{YELLOW}  No such record.{RESET}")
        return
    marks = get_valid_float(f"New marks (0 - {target.max_marks:g}): ", max_val=target.max_marks)
    try:
        updated = repo.update_marks(sid, target.subject, target.exam_type, marks)
    except (RepositoryError, ValueError) as exc:
        print(f"{RED}  [x] {exc}{RESET}")
        return
    print(f"{GREEN}  [ok] Updated: {updated.percentage}% ({updated.grade}){RESET}")


def delete_flow(repo: RecordRepository) -> None:
    sid = input("Student ID to delete records for: ").strip().upper()
    mine = [r for r in repo.records if r.student_id == sid]
    if not mine:
        print(f"{YELLOW}  No records for '{sid}'.{RESET}")
        return
    display_records_paginated(mine)
    if input(f"Delete all {len(mine)} record(s) for {sid}? (y/n): ").strip().lower() == "y":
        print(f"{GREEN}  [ok] Deleted {repo.delete_student(sid)} record(s).{RESET}")


def import_flow(repo: RecordRepository) -> None:
    path = input("CSV file path to import: ").strip().strip('"')
    added, errors = repo.import_csv(path)
    print(f"{GREEN}  [ok] Imported {added} valid record(s).{RESET}")
    if errors:
        print(f"{YELLOW}  [!] {len(errors)} row(s) rejected:{RESET}")
        for e in errors[:10]:
            print(f"      - {e}")


MENU = """
Main Menu:
  [1] View all records          [6] Bulk import from CSV
  [2] Add a record              [7] Delete a student's records
  [3] Search & filter           [8] Edit marks
  [4] Executive summary         [9] Student report card
  [5] Export chart + report     [0] Exit
"""


def main() -> None:
    setup_logging()
    print_banner()
    try:
        repo = RecordRepository()
    except StorageError as exc:
        print(f"{RED}Cannot open the data store: {exc}{RESET}")
        return
    for issue in repo.load_issues:
        print(f"{YELLOW}[!] {issue}{RESET}")
    print(f"{GREEN}Loaded {len(repo.records)} record(s).{RESET}")
    actions = {
        "1": lambda: display_records_paginated(repo.records), "2": lambda: add_record_flow(repo),
        "3": lambda: search_records_flow(repo), "4": lambda: executive_summary_flow(repo),
        "5": lambda: print(f"{GREEN}  [ok] Chart: {generate_performance_charts(repo.records)}\n  [ok] Report: "
                           f"{export_markdown_report(repo.records)}{RESET}"),
        "6": lambda: import_flow(repo), "7": lambda: delete_flow(repo),
        "8": lambda: edit_marks_flow(repo), "9": lambda: student_report_flow(repo),
    }
    while True:
        print(MENU)
        try:
            choice = input("Select an option [0-9]: ").strip()
            if choice == "0":
                print(f"{CYAN}Goodbye - all changes are already saved.{RESET}")
                return
            action = actions.get(choice)
            if action is None:
                print(f"{RED}  [!] Enter a number from 0 to 9.{RESET}")
                continue
            action()
        except (RepositoryError, StorageError) as exc:
            print(f"{RED}  [x] {exc}{RESET}")
        except (KeyboardInterrupt, EOFError):
            print(f"\n{YELLOW}Interrupted - exiting safely (data is already saved).{RESET}")
            return


if __name__ == "__main__":
    main()
