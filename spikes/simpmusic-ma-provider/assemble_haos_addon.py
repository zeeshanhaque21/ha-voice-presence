#!/usr/bin/env python3
"""Assemble a self-contained local HAOS add-on build directory."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

SPIKE_ROOT = Path(__file__).resolve().parent
TEMPLATE_ROOT = SPIKE_ROOT / "haos-addon"
PROVIDER_ROOT = SPIKE_ROOT / "provider" / "simpmusic"
REQUIRED_TEMPLATE_FILES = ("config.yaml", "Dockerfile", "apparmor.txt", "DOCS.md")


def _tree_digest(root: Path) -> str:
    """Return a stable SHA-256 digest for the files beneath root."""
    digest = hashlib.sha256()
    for path in sorted(
        candidate for candidate in root.rglob("*") if candidate.is_file()
    ):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def assemble(output: Path) -> Path:
    """Copy the add-on template and canonical provider into a new directory."""
    missing = [
        name for name in REQUIRED_TEMPLATE_FILES if not (TEMPLATE_ROOT / name).is_file()
    ]
    if missing:
        raise FileNotFoundError(f"missing add-on template files: {', '.join(missing)}")
    if not (PROVIDER_ROOT / "manifest.json").is_file():
        raise FileNotFoundError("canonical SimpMusic provider manifest is missing")
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")

    shutil.copytree(TEMPLATE_ROOT, output)
    shutil.copytree(PROVIDER_ROOT, output / "simpmusic")
    metadata = {
        "provider_source": "provider/simpmusic",
        "provider_sha256": _tree_digest(PROVIDER_ROOT),
        "template_sha256": _tree_digest(TEMPLATE_ROOT),
    }
    (output / "assembly.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return output


def main() -> None:
    """Parse the destination and assemble the add-on."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="new directory for the HAOS build context"
    )
    args = parser.parse_args()
    print(assemble(args.output.resolve()))


if __name__ == "__main__":
    main()
