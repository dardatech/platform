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


@pytest.mark.parametrize("extra", ["", "[markdown]"])
def test_extra_preserves_pin_verification(tmp_path, monkeypatch, extra):
    from dardatech_platform import guidance
    from unittest.mock import Mock
    import json

    sha = "a" * 40
    dist = Mock()
    dist.read_text.return_value = json.dumps({"vcs_info": {"commit_id": sha}})
    monkeypatch.setattr(guidance.metadata, "distribution", lambda _: dist)
    monkeypatch.setattr("sys.argv", ["guidance", "--update"])
    monkeypatch.setattr(guidance, "__file__", str(Path.cwd() / "guidance.py"))
    monkeypatch.chdir(tmp_path)
    Path("AGENTS.md").write_text("Local rules")
    Path("pyproject.toml").write_text(
        f'dependencies = ["dardatech-platform{extra} @ git+https://github.com/dardatech/platform.git@{sha}"]'
    )
    guidance.main()
    dist.read_text.return_value = "{}"
    with pytest.raises(SystemExit):
        guidance.main()
