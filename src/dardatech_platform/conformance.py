"""Black-box installation smoke checks. No production state or network."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


def verify(spec: dict) -> None:
    binary = shutil.which(spec["cli"])
    if not binary:
        raise SystemExit("Install the application first")
    with tempfile.TemporaryDirectory() as temp:
        state = Path(temp) / "missing"

        def run(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run([binary, *args], cwd=temp, capture_output=True,
                                  text=True, timeout=30, stdin=subprocess.DEVNULL)

        version = run("--version")
        if version.returncode or spec["distribution"] not in version.stdout or "://" in version.stdout:
            raise SystemExit("Invalid installed version")
        for role, command in spec["commands"].items():
            if command and run(command, "--help").returncode:
                raise SystemExit(f"Missing {role} command")
        for role in ("status", "doctor"):
            args = ["--installation", str(state)]
            args.insert(0 if spec["command_first"] else 2, spec["commands"][role])
            result = run(*args)
            if state.exists() or "Traceback" in result.stderr or "usage:" in result.stderr:
                raise SystemExit(f"Unsafe or invalid {role} on missing state")
        print(version.stdout.strip(), "passed")


if __name__ == "__main__":
    verify(json.loads(Path("platform.json").read_text()))
