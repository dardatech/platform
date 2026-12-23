from io import StringIO
import json
import logging
import re
from unittest.mock import patch

import pytest

from dardatech_platform.service_logging import ServiceFormatter, configure_service_logging, write_service_log


class Terminal(StringIO):
    def isatty(self) -> bool:
        return True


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


@pytest.mark.parametrize(("level", "color"), [
    (logging.DEBUG, 36), (logging.INFO, 32), (logging.WARNING, 33),
    (logging.ERROR, 31), (logging.CRITICAL, 35),
])
def test_terminal_styling_preserves_fields_and_escapes_message(level, color):
    record = failed_record()
    record.levelno = level
    record.levelname = logging.getLevelName(level)
    record.msg += "\x1b[2J"
    styled = ServiceFormatter("fixture", color=True).format(record)
    assert f"\x1b[{color}m{record.levelname}\x1b[0m" in styled
    assert "\x1b[1mfixture\x1b[0m" in styled
    assert r"\x1b[2J" in styled
    assert re.sub(r"\x1b\[[\d;]+m", "", styled) == ServiceFormatter("fixture").format(record)


@pytest.mark.parametrize(("terminal", "environment", "colored"), [
    (True, {}, True), (False, {}, False), (True, {"NO_COLOR": "1"}, False),
    (True, {"TERM": "dumb"}, False), (True, {"DARDATECH_LOG_FORMAT": "json"}, False),
])
def test_configured_handler_colors_only_terminal_text(terminal, environment, colored):
    stream = Terminal() if terminal else StringIO()
    with patch.dict("os.environ", environment, clear=True), patch("logging.basicConfig") as configure:
        configure_service_logging("fixture", stream=stream)
        handler, = configure.call_args.kwargs["handlers"]
        handler.handle(failed_record())
    assert ("\x1b[" in stream.getvalue()) == colored
    if "DARDATECH_LOG_FORMAT" in environment:
        assert json.loads(stream.getvalue())["severity"] == "ERROR"


def test_saved_log_preserves_json_and_other_lines(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    record = failed_record()
    text = ServiceFormatter("fixture").format(record) + "\n"
    other = '{"severity":"ERROR"}\nlauncher diagnostic\n'
    terminal = Terminal()
    write_service_log(text + other, stream=terminal)
    assert terminal.getvalue() == ServiceFormatter("fixture", color=True).format(record) + "\n" + other
    pipe = StringIO()
    write_service_log(text + other, stream=pipe)
    assert pipe.getvalue() == text + other
