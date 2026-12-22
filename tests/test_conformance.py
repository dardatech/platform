from dardatech_platform.conformance import verify


def test_installed_commands(tmp_path, monkeypatch):
    executable = tmp_path / "sample"
    executable.write_text("""#!/bin/sh
case "$1" in
--version) echo 'sample 1.0' ;;
--installation) test ! -e "$2" ;;
*) test "$2" = --help ;;
esac
""")
    executable.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path))
    verify({"cli":"sample","distribution":"sample","command_first":False,
            "commands":{"status":"status","doctor":"doctor","start":None}})
