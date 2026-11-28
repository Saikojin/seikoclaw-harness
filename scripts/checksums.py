#!/usr/bin/env python3
"""
SHA-256 Release Checksums Generator & Verifier for SeikoClaw Harness.

Adapted from Hayden Smith's Floorplan (`tools/checksums.mjs`, MIT License).
Generates or checks `CHECKSUMS.txt` covering all core harness execution surfaces:
  - seikoclaw.py
  - openbrain/ (*.py, schema.sql)
  - scripts/ (*.py, *.mjs, *.js, *.ps1, *.sh)
  - .agents/hooks/ & .agents/hooks.json
  - .agents/rules/

Usage:
    python scripts/checksums.py                         # write CHECKSUMS.txt
    python scripts/checksums.py --check [root_dir]      # verify against CHECKSUMS.txt
    python scripts/checksums.py --list custom.txt ...   # use alternate checksum file
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from typing import Dict, List, Tuple

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

_REPO_ROOT = Path(__file__).resolve().parent.parent

_ALLOWED_SCRIPT_EXTS = {".py", ".mjs", ".js", ".ps1", ".sh", ".sql", ".json", ".md", ".txt"}
_SKIP_PARTS = {"__pycache__", ".pytest_cache", "chroma_db", "node_modules", ".git"}

CORE_SURFACES = [
    "seikoclaw.py",
    "openbrain",
    "scripts",
    ".agents/hooks.json",
    ".agents/hooks",
    ".agents/rules",
]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_surface_files(root: Path) -> List[str]:
    """Return sorted relative POSIX paths for all core harness execution surfaces."""
    found: List[str] = []
    for surface in CORE_SURFACES:
        p = root / surface
        if not p.exists():
            continue
        if p.is_file():
            found.append(p.relative_to(root).as_posix())
            continue
        for item in p.rglob("*"):
            if not item.is_file():
                continue
            rel_parts = set(item.relative_to(root).parts)
            if rel_parts & _SKIP_PARTS:
                continue
            if item.suffix.lower() not in _ALLOWED_SCRIPT_EXTS:
                continue
            if item.name.endswith((".db", ".db.bak")):
                continue
            found.append(item.relative_to(root).as_posix())
    return sorted(set(found))


def write_checksums(root: Path, out_file: Path) -> int:
    files = collect_surface_files(root)
    lines = [
        "# SeikoClaw Harness: SHA-256 of core execution surfaces (CLI, OpenBrain, scripts, hooks, rules).",
        "# Verify integrity: python scripts/checksums.py --check",
    ]
    for rel in files:
        lines.append(f"{_sha256(root / rel)}  {rel}")
    out_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(files)


def parse_checksum_file(list_file: Path) -> Dict[str, str]:
    want: Dict[str, str] = {}
    for line in list_file.read_text(encoding="utf-8").splitlines():
        if len(line) > 66 and line[64:66] == "  ":
            digest = line[:64]
            if all(c in "0123456789abcdef" for c in digest):
                want[line[66:]] = digest
    return want


def check_checksums(root: Path, list_file: Path) -> Tuple[bool, Dict[str, List[str]], int]:
    """Compare `root` against `list_file`. Returns (ok, diffs, expected_count)."""
    if not list_file.exists():
        return False, {"changed": [], "extra": [], "missing": ["CHECKSUMS.txt"]}, 0

    want = parse_checksum_file(list_file)
    have = collect_surface_files(root)
    have_set = set(have)

    changed = [f for f in have if f in want and want[f] != _sha256(root / f)]
    extra = [f for f in have if f not in want]
    missing = [f for f in sorted(want) if f not in have_set]

    ok = not changed and not extra and not missing
    return ok, {"changed": changed, "extra": extra, "missing": missing}, len(want)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate or verify SeikoClaw SHA-256 release checksums")
    parser.add_argument("--check", nargs="?", const=".", metavar="DIR", help="Verify DIR against CHECKSUMS.txt")
    parser.add_argument("--root", type=str, default=str(_REPO_ROOT), help="Harness root directory when writing")
    parser.add_argument("--list", dest="list_file", type=str, default=str(_REPO_ROOT / "CHECKSUMS.txt"), help="Path to checksums file")
    args = parser.parse_args()

    list_path = Path(args.list_file).resolve()

    if args.check is None:
        root = Path(args.root).resolve()
        count = write_checksums(root, list_path)
        print(f"[OK] Wrote {list_path.name} ({count} core harness files)")
        return 0

    target = Path(args.check).resolve() if args.check != "." else _REPO_ROOT
    ok, diffs, total = check_checksums(target, list_path)
    if ok:
        print(f"[OK] {target} matches {list_path.name}: all {total} files are identical.")
        return 0

    print(f"[FAIL] {target} does not match {list_path.name}:")
    for label, key in [("Changed", "changed"), ("Not in manifest", "extra"), ("Missing", "missing")]:
        if diffs[key]:
            print(f"  {label}:")
            for f in diffs[key]:
                print(f"    {f}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
