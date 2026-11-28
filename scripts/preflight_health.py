#!/usr/bin/env python3
"""
Zero-Token Static Pre-Flight Health Check for SeikoClaw Harness.

Adapted from Hayden Smith's Floorplan (`scripts/lib/health.mjs`, MIT License).
Runs fast, deterministic static checks before deep security audits or shipping:
  1. Hardcoded secrets in code & committed .env files (via openbrain.secret_scrubber)
  2. Secret-named variables exposed to client bundles (NEXT_PUBLIC_, VITE_, REACT_APP_, etc.)
  3. Supabase SQL migrations missing ROW LEVEL SECURITY or using open mutating policies
  4. Firebase rules (Firestore, Storage, Realtime DB) allowing unrestricted public access
  5. Stripe webhook handlers missing signature verification (constructEvent / construct_event)
  6. Wildcard CORS combined with credentials
  7. Oversized code files (>1,000 LOC) that AI agents struggle to edit safely

Also emits an explicit "What Was Checked" coverage ledger with loud gap alerts
so zero findings on an unrecognized stack is never mistaken for a clean bill of health.

Usage:
    python scripts/preflight_health.py [root] [--json] [--fail-on-high]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

# Ensure repo root is importable when invoked as a standalone script
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from openbrain.secret_scrubber import scan_text_for_secrets, _SECRET_NAME_RE, _PUBLIC_NAME_RE, _to_snake

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

SCHEMA_VERSION = "seikoclaw/preflight-health@1"

_SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
    ".next", ".nuxt", "target", "vendor", "chroma_db", "floorplan", ".pytest_cache",
}

_CODE_EXTS = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java",
    ".kt", ".cs", ".php", ".rb", ".swift", ".vue", ".svelte", ".astro",
}

_CONFIG_EXTS = {
    ".env", ".yml", ".yaml", ".json", ".toml", ".ini", ".cfg", ".conf",
    ".properties", ".sql", ".rules",
}

_CLIENT_PREFIX_RE = re.compile(
    r"\b((?:NEXT_PUBLIC|VITE|REACT_APP|EXPO_PUBLIC|NUXT_PUBLIC|GATSBY)_[A-Z0-9_]+)\b"
)

_SERVER_RUNTIME_RE = re.compile(
    r"\b(?:express\s*\(|FastAPI\s*\(|Flask\s*\(|createServer\s*\(|Deno\.serve\b|Bun\.serve\b|"
    r"new\s+Hono\s*\(|fastify\s*\(|http\.ListenAndServe\b|WebApplication\.CreateBuilder\b)"
)

_ROUTE_DECL_RE = re.compile(
    r"\b(?:app|router|server)\.(?:get|post|put|patch|delete)\s*\("
    r"|@(?:app|router)\.(?:get|post|put|patch|delete|route)\s*\("
    r"|\[Http(?:Get|Post|Put|Patch|Delete)"
    r"|Route::(?:get|post|put|patch|delete|resource|apiResource)\s*\("
)

_STRIPE_EVENT_RE = re.compile(
    r"\b(?:checkout\.session\.completed|invoice\.paid|invoice\.payment_failed|"
    r"payment_intent\.succeeded|customer\.subscription\.(?:created|updated|deleted)|"
    r"stripe-signature)\b",
    re.IGNORECASE,
)

_STRIPE_VERIFY_RE = re.compile(
    r"\b(?:constructEvent|constructEventAsync|construct_event|Webhook\.construct_event)\b"
)

_MAX_FILE_BYTES = 1_000_000  # 1 MB cap (matches Floorplan hostile-content guard)
_OVERSIZED_LOC = 1000


def _list_repo_files(root: Path) -> Tuple[List[Path], Optional[str]]:
    """List files respecting git ls-files when inside a git worktree; fallback to walk."""
    try:
        res = subprocess.run(
            ["git", "--no-optional-locks", "ls-files", "-z"],
            cwd=str(root),
            capture_output=True,
            timeout=15,
        )
        if res.returncode == 0 and res.stdout:
            rel_paths = [p for p in res.stdout.decode("utf-8", errors="replace").split("\x00") if p]
            files = []
            for rp in rel_paths:
                full = root / rp
                if full.is_file() and not any(part in _SKIP_DIRS for part in Path(rp).parts):
                    files.append(full)
            return files, None
    except Exception:
        pass

    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for fname in filenames:
            full = Path(dirpath) / fname
            if full.is_file():
                files.append(full)
    return files, "not a git repo (used filesystem walk)"


def _is_env_file(rel: str) -> bool:
    name = Path(rel).name.lower()
    if name in (".env.example", ".env.sample", ".env.template", ".env.dist"):
        return False
    return name == ".env" or name.startswith(".env.")


def _check_supabase_sql(rel: str, text: str) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    created_tables = [
        m.group(1).strip('"`')
        for m in re.finditer(
            r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:public\.)?([A-Za-z0-9_\"`]+)",
            text,
            re.IGNORECASE,
        )
    ]
    rls_tables = {
        m.group(1).strip('"`').lower()
        for m in re.finditer(
            r"ALTER\s+TABLE\s+(?:ONLY\s+)?(?:public\.)?([A-Za-z0-9_\"`]+)\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY",
            text,
            re.IGNORECASE,
        )
    }
    for tbl in created_tables:
        if tbl.lower() not in rls_tables:
            issues.append({
                "severity": "high",
                "kind": "supabase_rls_missing",
                "file": rel,
                "line": 1,
                "title": f"Supabase table '{tbl}' created without ENABLE ROW LEVEL SECURITY",
                "hint": f"Add: ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY;",
            })

    # Overly permissive mutating policies: FOR (ALL|INSERT|UPDATE|DELETE) ... USING (true) / WITH CHECK (true)
    for m in re.finditer(
        r"CREATE\s+POLICY\s+[^;]*?\bFOR\s+(ALL|INSERT|UPDATE|DELETE)\b[^;]*?(?:USING|WITH\s+CHECK)\s*\(\s*true\s*\)",
        text,
        re.IGNORECASE | re.DOTALL,
    ):
        line = text.count("\n", 0, m.start()) + 1
        issues.append({
            "severity": "high",
            "kind": "supabase_open_policy",
            "file": rel,
            "line": line,
            "title": f"Supabase policy allows unrestricted {m.group(1).upper()} (USING/WITH CHECK true)",
            "hint": "Restrict policy to auth.uid() or an explicit role check.",
        })
    return issues


def _check_firebase_rules(rel: str, text: str) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    name = Path(rel).name.lower()
    if name.endswith(".rules"):
        for m in re.finditer(r"allow\s+(read|write|read\s*,\s*write)\s*:\s*if\s+true\b", text, re.IGNORECASE):
            line = text.count("\n", 0, m.start()) + 1
            issues.append({
                "severity": "high",
                "kind": "firebase_open_rules",
                "file": rel,
                "line": line,
                "title": f"Firebase rules allow unrestricted '{m.group(1)}' access (if true)",
                "hint": "Require request.auth != null and scope access by user/owner ID.",
            })
    elif name == "database.rules.json":
        for m in re.finditer(r'"\.(read|write)"\s*:\s*(?:true|"true")', text):
            line = text.count("\n", 0, m.start()) + 1
            issues.append({
                "severity": "high",
                "kind": "firebase_open_rtdb",
                "file": rel,
                "line": line,
                "title": f"Firebase Realtime Database allows unrestricted .{m.group(1)}",
                "hint": 'Replace with "auth != null" and path-level ownership rules.',
            })
    return issues


def run_preflight(root_dir: str | Path) -> Dict[str, Any]:
    """Run all zero-token static pre-flight checks on `root_dir`."""
    root = Path(root_dir).resolve()
    files, walk_note = _list_repo_files(root)

    issues: List[Dict[str, Any]] = []
    counts = {
        "files_scanned": 0,
        "code_files": 0,
        "env_files": 0,
        "sql_files": 0,
        "firebase_files": 0,
        "stripe_files": 0,
        "server_files": 0,
        "routes_detected": 0,
    }

    for fpath in files:
        rel = fpath.relative_to(root).as_posix()
        ext = fpath.suffix.lower()
        name_lower = fpath.name.lower()
        is_env = _is_env_file(rel)
        is_code = ext in _CODE_EXTS
        is_cfg = ext in _CONFIG_EXTS or is_env or name_lower in ("firestore.rules", "storage.rules", "database.rules.json")

        if not (is_code or is_cfg):
            continue
        try:
            if fpath.stat().st_size > _MAX_FILE_BYTES:
                continue
            text = fpath.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        counts["files_scanned"] += 1
        if is_code:
            counts["code_files"] += 1

        # 1. Committed .env file warning
        if is_env:
            counts["env_files"] += 1
            issues.append({
                "severity": "high",
                "kind": "committed_env",
                "file": rel,
                "line": 1,
                "title": f"Environment file '{rel}' is present in repository scan",
                "hint": "Add to .gitignore and untrack with `git rm --cached`, then rotate exposed keys.",
            })

        # 2. Hardcoded secrets (masked hints only — never raw values)
        for sf in scan_text_for_secrets(text, file_path=rel):
            issues.append({
                "severity": sf["severity"],
                "kind": "secret_in_code",
                "file": rel,
                "line": sf["line"],
                "title": f"Possible {sf['kind']} in {rel}:{sf['line']} ({sf['hint']})",
                "service": sf["service"],
                "hint": "Move secret to environment variables or OpenBrain Vault and rotate the key.",
            })

        # 3. Client-exposed secret env vars (NEXT_PUBLIC_*, VITE_*, etc.)
        if is_code or is_env:
            seen_client_vars: Set[str] = set()
            for m in _CLIENT_PREFIX_RE.finditer(text):
                var_name = m.group(1)
                if var_name in seen_client_vars:
                    continue
                seen_client_vars.add(var_name)
                # Strip the client prefix before testing secret-name match
                stripped = re.sub(
                    r"^(?:NEXT_PUBLIC|VITE|REACT_APP|EXPO_PUBLIC|NUXT_PUBLIC|GATSBY)_", "", var_name
                )
                snake = _to_snake(stripped)
                if _SECRET_NAME_RE.search(snake) and not _PUBLIC_NAME_RE.search(snake):
                    line = text.count("\n", 0, m.start()) + 1
                    issues.append({
                        "severity": "high",
                        "kind": "client_exposed_secret_var",
                        "file": rel,
                        "line": line,
                        "title": f"Browser-exposed variable '{var_name}' looks like a server secret",
                        "hint": "Remove the public browser prefix and use this credential only on the server.",
                    })

        # 4. Supabase SQL RLS
        if ext == ".sql" and ("supabase" in rel.lower() or "migrations" in rel.lower() or "row level security" in text.lower()):
            counts["sql_files"] += 1
            issues.extend(_check_supabase_sql(rel, text))

        # 5. Firebase rules
        if name_lower in ("firestore.rules", "storage.rules", "database.rules.json") or ext == ".rules":
            counts["firebase_files"] += 1
            issues.extend(_check_firebase_rules(rel, text))

        # 6. Stripe webhook signature check
        if is_code and _STRIPE_EVENT_RE.search(text):
            counts["stripe_files"] += 1
            if not _STRIPE_VERIFY_RE.search(text):
                issues.append({
                    "severity": "high",
                    "kind": "stripe_unverified_webhook",
                    "file": rel,
                    "line": 1,
                    "title": f"Stripe webhook events handled in {rel} without signature verification",
                    "hint": "Verify every webhook using stripe.webhooks.constructEvent / construct_event with raw body.",
                })

        # 7. Wildcard CORS + credentials
        if is_code:
            has_star = bool(re.search(r"""(?:origin\s*:\s*['"]\*['"]|Access-Control-Allow-Origin['"]?\s*[,:]\s*['"]\*['"]|allow_origins\s*=\s*\[\s*['"]\*['"]\s*\])""", text))
            has_creds = bool(re.search(r"""(?:credentials\s*:\s*true|allow_credentials\s*=\s*True|Access-Control-Allow-Credentials['"]?\s*[,:]\s*['"]true['"])""", text))
            if has_star and has_creds:
                issues.append({
                    "severity": "medium",
                    "kind": "cors_wildcard_credentials",
                    "file": rel,
                    "line": 1,
                    "title": f"Wildcard CORS combined with credentials enabled in {rel}",
                    "hint": "Replace '*' with an explicit allowlist of trusted origins.",
                })

            # Track server & route presence for "What Was Checked" loud gap ledger
            if _SERVER_RUNTIME_RE.search(text):
                counts["server_files"] += 1
            counts["routes_detected"] += len(_ROUTE_DECL_RE.findall(text))

            # 8. Oversized code files (>1,000 LOC)
            loc = text.count("\n") + 1
            if loc > _OVERSIZED_LOC:
                issues.append({
                    "severity": "low",
                    "kind": "oversized_file",
                    "file": rel,
                    "line": 1,
                    "title": f"Large code file ({loc} lines): {rel}",
                    "hint": "Consider splitting along cohesive module boundaries to reduce agent edit risk.",
                })

    # Sort by severity then file
    sev_rank = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda x: (sev_rank.get(x["severity"], 9), x["file"], x["line"]))

    summary = {
        "high": sum(1 for i in issues if i["severity"] == "high"),
        "medium": sum(1 for i in issues if i["severity"] == "medium"),
        "low": sum(1 for i in issues if i["severity"] == "low"),
        "total": len(issues),
    }

    # Explicit "What Was Checked" gap ledger (Floorplan pattern)
    checked = [
        {
            "check": "secrets",
            "label": "Secrets & .env",
            "checked": counts["files_scanned"],
            "text": f"Scanned {counts['files_scanned']} code/config files ({counts['env_files']} .env).",
            "loud": counts["files_scanned"] == 0,
        },
        {
            "check": "routes",
            "label": "Server routes",
            "checked": counts["routes_detected"],
            "text": (
                f"Detected {counts['routes_detected']} routes across {counts['server_files']} server file(s)."
                if counts["routes_detected"] > 0 or counts["server_files"] == 0
                else f"Server runtime detected in {counts['server_files']} file(s), but 0 standard routes matched — auth checks may have blind spots."
            ),
            "loud": counts["server_files"] > 0 and counts["routes_detected"] == 0,
        },
        {
            "check": "supabase",
            "label": "Supabase SQL RLS",
            "checked": counts["sql_files"],
            "text": f"Checked {counts['sql_files']} SQL migration file(s)." if counts["sql_files"] else "No Supabase/migration SQL files found.",
            "loud": False,
        },
        {
            "check": "firebase",
            "label": "Firebase rules",
            "checked": counts["firebase_files"],
            "text": f"Checked {counts['firebase_files']} Firebase rules file(s)." if counts["firebase_files"] else "No Firebase rules files found.",
            "loud": False,
        },
        {
            "check": "stripe",
            "label": "Stripe webhooks",
            "checked": counts["stripe_files"],
            "text": f"Checked {counts['stripe_files']} Stripe event file(s)." if counts["stripe_files"] else "No Stripe webhook handlers found.",
            "loud": False,
        },
    ]

    return {
        "schema": SCHEMA_VERSION,
        "ok": True,
        "root": root.as_posix(),
        "note": walk_note,
        "summary": summary,
        "checked": checked,
        "issues": issues,
    }


def format_report(result: Dict[str, Any]) -> str:
    s = result["summary"]
    lines = [
        f"=== SeikoClaw Pre-Flight Health ({result['root']}) ===",
        f"Findings: {s['high']} high · {s['medium']} medium · {s['low']} low",
    ]
    if result.get("note"):
        lines.append(f"Note: {result['note']}")

    lines.append("\nWhat was checked:")
    for item in result["checked"]:
        prefix = "  [!] " if item.get("loud") else "  - "
        lines.append(f"{prefix}{item['label']}: {item['text']}")

    if result["issues"]:
        lines.append("\nIssues:")
        for iss in result["issues"]:
            lines.append(f"  [{iss['severity'].upper()}] {iss['title']}")
            if iss.get("hint"):
                lines.append(f"         Fix: {iss['hint']}")
    else:
        lines.append("\n[OK] Zero pre-flight issues detected.")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="SeikoClaw Zero-Token Static Pre-Flight Health Check")
    parser.add_argument("root", nargs="?", default=".", help="Target repository directory")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser.add_argument("--fail-on-high", action="store_true", help="Exit 1 if any high-severity finding is detected")
    args = parser.parse_args()

    result = run_preflight(args.root)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(format_report(result))

    if args.fail_on_high and result["summary"]["high"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
