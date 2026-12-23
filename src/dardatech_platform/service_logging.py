"""Operational logs for service processes. Callers select safe message content."""

from datetime import UTC, datetime
import json
import logging
import os
from pathlib import Path
from typing import TextIO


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

    def __init__(self, service: str, *, json_lines: bool = False) -> None:
        super().__init__()
        self.service = service
        self.json_lines = json_lines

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
        return _one_line(line)


def configure_service_logging(service: str, *, stream: TextIO | None = None) -> None:
    """Configure the root handler once at a service entry point.

    Use stderr by default so command results can remain on stdout. The service
    manager retains ownership of log files, rotation and retention.
    """
    handler = logging.StreamHandler(stream)
    handler.setFormatter(
        ServiceFormatter(service, json_lines=os.getenv("DARDATECH_LOG_FORMAT") == "json")
    )
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
