#!/usr/bin/env python3
"""
SeikoClaw Spec Coverage Guard ("Make tests the specification").

Reads an `app_contract.json` or `mechanic_contract.json` file, enumerates every
declared contract item (commands, command error_states, events, endpoints,
endpoint status_codes, ui_states, requirements), and verifies that automated
tests cover every item. Fails with exit code 1 and names every missing item.

Usage:
    python scripts/check_spec_coverage.py --contract app_contract.json --tests tests/
    python scripts/check_spec_coverage.py --contract app_contract.json --tests tests/ --strict-tags --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

TEST_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".cs", ".gd", ".rb", ".go", ".rs"}
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".pytest_cache", "dist", "build", ".venv", "venv"}

# Matches explicit annotations like:
#   @spec-covers command:submit_order
#   // covers: endpoint:create_order:status:401
#   # covers: ui_state:worst_case
_TAG_RE = re.compile(r"(?:@spec-covers|covers\s*:)\s*([A-Za-z0-9_.:/\-]+)")


def extract_contract_items(contract: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Extract all testable specification items from an app_contract.v1 or
    mechanic_contract.v1 payload.

    Each item has:
      - id: canonical identifier (e.g. 'command:cancel_order', 'ui_state:worst_case')
      - kind: category name
      - token: core symbol name used for relaxed text matching
    """
    items: List[Dict[str, str]] = []

    for cmd in contract.get("commands", []) or []:
        if not isinstance(cmd, dict) or not cmd.get("name"):
            continue
        name = str(cmd["name"]).strip()
        items.append({"id": f"command:{name}", "kind": "command", "token": name})
        for err in cmd.get("error_states", []) or []:
            err_name = str(err).strip()
            if err_name:
                items.append({
                    "id": f"command:{name}:error:{err_name}",
                    "kind": "command_error",
                    "token": err_name,
                    "parent_token": name,
                })

    for evt in contract.get("events", []) or []:
        if not isinstance(evt, dict) or not evt.get("name"):
            continue
        name = str(evt["name"]).strip()
        items.append({"id": f"event:{name}", "kind": "event", "token": name})

    for ep in contract.get("endpoints", []) or []:
        if not isinstance(ep, dict) or not ep.get("name"):
            continue
        name = str(ep["name"]).strip()
        items.append({"id": f"endpoint:{name}", "kind": "endpoint", "token": name})
        for code in ep.get("status_codes", []) or []:
            code_str = str(code).strip()
            if code_str:
                items.append({
                    "id": f"endpoint:{name}:status:{code_str}",
                    "kind": "endpoint_status",
                    "token": code_str,
                    "parent_token": name,
                    "path_token": str(ep.get("path", "")).strip(),
                })

    for ui_state in contract.get("ui_states", []) or []:
        st = str(ui_state).strip()
        if st:
            items.append({"id": f"ui_state:{st}", "kind": "ui_state", "token": st})

    for req in contract.get("requirements", []) or []:
        if isinstance(req, dict):
            rid = str(req.get("id") or req.get("name") or "").strip()
        else:
            rid = str(req).strip()
        if rid:
            items.append({"id": f"requirement:{rid}", "kind": "requirement", "token": rid})

    # Deduplicate preserving order
    seen: Set[str] = set()
    unique: List[Dict[str, str]] = []
    for item in items:
        if item["id"] not in seen:
            seen.add(item["id"])
            unique.append(item)
    return unique


def collect_test_files(test_paths: Sequence[Path]) -> List[Path]:
    files: List[Path] = []
    for p in test_paths:
        if not p.exists():
            continue
        if p.is_file():
            files.append(p)
            continue
        for candidate in p.rglob("*"):
            if not candidate.is_file():
                continue
            if set(candidate.parts) & SKIP_DIRS:
                continue
            if candidate.suffix.lower() in TEST_EXTS:
                files.append(candidate)
    return sorted(set(files))


def _file_covers_item(content: str, explicit_tags: Set[str], item: Dict[str, str], strict_tags: bool) -> bool:
    item_id = item["id"]
    if item_id in explicit_tags:
        return True
    if strict_tags:
        return False

    token = item["token"]
    parent_token = item.get("parent_token")
    path_token = item.get("path_token")

    if item["kind"] == "endpoint_status":
        # Require both the endpoint name (or path) AND the status code in the same test file
        has_ep = (parent_token and re.search(rf"\b{re.escape(parent_token)}\b", content)) or (
            path_token and path_token in content
        )
        has_code = bool(re.search(rf"\b{re.escape(token)}\b", content))
        return bool(has_ep and has_code)

    if item["kind"] == "command_error":
        has_cmd = bool(parent_token and re.search(rf"\b{re.escape(parent_token)}\b", content))
        has_err = bool(re.search(rf"\b{re.escape(token)}\b", content))
        return has_cmd and has_err

    return bool(re.search(rf"\b{re.escape(token)}\b", content))


def evaluate_spec_coverage(
    contract_path: Path,
    test_paths: Sequence[Path],
    strict_tags: bool = False,
) -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "ok": False,
        "contract_path": str(contract_path),
        "test_files_scanned": 0,
        "total_items": 0,
        "covered": [],
        "missing": [],
        "coverage_pct": 0.0,
        "summary": "",
    }

    if not contract_path.exists():
        report["summary"] = f"Contract file not found: {contract_path}"
        return report

    try:
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
    except Exception as exc:
        report["summary"] = f"Failed to parse contract JSON: {exc}"
        return report

    items = extract_contract_items(contract)
    report["total_items"] = len(items)
    if not items:
        report["summary"] = "Contract declares zero testable items (commands/events/endpoints/ui_states/requirements)."
        return report

    test_files = collect_test_files(test_paths)
    report["test_files_scanned"] = len(test_files)

    file_blobs: List[Tuple[str, str, Set[str]]] = []
    for tf in test_files:
        try:
            text = tf.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        tags = set(_TAG_RE.findall(text))
        file_blobs.append((str(tf), text, tags))

    covered: List[Dict[str, Any]] = []
    missing: List[str] = []

    for item in items:
        matched_files = [
            fname for (fname, text, tags) in file_blobs
            if _file_covers_item(text, tags, item, strict_tags=strict_tags)
        ]
        if matched_files:
            covered.append({"id": item["id"], "files": matched_files})
        else:
            missing.append(item["id"])

    report["covered"] = covered
    report["missing"] = missing
    pct = round((len(covered) / len(items)) * 100.0, 2)
    report["coverage_pct"] = pct
    report["ok"] = len(missing) == 0

    if report["ok"]:
        report["summary"] = (
            f"Spec coverage guard PASSED: {len(covered)}/{len(items)} contract items covered "
            f"(100%) across {len(test_files)} test file(s)."
        )
    else:
        report["summary"] = (
            f"Spec coverage guard FAILED: {len(missing)}/{len(items)} contract item(s) missing tests "
            f"({pct}% covered). Missing: {', '.join(missing)}"
        )
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Verify every contract item has automated test coverage.")
    parser.add_argument("--contract", required=True, help="Path to app_contract.json or mechanic_contract.json")
    parser.add_argument("--tests", nargs="+", required=True, help="Test files or directories to scan")
    parser.add_argument(
        "--strict-tags",
        action="store_true",
        help="Require explicit '@spec-covers <id>' or 'covers: <id>' annotations instead of symbol matching",
    )
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    args = parser.parse_args(argv)

    report = evaluate_spec_coverage(
        contract_path=Path(args.contract).resolve(),
        test_paths=[Path(p).resolve() for p in args.tests],
        strict_tags=args.strict_tags,
    )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        prefix = "[OK]" if report["ok"] else "[FAIL]"
        print(f"{prefix} {report['summary']}")
        if report["missing"]:
            print("Missing coverage for:")
            for item_id in report["missing"]:
                print(f"  - {item_id}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
