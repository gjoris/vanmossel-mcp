"""Release helper: check the tag against pyproject's version and print the
matching CHANGELOG.md section (used as the GitHub release notes).

    python scripts/release_notes.py v1.0.0 [repo_dir]
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path


def check_tag(tag: str, version: str) -> str:
    m = re.fullmatch(r"v(\d+\.\d+\.\d+(?:[-.][0-9A-Za-z.]+)?)", tag)
    if not m:
        raise SystemExit(f"{tag!r} is not a release tag (expected vX.Y.Z)")
    if m.group(1) != version:
        raise SystemExit(f"tag {tag} does not match pyproject version {version}")
    return version


def section(changelog: str, version: str) -> str:
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", changelog, re.M | re.S)
    body = m.group(1).strip() if m else ""
    if not body:
        raise SystemExit(f"no changelog entry for {version}")
    return body


def main(argv: list[str]) -> None:
    tag = argv[0]
    root = Path(argv[1]) if len(argv) > 1 else Path(".")
    version = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    check_tag(tag, version)
    print(section((root / "CHANGELOG.md").read_text("utf-8"), version))


if __name__ == "__main__":
    main(sys.argv[1:])
