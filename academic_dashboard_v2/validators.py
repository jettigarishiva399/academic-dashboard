"""Input validation: regex/range checks for the CLI prompts, CSV rows and API calls."""
from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any

from config import MAX_MARKS_LIMIT

ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,14}$")
NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z .'-]{1,49}$")
LABEL_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 &+().,'/-]{1,39}$")  # subject / exam type
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

REQUIRED_FIELDS = ("student_id", "student_name", "subject", "marks_obtained", "max_marks", "exam_type")


def is_valid_date(value: str) -> bool:
    """True for a real calendar date in YYYY-MM-DD form."""
    if not DATE_PATTERN.match(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def parse_finite_float(value: Any, field: str) -> float:
    """Convert to float, rejecting text, NaN and infinity."""
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f"Non-numeric {field}") from None
    if not math.isfinite(number):
        raise ValueError(f"{field} must be a finite number")
    return number


def validate_record_dict(row: dict[str, Any]) -> tuple[bool, str]:
    """Validate one record (JSON item, CSV row or form submission)."""
    for key in REQUIRED_FIELDS:
        if key not in row or str(row[key]).strip() == "":
            return False, f"Missing required field '{key}'"
    if not ID_PATTERN.match(str(row["student_id"]).strip()):
        return False, "Invalid student_id format"
    if not NAME_PATTERN.match(" ".join(str(row["student_name"]).split())):
        return False, "Invalid student_name characters"
    if not LABEL_PATTERN.match(" ".join(str(row["subject"]).split())):
        return False, "Invalid subject name"
    if not LABEL_PATTERN.match(" ".join(str(row["exam_type"]).split())):
        return False, "Invalid exam_type"
    try:
        marks = parse_finite_float(row["marks_obtained"], "marks_obtained")
        max_m = parse_finite_float(row["max_marks"], "max_marks")
    except ValueError as exc:
        return False, str(exc)
    if max_m <= 0 or max_m > MAX_MARKS_LIMIT:
        return False, f"max_marks out of range (1..{MAX_MARKS_LIMIT:g})"
    if marks < 0 or marks > max_m:
        return False, f"marks_obtained ({marks:g}) outside valid range (0..{max_m:g})"
    date_value = str(row.get("date_recorded") or "").strip()
    if date_value and not is_valid_date(date_value):
        return False, f"Invalid date_recorded '{date_value}' (use a real YYYY-MM-DD date)"
    return True, "OK"


# ---- interactive prompts (CLI) -------------------------------------------------------------
def get_valid_string(prompt: str, pattern: re.Pattern[str] | None = None, error_msg: str = "Invalid format.") -> str:
    while True:
        value = input(prompt).strip()
        if not value:
            print("  [!] Input cannot be blank. Please try again.")
            continue
        if pattern and not pattern.match(" ".join(value.split())):
            print(f"  [!] {error_msg}")
            continue
        return value


def get_valid_float(prompt: str, min_val: float = 0.0, max_val: float = MAX_MARKS_LIMIT) -> float:
    while True:
        raw = input(prompt).strip()
        if not raw:
            print("  [!] Numeric input required.")
            continue
        try:
            number = parse_finite_float(raw, "value")
        except ValueError:
            print("  [!] Invalid number. Please enter a numeric value (e.g., 85 or 78.5).")
            continue
        if number < min_val or number > max_val:
            print(f"  [!] Value must be between {min_val:g} and {max_val:g}.")
            continue
        return round(number, 2)


def get_valid_date(prompt: str) -> str:
    while True:
        raw = input(prompt).strip()
        if not raw:
            return datetime.now().strftime("%Y-%m-%d")
        if is_valid_date(raw):
            return raw
        print("  [!] Use a real date in YYYY-MM-DD format (or press Enter for today).")
