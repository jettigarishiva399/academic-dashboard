"""Central configuration: paths, grading thresholds, limits and logging."""
from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
LOG_DIR = BASE_DIR / "logs"
JSON_PATH = DATA_DIR / "records.json"
CSV_PATH = DATA_DIR / "records.csv"

SCHEMA_VERSION = 2

# Academic thresholds
PASS_MARK = 40.0            # percentage below this is a FAIL
SUBJECT_RISK_AVG = 60.0     # subject average below this raises a SUBJECT RISK warning
STUDENT_RISK_AVG = 50.0     # student average below this marks the student at risk
SCORE_DROP_ALERT = 20.0     # percentage-point drop between consecutive exams
GRADE_BANDS = ((90.0, "A+"), (80.0, "A"), (70.0, "B"), (60.0, "C"), (40.0, "D"))

# Input / safety limits
MAX_MARKS_LIMIT = 1000.0
MAX_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_ROWS = 5000

# File locking
LOCK_TIMEOUT_S = 5.0
LOCK_STALE_S = 30.0

LOGGER_NAME = "academic_dashboard"


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Attach a rotating file handler once; never fails if the disk is read-only."""
    logger = logging.getLogger(LOGGER_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(level)
    try:
        LOG_DIR.mkdir(exist_ok=True)
        handler: logging.Handler = logging.handlers.RotatingFileHandler(
            LOG_DIR / "app.log", maxBytes=512_000, backupCount=2, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    except OSError:
        handler = logging.NullHandler()
    logger.addHandler(handler)
    return logger
