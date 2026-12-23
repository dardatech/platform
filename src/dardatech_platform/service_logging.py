"""Operational logs for service processes. Callers select safe message content."""

from datetime import UTC, datetime
import json
import logging
import os
from pathlib import Path
import re
import sys
from typing import TextIO

from colorlog.escape_codes import escape_codes, parse_colors


_RECORD_PREFIX = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z) "
    r"(\w+)( +)([^\s\[]+)(\[\d+\]) ([^\s:]+):",
    re.MULTILINE,
)
_LEVEL_COLORS = {
    "DEBUG": "cyan",
    "INFO": "green",
    "WARNING": "bold,yellow",
    "ERROR": "bold,red",
    "CRITICAL": "bold,purple",
}


def _terminal_color(stream: TextIO) -> bool:
    return stream.isatty() and not os.getenv("NO_COLOR") and os.getenv("TERM") != "dumb"


def _styled_prefix(match: re.Match[str]) -> str:
    timestamp, level, padding, service, pid, logger = match.groups()
    reset = escape_codes["reset"]
    dim = escape_codes["thin"]
    bold = escape_codes["bold"]
    severity = parse_colors(_LEVEL_COLORS.get(level, "bold"))
    return (
        f"{dim}{timestamp}{reset} {severity}{level}{reset}{padding}"
        f"{bold}{service}{reset}{dim}{pid} {logger}:{reset}"
    )


def write_service_log(text: str, *, stream: TextIO | None = None) -> None:
    """Display stored service output, styling standard text records on terminals."""
    output = sys.stdout if stream is None else stream
    output.write(_RECORD_PREFIX.sub(_styled_prefix, text) if _terminal_color(output) else text)


def _one_line(value: str) -> str:
    """Quote control characters, including escapes and Unicode line separators."""
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in value)


def _exception(record: logging.LogRecord) -> dict[str, str | list[str]] | None:
    if not record.exc_info or record.exc_info[0] is None:
        return None
    kind, _, cursor = record.exc_info
    frames: list[str] = []
    while cursor is not None:
        code = cursor.tb_frame.f_code
        frames.append(f"{Path(code.co_filename).name}:{cursor.tb_lineno}:{code.co_name}")
        cursor = cursor.tb_next
    return {"type": kind.__name__, "frames": frames[-8:]}


class ServiceFormatter(logging.Formatter):
    """UTC timestamps and common fields in terminal-friendly text or JSON Lines.

    Exception messages, full paths, source lines and locals are omitted. Log
    messages themselves must use safe templates and explicitly chosen values.
    """

    def __init__(self, service: str, *, json_lines: bool = False, color: bool = False) -> None:
        super().__init__()
        self.service = service
        self.json_lines = json_lines
        self.color = color

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(record.created, UTC).isoformat(
            timespec="milliseconds"
        ).replace("+00:00", "Z")
        message = record.getMessage()
        exception = _exception(record)
        if self.json_lines:
            fields: dict[str, object] = {
                "timestamp": timestamp,
                "severity": record.levelname,
                "service": self.service,
                "logger": record.name,
                "pid": record.process,
                "message": message,
            }
            if exception:
                fields["exception"] = exception
            return json.dumps(fields)
        line = (
            f"{timestamp} {record.levelname:<8} {self.service}[{record.process}] "
            f"{record.name}: {message}"
        )
        if exception:
            line += f" ({exception['type']})"
            frames = exception["frames"]
            if isinstance(frames, list) and frames:
                line += " at " + " -> ".join(frames)
        plain = _one_line(line)
        return _RECORD_PREFIX.sub(_styled_prefix, plain) if self.color else plain


def configure_service_logging(service: str, *, stream: TextIO | None = None) -> None:
    """Configure the root handler once at a service entry point.

    Use stderr by default so command results can remain on stdout. The service
    manager retains ownership of log files, rotation and retention.
    """
    handler = logging.StreamHandler(stream)
    handler.setFormatter(
        ServiceFormatter(
            service,
            json_lines=os.getenv("DARDATECH_LOG_FORMAT") == "json",
            color=_terminal_color(handler.stream),
        )
    )
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
