import logging

import config


def test_setup_logging_writes_file_and_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    logger = logging.getLogger(config.LOGGER_NAME)
    for h in list(logger.handlers):
        logger.removeHandler(h)
    assert config.setup_logging() is config.setup_logging()
    assert len(logger.handlers) == 1
    logger.info("hello")
    for h in logger.handlers:
        h.flush()
    assert "hello" in (tmp_path / "logs" / "app.log").read_text()
    for h in list(logger.handlers):
        h.close()
        logger.removeHandler(h)


def test_thresholds_are_consistent():
    assert 0 < config.PASS_MARK < config.STUDENT_RISK_AVG < config.SUBJECT_RISK_AVG < 100
