"""Synchronize only documentation from the exact installed platform pin."""
import argparse
import hashlib
import json
from importlib import metadata
from pathlib import Path
import re

BEGIN = "<!-- BEGIN generated dardatech/platform -->"
END = "<!-- END generated dardatech/platform -->"


def sync(root: Path, update: bool, source: Path, revision: str) -> None:
    agents = root / "AGENTS.md"
    original = agents.read_text()
    fragment = (source / "common.md").read_text()
    if len(fragment.encode()) >= 2048:
        raise ValueError("common instructions must fit in 2 KiB")
    block = f"{BEGIN}\n{fragment}{END}"
    if BEGIN in original or END in original:
        if original.count(BEGIN) != 1 or original.count(END) != 1 or original.index(BEGIN) > original.index(END):
            raise ValueError("ambiguous generated markers")
        expected = original.split(BEGIN)[0] + block + original.split(END)[1]
    else:
        expected = original.rstrip() + "\n\n" + block + "\n"
    folder = root / "docs/platform"
    reference = folder / "native.md"
    files = {agents: expected, reference: (source / "native.md").read_text()}
    hashes = {name: hashlib.sha256(value.encode()).hexdigest()
              for name, value in (("block", block), ("native.md", files[reference]))}
    files[folder / "pin.json"] = json.dumps({"commit": revision, "sha256": hashes}, indent=2) + "\n"
    for path, data in files.items():
        if not path.exists() or path.read_text() != data:
            if not update:
                raise SystemExit(f"Guidance drift in {path}. Sync the pinned package with --update.")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--update", action="store_true")
    args = parser.parse_args()
    root = Path.cwd()
    pins = re.findall(r'dardatech-platform(?:\[[\w., -]+\])?\s*@\s*git\+https://github.com/dardatech/platform.git@([0-9a-f]{40})', (root / "pyproject.toml").read_text())
    dist = metadata.distribution("dardatech-platform")
    actual = json.loads(dist.read_text("direct_url.json") or "{}").get("vcs_info", {}).get("commit_id")
    if pins != [actual]:
        raise SystemExit("Install the full platform Git pin with uv sync --locked first")
    sync(root, args.update, Path(__file__).parent / "conventions", actual)


if __name__ == "__main__":
    main()
