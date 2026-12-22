from pathlib import Path

import pytest

from dardatech_platform.guidance import BEGIN, sync


def test_sync(tmp_path):
    source = Path("conventions")
    root = tmp_path / "AGENTS.md"
    root.write_text("Local consent rules\n")
    sync(tmp_path, True, source, "a" * 40)
    first = root.read_bytes()
    sync(tmp_path, True, source, "a" * 40)
    assert first == root.read_bytes() and first.startswith(b"Local consent rules")
    sync(tmp_path, False, source, "a" * 40)
    root.write_text(root.read_text().replace(BEGIN, BEGIN + " edited"))
    with pytest.raises(SystemExit):
        sync(tmp_path, False, source, "a" * 40)
