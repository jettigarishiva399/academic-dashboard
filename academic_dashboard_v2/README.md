# Academic Performance Dashboard
SmartCommunity Hack - Project #5 (Education & Student Life)

A modular, tested Python application to record, validate, analyse and visualise student marks.
Two interfaces share one engine: an interactive **terminal CLI** (`main.py`) and a **Streamlit web app** (`app.py`).

## Quick start
```bash
python -m venv venv
venv\Scripts\activate            # Windows  (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
python main.py                   # terminal
python -m streamlit run app.py   # web demo
```
Docker: `docker build -t dashboard . && docker run -p 8501:8501 dashboard`

## Architecture
```
 main.py (CLI)      app.py (Streamlit)         <- interfaces: no business logic
        \                /
         repository.py        transactional add / edit / delete / search / import
        /      |       \
 validators  storage    analytics + visualizer  <- pure functions over immutable records
        \      |
         models.py (Student, StudentRecord)     config.py (paths, thresholds, limits)
```
| Module | Responsibility |
|---|---|
| `config.py` | Paths, grade bands, pass/risk thresholds, import limits, logging setup |
| `models.py` | `StudentRecord` (frozen dataclass that validates itself), `Student` entity, grading rules |
| `validators.py` | Regex/range/date checks shared by CLI prompts, forms and CSV rows (NaN/inf rejected) |
| `storage.py` | Normalised JSON schema v2, CSV export, atomic writes, file locking, corruption recovery, safe import |
| `repository.py` | The only code that mutates data; saves first, then commits to memory (no half-updates) |
| `analytics.py` | KPIs, subject stats, rankings, trends, score-drop and threshold warnings, student report cards |
| `visualizer.py` | Matplotlib dashboard and per-student charts, Markdown reports (escaped) |

## Data model (schema v2)
`data/records.json` stores separate tables, so a student's name exists once and subjects are listed explicitly:
```json
{ "schema_version": 2,
  "students": [{"student_id": "STU101", "student_name": "Aarav Sharma"}],
  "subjects": ["Mathematics", "Physics"],
  "records":  [{"student_id": "STU101", "subject": "Mathematics", "exam_type": "Midterm",
                "marks_obtained": 95, "max_marks": 100, "date_recorded": "2026-10-12"}] }
```
Legacy flat files (schema v1) load automatically and are migrated on the next save. `records.csv` is a flat export.
One record = one mark per student + subject + exam type; duplicates and conflicting ID/name pairs are rejected.

## Reliability and security
- **Atomic writes:** data is written to a temp file, fsynced, then swapped in with `os.replace`.
- **File locking:** an exclusive lock file prevents two processes writing at once; stale locks are cleared after 30 s.
- **Corruption recovery:** an unreadable file is *backed up* (`records.corrupt-<time>.bak`) before a clean store is created.
- **Transactional repository:** a failed save leaves memory and disk unchanged.
- **Validation everywhere:** the same rules run on prompts, forms, JSON load and CSV rows; NaN/inf and impossible dates are rejected.
- **Safe import:** `.csv` only, 2 MB and 5000-row limits, per-row error log, duplicates rejected (re-uploading a file cannot duplicate data).
- **Injection defences:** CSV formula injection neutralised on export; Markdown table cells escaped.
- **Logging:** rotating log in `logs/app.log`. No secrets or network access. Authentication is out of scope for this local prototype.

## Testing
```bash
pip install -r requirements-dev.txt
pytest --cov=.        # 108 tests, ~97% coverage of the engine
ruff check .
```
Tests cover grading boundaries, validators (parametrised edge cases), storage (corruption, migration, locks, atomic
failure, import limits), analytics, repository rules, charts/reports, the CLI (scripted input) and the Streamlit app.
CI (`.github/workflows/ci.yml`) runs lint and tests on Python 3.10-3.12.

## Features
Menu CLI - defensive validation - JSON/CSV persistence - search and filter - executive summary - threshold warnings
(fail, subject risk, score drop) - student report cards with class rank - edit marks - bulk CSV import with row-level
errors - Matplotlib dashboard - Markdown/CSV exports - Streamlit web UI with charts, editing and downloads.

## Project layout
```
main.py  app.py  config.py  models.py  validators.py  storage.py  repository.py  analytics.py  visualizer.py
tests/   data/records.json (36 seeded records)   data/records.csv   .github/workflows/ci.yml   Dockerfile
```
