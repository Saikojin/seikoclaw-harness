#!/usr/bin/env python3
"""
Deterministic Harness Hygiene Intake Probe for the `harness-hygiene` Factory Line.

Runs zero-token deterministic checks (always-injected context bloat, SHA-256
release checksums, and static pre-flight health) and emits structured candidate
jobs with deterministic subject_key + symptom pairs for LineRunner deduplication.

Usage:
    python scripts/intake_harness_hygiene.py [--root .] [--check-plugins]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.audit_context_bloat import audit_context_bloat
from scripts.checksums import check_checksums
from scripts.preflight_health import run_preflight

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def collect_hygiene_candidates(
    root: str | Path = ".",
    check_plugins: bool = False,
    plugins_dir: Optional[str | Path] = None,
    max_tokens: int = 6000,
) -> Dict[str, Any]:
    root_path = Path(root).resolve()
    candidates: List[Dict[str, Any]] = []

    # 1. Context bloat, duplicate rules, and stale path references
    bloat = audit_context_bloat(
        root=root_path,
        check_plugins=check_plugins,
        plugins_dir=plugins_dir,
        max_tokens=max_tokens,
    )
    for dup in bloat.get("duplicates", []):
        pair_key = "|".join(sorted([dup["file_a"], dup["file_b"]]))
        candidates.append(
            {
                "subject_key": f"duplicate-rule:{pair_key}",
                "symptom": f"{dup['kind']}-sim-{dup['similarity']}",
                "title": f"Deduplicate overlapping rule files ({dup['file_a']} vs {dup['file_b']})",
                "description": (
                    f"audit_context_bloat detected {dup['kind']} overlap (similarity {dup['similarity']}, "
                    f"~{dup['wasted_est_tokens']} wasted tokens) between {dup['file_a']} and {dup['file_b']}."
                ),
                "priority": 1,
                "verify_command": "python scripts/audit_context_bloat.py --fail-on-duplicates",
            }
        )

    for stale in bloat.get("stale_references", []):
        candidates.append(
            {
                "subject_key": f"stale-ref:{stale['file']}:{stale['missing_path']}",
                "symptom": "missing-referenced-path",
                "title": f"Fix stale path `{stale['missing_path']}` in {stale['file']}",
                "description": f"Always-loaded rule file {stale['file']} references non-existent path `{stale['missing_path']}`.",
                "priority": 2,
                "verify_command": "python scripts/audit_context_bloat.py --fail-on-stale",
            }
        )

    if bloat.get("over_budget"):
        candidates.append(
            {
                "subject_key": "context-budget:always-injected",
                "symptom": f"over-budget-{bloat['max_tokens']}",
                "title": f"Trim always-injected context ({bloat['total_est_tokens']}/{bloat['max_tokens']} est. tokens)",
                "description": (
                    f"Always-injected context footprint is ~{bloat['total_est_tokens']} tokens, "
                    f"exceeding the {bloat['max_tokens']} token budget."
                ),
                "priority": 2,
                "verify_command": f"python scripts/audit_context_bloat.py --max-tokens {bloat['max_tokens']} --fail-on-budget",
            }
        )

    # 2. Core SHA-256 Checksums drift (if CHECKSUMS.txt exists in root)
    ck_file = root_path / "CHECKSUMS.txt"
    if ck_file.is_file():
        ck_ok, ck_diffs, _ = check_checksums(root_path, ck_file)
        if not ck_ok:
            changed = sorted(ck_diffs.get("changed", []) + ck_diffs.get("extra", []) + ck_diffs.get("missing", []))
            candidates.append(
                {
                    "subject_key": "checksums:core-surfaces",
                    "symptom": "drift:" + ",".join(changed[:5]),
                    "title": f"Reconcile CHECKSUMS.txt drift ({len(changed)} file(s))",
                    "description": f"Core harness files drifted from CHECKSUMS.txt: {', '.join(changed[:10])}.",
                    "priority": 1,
                    "verify_command": "python scripts/checksums.py --check",
                }
            )

    # 3. High-severity static pre-flight health findings
    pf = run_preflight(str(root_path))
    for issue in pf.get("issues", []):
        if str(issue.get("severity", "")).lower() == "high":
            fpath = str(issue.get("file") or "workspace")
            line_no = issue.get("line")
            kind = str(issue.get("kind") or "preflight-high")
            title = str(issue.get("title") or kind).strip()
            hint = str(issue.get("hint") or "").strip()
            loc = f"{fpath}:{line_no}" if line_no is not None else fpath
            candidates.append(
                {
                    "subject_key": f"preflight:{kind}:{loc}",
                    "symptom": title[:120],
                    "title": f"Fix high-severity preflight finding ({kind}) in {loc}",
                    "description": f"{title}. {hint}".strip() if hint else title,
                    "priority": 0,
                    "verify_command": "python scripts/preflight_health.py . --fail-on-high",
                }
            )

    return {
        "root": str(root_path),
        "candidates": candidates,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Emit harness-hygiene factory line candidates as JSON.")
    parser.add_argument("--root", type=str, default=str(_REPO_ROOT), help="Workspace root to scan.")
    parser.add_argument("--check-plugins", action="store_true", help="Include installed plugin rules in bloat scan.")
    parser.add_argument("--plugins-dir", type=str, default=None, help="Override plugins directory.")
    parser.add_argument("--max-tokens", type=int, default=6000, help="Context token budget.")
    args = parser.parse_args(argv)

    result = collect_hygiene_candidates(
        root=args.root,
        check_plugins=args.check_plugins,
        plugins_dir=args.plugins_dir,
        max_tokens=args.max_tokens,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
