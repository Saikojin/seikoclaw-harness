#!/usr/bin/env python3
"""
SeikoClaw Contract Validator & Same-Commit Sync Checker.

Validates `app_contract.json` (seikoclaw.app_contract.v1) and
`mechanic_contract.json` (seikoclaw.mechanic_contract.v1), and enforces the
"change the contract in the same commit as the code" invariant whenever files
listed in `public_api_paths` are modified.

Usage:
    python scripts/check_contract_sync.py --contract app_contract.json
    python scripts/check_contract_sync.py --contract app_contract.json --changed-files src/api/orders.ts app_contract.json
    python scripts/check_contract_sync.py --contract app_contract.json --git-diff HEAD~1..HEAD --json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

VALID_SCHEMAS = {
    "seikoclaw.app_contract.v1",
    "seikoclaw.mechanic_contract.v1",
}
VALID_SURFACES = {"web", "api", "desktop", "cli", "game"}


def _norm(path_str: str) -> str:
    return path_str.replace("\\", "/").lstrip("./")


def validate_contract_data(data: Any) -> Tuple[bool, List[str]]:
    """Validate structure and mandatory fields of an app or mechanic contract."""
    errors: List[str] = []
    if not isinstance(data, dict):
        return False, ["Contract root must be a JSON object."]

    schema = data.get("schema")
    if schema not in VALID_SCHEMAS:
        errors.append(f"Invalid or missing 'schema': expected one of {sorted(VALID_SCHEMAS)}, got {schema!r}.")

    version = data.get("contract_version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        errors.append(f"'contract_version' must be a positive integer, got {version!r}.")

    module_name = data.get("app_module") or data.get("gameplay_module")
    if not isinstance(module_name, str) or not module_name.strip():
        errors.append("Missing non-empty 'app_module' (or 'gameplay_module').")

    surface_type = data.get("surface_type")
    if surface_type is not None and surface_type not in VALID_SURFACES:
        errors.append(f"Invalid 'surface_type' {surface_type!r}; expected one of {sorted(VALID_SURFACES)}.")

    for section in ("state", "events", "commands"):
        items = data.get(section)
        if not isinstance(items, list) or len(items) == 0:
            errors.append(f"'{section}' must be a non-empty list.")
            continue
        seen_names = set()
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"'{section}[{idx}]' must be an object.")
                continue
            name = item.get("name")
            if not isinstance(name, str) or not name.strip():
                errors.append(f"'{section}[{idx}]' missing non-empty 'name'.")
            elif name in seen_names:
                errors.append(f"Duplicate name {name!r} in '{section}'.")
            else:
                seen_names.add(name)

    endpoints = data.get("endpoints")
    if endpoints is not None:
        if not isinstance(endpoints, list):
            errors.append("'endpoints' must be a list when provided.")
        else:
            seen_ep = set()
            for idx, ep in enumerate(endpoints):
                if not isinstance(ep, dict):
                    errors.append(f"'endpoints[{idx}]' must be an object.")
                    continue
                ep_name = ep.get("name")
                if not isinstance(ep_name, str) or not ep_name.strip():
                    errors.append(f"'endpoints[{idx}]' missing non-empty 'name'.")
                elif ep_name in seen_ep:
                    errors.append(f"Duplicate endpoint name {ep_name!r}.")
                else:
                    seen_ep.add(ep_name)
                if not isinstance(ep.get("path"), str) or not ep.get("path", "").strip():
                    errors.append(f"'endpoints[{idx}]' missing non-empty 'path'.")

    public_paths = data.get("public_api_paths")
    if not isinstance(public_paths, list) or len(public_paths) == 0:
        errors.append("'public_api_paths' must be a non-empty list of relative file or directory paths.")
    else:
        for idx, p in enumerate(public_paths):
            if not isinstance(p, str) or not p.strip():
                errors.append(f"'public_api_paths[{idx}]' must be a non-empty string.")

    return len(errors) == 0, errors


def _matches_public_path(changed_file: str, public_path: str) -> bool:
    cf = _norm(changed_file)
    pp = _norm(public_path).rstrip("/")
    return cf == pp or cf.startswith(pp + "/")


def check_contract_sync(
    contract_path: Path,
    changed_files: Optional[Sequence[str]] = None,
    workspace_root: Optional[Path] = None,
    check_files_exist: bool = False,
) -> Dict[str, Any]:
    """
    Validate contract JSON and verify same-commit contract sync against changed_files.
    """
    result: Dict[str, Any] = {
        "ok": False,
        "contract_path": str(contract_path),
        "schema_errors": [],
        "missing_public_paths": [],
        "touched_public_paths": [],
        "contract_modified": False,
        "sync_violation": False,
        "summary": "",
    }

    if not contract_path.exists():
        result["schema_errors"].append(f"Contract file not found: {contract_path}")
        result["summary"] = "Contract file missing."
        return result

    try:
        data = json.loads(contract_path.read_text(encoding="utf-8"))
    except Exception as exc:
        result["schema_errors"].append(f"Failed to parse contract JSON: {exc}")
        result["summary"] = "Invalid JSON in contract file."
        return result

    valid, schema_errors = validate_contract_data(data)
    result["schema_errors"] = schema_errors
    if not valid:
        result["summary"] = f"Contract schema validation failed ({len(schema_errors)} error(s))."
        return result

    root = (workspace_root or contract_path.parent).resolve()
    public_paths = data["public_api_paths"]

    if check_files_exist:
        missing = [p for p in public_paths if not (root / _norm(p)).exists()]
        result["missing_public_paths"] = missing
        if missing:
            result["summary"] = f"Missing public_api_paths on disk: {', '.join(missing)}"
            return result

    if changed_files is not None:
        try:
            rel_contract = _norm(str(contract_path.resolve().relative_to(root)))
        except ValueError:
            rel_contract = _norm(contract_path.name)

        norm_changed = [_norm(f) for f in changed_files if f and f.strip()]
        contract_modified = any(
            cf == rel_contract or cf.endswith("/" + rel_contract)
            for cf in norm_changed
        )
        touched_public = [
            cf for cf in norm_changed
            if any(_matches_public_path(cf, pp) for pp in public_paths)
        ]

        result["contract_modified"] = contract_modified
        result["touched_public_paths"] = touched_public

        if touched_public and not contract_modified:
            result["sync_violation"] = True
            result["summary"] = (
                f"Contract sync violation: public API path(s) modified without updating '{rel_contract}' "
                f"in the same commit: {', '.join(touched_public)}"
            )
            return result

    result["ok"] = True
    result["summary"] = (
        f"Contract '{contract_path.name}' valid "
        f"(v{data['contract_version']}, {len(data['commands'])} commands, "
        f"{len(data['events'])} events, {len(data['state'])} state fields)."
    )
    return result


def get_git_changed_files(git_diff_spec: str, cwd: Path) -> List[str]:
    """Return list of changed files for a git diff range (e.g. 'HEAD~1..HEAD' or '--cached')."""
    cmd = ["git", "diff", "--name-only"]
    if git_diff_spec == "--cached":
        cmd.append("--cached")
    else:
        cmd.append(git_diff_spec)
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"git diff failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate SeikoClaw app/mechanic contract and same-commit sync.")
    parser.add_argument("--contract", required=True, help="Path to app_contract.json or mechanic_contract.json")
    parser.add_argument("--root", default=None, help="Workspace root directory (defaults to contract parent dir)")
    parser.add_argument("--changed-files", nargs="*", default=None, help="Explicit list of changed workspace-relative files")
    parser.add_argument("--git-diff", "--git-range", dest="git_diff", default=None, help="Git diff spec to inspect (e.g. 'HEAD~1..HEAD', 'origin/main...HEAD', or '--cached')")
    parser.add_argument("--check-files-exist", action="store_true", help="Verify all public_api_paths exist on disk")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args(argv)

    contract_path = Path(args.contract).resolve()
    root = Path(args.root).resolve() if args.root else contract_path.parent

    changed_files: Optional[List[str]] = args.changed_files
    if args.git_diff is not None:
        try:
            changed_files = get_git_changed_files(args.git_diff, root)
        except RuntimeError as exc:
            if args.json:
                print(json.dumps({"ok": False, "summary": str(exc)}, indent=2))
            else:
                print(f"[FAIL] {exc}", file=sys.stderr)
            return 1

    report = check_contract_sync(
        contract_path=contract_path,
        changed_files=changed_files,
        workspace_root=root,
        check_files_exist=args.check_files_exist,
    )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        prefix = "[OK]" if report["ok"] else "[FAIL]"
        print(f"{prefix} {report['summary']}")
        for err in report["schema_errors"]:
            print(f"  - {err}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
