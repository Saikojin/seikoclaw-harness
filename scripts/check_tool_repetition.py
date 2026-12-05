#!/usr/bin/env python3
"""Standalone CLI to detect interleaved and asymmetric tool repetition loops."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from openbrain.watchdog import HealthPatrol  # noqa: E402


def _iter_records(path: Path) -> Iterable[Dict[str, Any]]:
    raw_text = path.read_text(encoding="utf-8", errors="replace").strip()
    if not raw_text:
        return []

    if raw_text.startswith("["):
        try:
            data = json.loads(raw_text)
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict)]
        except json.JSONDecodeError:
            pass

    records: List[Dict[str, Any]] = []
    for line in raw_text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            records.append(obj)
    return records


def _extract_action(record: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    action_type = record.get("action_type") or record.get("tool")
    if not action_type or not isinstance(action_type, str):
        return None

    target = record.get("target")
    if target is None:
        target = record.get("args", "")

    result = record.get("result")
    if result is None:
        result = record.get("output", "")

    if "success" in record:
        success = bool(record["success"])
    elif "is_error" in record:
        success = not bool(record["is_error"])
    elif "error" in record:
        success = not bool(record["error"])
    else:
        success = True

    return {
        "action_type": action_type,
        "target": target,
        "result_snippet": str(result),
        "success": success,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check an action log or transcript JSONL/JSON for tool repetition loops."
    )
    parser.add_argument("path", help="Path to JSONL or JSON action log")
    parser.add_argument(
        "--fail-threshold",
        type=int,
        default=3,
        help="Repetition threshold for failed actions (default: 3)",
    )
    parser.add_argument(
        "--success-threshold",
        type=int,
        default=10,
        help="Repetition threshold for successful actions (default: 10)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Emit machine-readable JSON output",
    )
    args = parser.parse_args(argv)

    log_path = Path(args.path)
    if not log_path.exists():
        msg = f"Input file not found: {log_path}"
        if args.json_output:
            print(json.dumps({"error": msg, "is_spinning": False}))
        else:
            print(msg, file=sys.stderr)
        return 1

    patrol = HealthPatrol(
        spin_threshold=args.fail_threshold,
        fail_spin_threshold=args.fail_threshold,
        success_spin_threshold=args.success_threshold,
    )

    for rec in _iter_records(log_path):
        action = _extract_action(rec)
        if action is None:
            continue
        patrol.record_action(
            action["action_type"],
            action["target"],
            result_snippet=action["result_snippet"],
            success=action["success"],
        )

    is_spinning, reason = patrol.check_spin()
    payload = {
        "is_spinning": is_spinning,
        "reason": reason,
        "total_actions": len(patrol.action_history),
        "fail_threshold": args.fail_threshold,
        "success_threshold": args.success_threshold,
    }

    if args.json_output:
        print(json.dumps(payload))
    else:
        if is_spinning:
            print(f"REPETITION_DETECTED: {reason}")
        else:
            print(f"CLEAN: {len(patrol.action_history)} actions checked, no repetition loop detected.")

    return 2 if is_spinning else 0


if __name__ == "__main__":
    sys.exit(main())
