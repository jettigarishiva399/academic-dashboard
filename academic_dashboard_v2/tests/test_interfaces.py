"""Smoke tests for the CLI and the Streamlit app."""
from pathlib import Path

import main as cli
from repository import RecordRepository
from tests.conftest import make_record


def run_cli(monkeypatch, tmp_path, inputs):
    answers = iter(inputs)
    monkeypatch.setattr("builtins.input", lambda _="": next(answers))
    monkeypatch.setattr(cli, "RecordRepository", lambda: RecordRepository(tmp_path / "records.json"))
    monkeypatch.setattr(cli, "setup_logging", lambda: None)
    cli.main()


def test_cli_add_record_with_validation_retries(monkeypatch, tmp_path, capsys):
    run_cli(monkeypatch, tmp_path, [
        "2",                                  # add
        "stu5", "R0han!", "Rohan Das",        # id, bad name, good name
        "Maths", "Quiz", "100", "abc", "150", "72", "2026-02-31", "2026-10-10",
        "4",                                  # summary
        "0",
    ])
    out = capsys.readouterr().out
    assert "Saved Rohan Das" in out and "EXECUTIVE PERFORMANCE SUMMARY" in out
    assert "Invalid number" in out and "must be between" in out and "Use 2-50 letters" in out
    assert RecordRepository(tmp_path / "records.json").records[0].marks_obtained == 72


def test_cli_edit_delete_search_and_invalid_menu(monkeypatch, tmp_path, capsys):
    repo = RecordRepository(tmp_path / "records.json")
    repo.add(make_record())
    run_cli(monkeypatch, tmp_path, ["x", "3", "asha", "", "", "8", "STU1", "Mathematics", "Midterm", "95",
                                    "9", "STU1", "n", "7", "STU1", "y", "0"])
    out = capsys.readouterr().out
    assert "Enter a number from 0 to 9" in out and "Updated: 95.0%" in out and "Deleted 1 record" in out
    assert RecordRepository(tmp_path / "records.json").records == []


def test_cli_exits_cleanly_on_ctrl_c(monkeypatch, tmp_path, capsys):
    def boom(_=""):
        raise KeyboardInterrupt
    monkeypatch.setattr("builtins.input", boom)
    monkeypatch.setattr(cli, "RecordRepository", lambda: RecordRepository(tmp_path / "records.json"))
    monkeypatch.setattr(cli, "setup_logging", lambda: None)
    cli.main()
    assert "exiting safely" in capsys.readouterr().out


def test_streamlit_app_renders_all_tabs(tmp_path, sample_records):
    from streamlit.testing.v1 import AppTest
    repo = RecordRepository(tmp_path / "records.json")
    for r in sample_records:
        repo.add(r)
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=60)
    at.session_state["repo"] = repo
    at.run()
    assert not at.exception
    assert len(at.tabs) == 6 and at.metric[0].value == "5"
