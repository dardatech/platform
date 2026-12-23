import json
import logging
import re

from dardatech_platform.service_logging import ServiceFormatter


def failed_record() -> logging.LogRecord:
    import sys

    try:
        raise ValueError("private credential and document body")
    except ValueError:
        record = logging.LogRecord(
            "fixture.worker", logging.ERROR, __file__, 1, "Retrying %s\nnext",
            ("connector",), sys.exc_info()
        )
    record.created = 1735689600.125
    return record


def test_service_text_is_one_line_and_uses_safe_frames():
    record = failed_record()
    text = ServiceFormatter("fixture").format(record)
    assert text.startswith("2025-01-01T00:00:00.125Z ERROR    fixture[")
    assert r"fixture.worker: Retrying connector\nnext (ValueError)" in text
    assert re.search(r"test_service_logging.py:\d+:failed_record", text)
    assert __file__ not in text
    assert "private credential" not in text
    assert len(text.splitlines()) == 1


def test_service_json_has_the_same_log_fields_and_no_exception_text():
    record = failed_record()
    serialized = ServiceFormatter("fixture", json_lines=True).format(record)
    line = json.loads(serialized)
    assert line["timestamp"] == "2025-01-01T00:00:00.125Z"
    assert (line["severity"], line["service"], line["logger"], line["pid"]) == (
        "ERROR", "fixture", "fixture.worker", record.process
    )
    assert line["message"] == "Retrying connector\nnext"
    assert line["exception"]["type"] == "ValueError"
    assert "private credential" not in serialized
    assert len(serialized.splitlines()) == 1
