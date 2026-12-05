#!/usr/bin/env python3
"""Zero-dependency UI adherence scanner driven by adherence.rules.json."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

IGNORED_DIRS = {"node_modules", ".git", "dist", "build", ".venv"}

DEFAULT_RULES_PATH = (
    Path(__file__).resolve().parent.parent
    / ".agents"
    / "skills"
    / "seikoclaw-frontend-taste"
    / "references"
    / "adherence.rules.json"
)


def load_rules(rules_path: Path) -> list[dict[str, Any]]:
    """Load and compile regex patterns from adherence.rules.json."""
    with rules_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    compiled = []
    for rule in data.get("rules", []):
        compiled.append(
            {
                **rule,
                "_regex": re.compile(rule["pattern"]),
                "_extensions": set(rule.get("appliesTo", [])),
            }
        )
    return compiled


def iter_target_files(target: Path) -> list[Path]:
    """Yield files under target, skipping ignored directories."""
    if target.is_file():
        return [target]
    if not target.is_dir():
        return []

    files: list[Path] = []
    for root, dirs, filenames in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
        for name in sorted(filenames):
            files.append(Path(root) / name)
    return files


def scan_file(file_path: Path, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Scan a single file against applicable rules."""
    ext = file_path.suffix.lower()
    applicable = [r for r in rules if not r["_extensions"] or ext in r["_extensions"]]
    if not applicable:
        return []

    try:
        content = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    violations: list[dict[str, Any]] = []
    for line_no, line in enumerate(content.splitlines(), start=1):
        for rule in applicable:
            if rule["_regex"].search(line):
                violations.append(
                    {
                        "file": str(file_path),
                        "line": line_no,
                        "ruleId": rule["id"],
                        "severity": rule["severity"],
                        "message": rule["message"],
                        "fixHint": rule["fixHint"],
                    }
                )
    return violations


def scan_path(target: Path, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Scan a file or directory and return all violations."""
    violations: list[dict[str, Any]] = []
    for file_path in iter_target_files(target):
        violations.extend(scan_file(file_path, rules))
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scan frontend files for UI adherence violations."
    )
    parser.add_argument("path", help="Target file or directory to scan.")
    parser.add_argument(
        "--rules",
        default=str(DEFAULT_RULES_PATH),
        help="Path to adherence.rules.json",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Emit machine-readable JSON output.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail on warnings as well as errors.",
    )
    args = parser.parse_args(argv)

    target = Path(args.path)
    rules_path = Path(args.rules)

    if not target.exists():
        print(f"Error: target path does not exist: {target}", file=sys.stderr)
        return 1
    if not rules_path.is_file():
        print(f"Error: rules file does not exist: {rules_path}", file=sys.stderr)
        return 1

    rules = load_rules(rules_path)
    violations = scan_path(target, rules)

    error_count = sum(1 for v in violations if v["severity"] == "error")
    warning_count = sum(1 for v in violations if v["severity"] == "warning")

    if args.json_output:
        payload = {
            "target": str(target),
            "violations": violations,
            "summary": {
                "total": len(violations),
                "errors": error_count,
                "warnings": warning_count,
            },
        }
        print(json.dumps(payload, indent=2))
    else:
        for v in violations:
            print(
                f"{v['file']}:{v['line']} [{v['severity'].upper()}] "
                f"{v['ruleId']}: {v['message']} -> {v['fixHint']}"
            )
        print(
            f"Scanned {target}: {error_count} error(s), {warning_count} warning(s)."
        )

    if args.strict:
        return 1 if violations else 0
    return 1 if error_count > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
