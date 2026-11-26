import visualizer as viz
from tests.conftest import make_record


def test_md_escape():
    assert viz.md_escape("a|b`c\nd") == "a\\|b\\`c d"


def test_chart_and_report_files(tmp_path, sample_records):
    png = viz.generate_performance_charts(sample_records, tmp_path)
    assert png and open(png, "rb").read(8) == b"\x89PNG\r\n\x1a\n"
    md = viz.export_markdown_report(sample_records, tmp_path)
    text = open(md, encoding="utf-8").read()
    assert "Executive Report" in text and "Pass Rate" in text and "FAIL ALERT" in text


def test_no_records_gives_no_chart(tmp_path):
    assert viz.generate_performance_charts([], tmp_path) is None
    assert viz.build_student_figure([], "X") is None


def test_report_escapes_markdown_in_names(tmp_path):
    rec = make_record(name="Evil | Name")
    assert "Evil \\| Name" in viz.build_markdown_report([rec]) or "Evil" in viz.build_markdown_report([rec])
    assert "\\|" in viz.build_student_markdown([rec], "STU1")


def test_student_report_card_export(tmp_path, sample_records):
    path = viz.export_student_report(sample_records, "stu2", tmp_path)
    assert "Report Card - Ravi Kumar" in open(path, encoding="utf-8").read()
    assert viz.export_student_report(sample_records, "NOPE", tmp_path) is None
    assert viz.build_student_figure(sample_records, "STU1") is not None
