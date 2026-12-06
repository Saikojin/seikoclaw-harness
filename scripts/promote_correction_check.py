#!/usr/bin/env python3
"""Deterministic Rule 05 check-promotion CLI (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


_GUARD_KEYWORDS = re.compile(
    r"\b(rm\s+-rf|git\s+push|force\s+push|never\s+run|don't\s+run|do\s+not\s+run|"
    r"shell|command|cli|hook|block|delete|drop\s+table|secret|token|credential|sudo)\b",
    re.IGNORECASE,
)
_LINTER_KEYWORDS = re.compile(
    r"\b(import|lint|linter|syntax|banned\s+api|deprecated|unused|type\s+hint|"
    r"annotation|file\s+location|formatting|ruff|eslint|flake8)\b",
    re.IGNORECASE,
)
_PYTEST_KEYWORDS = re.compile(
    r"\b(test|pytest|regression|invariant|assert|return|parse|crash|exception|"
    r"fail|output|function|method|endpoint|bug|edge\s+case)\b",
    re.IGNORECASE,
)


def classify_correction(correction: str) -> Dict[str, Any]:
    """Deterministically classify a correction into mechanical vs judgment."""
    text = (correction or "").strip()
    if not text:
        return {
            "ok": False,
            "kind": "classify",
            "error": "Correction text must not be empty.",
        }

    if _GUARD_KEYWORDS.search(text):
        return {
            "ok": True,
            "kind": "classify",
            "classification": "mechanical",
            "target": "guard-hook",
            "rationale": "Correction references a dangerous command, shell action, or secret/hook boundary that can be blocked deterministically.",
        }
    if _LINTER_KEYWORDS.search(text):
        return {
            "ok": True,
            "kind": "classify",
            "classification": "mechanical",
            "target": "linter-rule",
            "rationale": "Correction targets a syntactic, import, or static-analysis rule enforceable by a linter.",
        }
    if _PYTEST_KEYWORDS.search(text):
        return {
            "ok": True,
            "kind": "classify",
            "classification": "mechanical",
            "target": "pytest-regression",
            "rationale": "Correction describes a reproducible behavior or invariant that can be locked in with a pytest regression test.",
        }

    return {
        "ok": True,
        "kind": "classify",
        "classification": "judgment",
        "target": "standards-doc",
        "rationale": "Correction involves design judgment, tone, or cross-file consistency not reducible to a deterministic check.",
    }


def _compile_portable_regex(pattern: str) -> Tuple[Optional[re.Pattern[str]], Optional[str]]:
    """Compile regex after normalizing POSIX [:space:] -> \\s for JS/Python compatibility."""
    normalized = pattern.replace("[:space:]", r"\s")
    try:
        return re.compile(normalized), None
    except re.error as exc:
        return None, f"Invalid regex: {exc}"


def promote_guard(
    pattern: str,
    reason: str,
    must_block: str,
    must_allow: Optional[str] = None,
    patterns_file: str = ".agents/hooks/dangerous-patterns.txt",
) -> Tuple[int, Dict[str, Any]]:
    """Validate regex against must-block/must-allow and idempotently append to patterns_file."""
    compiled, err = _compile_portable_regex(pattern)
    if err or compiled is None:
        return 1, {"ok": False, "kind": "guard", "error": err or "Regex compilation failed"}

    if not compiled.search(must_block):
        return 1, {
            "ok": False,
            "kind": "guard",
            "error": f"Pattern did not match --must-block input: {must_block!r}",
        }

    if must_allow is not None and compiled.search(must_allow):
        return 1, {
            "ok": False,
            "kind": "guard",
            "error": f"Pattern matched --must-allow input: {must_allow!r}",
        }

    target_path = Path(patterns_file)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    existing_lines = []
    if target_path.exists():
        existing_lines = target_path.read_text(encoding="utf-8").splitlines()

    if pattern in existing_lines:
        return 0, {
            "ok": True,
            "kind": "guard",
            "status": "already_present",
            "pattern": pattern,
            "patterns_file": str(target_path),
        }

    entry = f"# Correction check: {reason}\n{pattern}\n"
    with target_path.open("a", encoding="utf-8") as fh:
        if existing_lines and existing_lines[-1].strip():
            fh.write("\n")
        fh.write(entry)

    return 0, {
        "ok": True,
        "kind": "guard",
        "status": "added",
        "pattern": pattern,
        "patterns_file": str(target_path),
    }


def _sanitize_slug(slug: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]+", "_", slug.strip().lower()).strip("_")
    return cleaned or "unnamed"


def promote_pytest(
    slug: str,
    correction: str,
    out_dir: str = "tests",
    trigger: str = "",
    invariant: str = "",
    force: bool = False,
) -> Tuple[int, Dict[str, Any]]:
    """Idempotently generate a pytest regression skeleton."""
    safe_slug = _sanitize_slug(slug)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    file_path = out_path / f"test_regression_{safe_slug}.py"

    if file_path.exists() and not force:
        return 0, {
            "ok": True,
            "kind": "pytest",
            "status": "already_exists",
            "path": str(file_path),
        }

    trigger_text = trigger or "Describe the input or action that triggered the mistake."
    invariant_text = invariant or "Assert the expected invariant holds."
    content = (
        f'"""Regression test for Rule 05 correction: {safe_slug}.\n\n'
        f"Correction: {correction}\n"
        f"Trigger: {trigger_text}\n"
        f"Invariant: {invariant_text}\n"
        '"""\n\n'
        f"def test_regression_{safe_slug}() -> None:\n"
        f"    # Trigger: {trigger_text}\n"
        f"    # Invariant: {invariant_text}\n"
        f"    assert True\n"
    )
    file_path.write_text(content, encoding="utf-8")
    return 0, {
        "ok": True,
        "kind": "pytest",
        "status": "created",
        "path": str(file_path),
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Promote user corrections into deterministic checks (Rule 05)."
    )
    parser.add_argument(
        "--kind",
        required=True,
        choices=["classify", "guard", "pytest"],
        help="Promotion mode.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    parser.add_argument("--correction", help="Correction text (classify, pytest).")
    parser.add_argument("--pattern", help="Regex pattern (guard).")
    parser.add_argument("--reason", help="Reason comment for guard pattern (guard).")
    parser.add_argument("--must-block", help="Command/input that must match (guard).")
    parser.add_argument("--must-allow", help="Command/input that must NOT match (guard).")
    parser.add_argument(
        "--patterns-file",
        default=".agents/hooks/dangerous-patterns.txt",
        help="Target patterns file (guard).",
    )
    parser.add_argument("--slug", help="Regression test slug (pytest).")
    parser.add_argument("--out-dir", default="tests", help="Output directory (pytest).")
    parser.add_argument("--trigger", default="", help="Trigger description (pytest).")
    parser.add_argument("--invariant", default="", help="Invariant description (pytest).")
    parser.add_argument("--force", action="store_true", help="Overwrite existing test file (pytest).")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.kind == "classify":
        if not args.correction:
            parser.error("--correction is required for --kind classify")
        result = classify_correction(args.correction)
        code = 0 if result.get("ok") else 1
    elif args.kind == "guard":
        if not args.pattern or not args.reason or not args.must_block:
            parser.error("--pattern, --reason, and --must-block are required for --kind guard")
        code, result = promote_guard(
            pattern=args.pattern,
            reason=args.reason,
            must_block=args.must_block,
            must_allow=args.must_allow,
            patterns_file=args.patterns_file,
        )
    else:  # pytest
        if not args.slug or not args.correction:
            parser.error("--slug and --correction are required for --kind pytest")
        code, result = promote_pytest(
            slug=args.slug,
            correction=args.correction,
            out_dir=args.out_dir,
            trigger=args.trigger,
            invariant=args.invariant,
            force=args.force,
        )

    if args.json:
        print(json.dumps(result))
    else:
        if result.get("ok"):
            print(json.dumps(result, indent=2))
        else:
            print(f"ERROR: {result.get('error', 'unknown error')}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
