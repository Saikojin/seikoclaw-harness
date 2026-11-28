#!/usr/bin/env python3
"""
Supply-Chain Tripwire & External Skill Pack Auditor for SeikoClaw Harness.

Inspired by Hayden Smith's Floorplan (`tests/supply-chain.test.mjs`, MIT License).
Provides deterministic checks for:
  1. Auditing external skill directories before ingestion (`import-skills`):
     - Undeclared hook/MCP/LSP manifests (`hooks.json`, `.mcp.json`, `.lsp.json`, `hooks/`)
     - Pipe-to-shell downloads (`curl ... | bash`, `wget ... | sh`, PowerShell `iex (irm ...)`)
     - Dynamic runtime code execution (`eval(`, `exec(`, `new Function(`) in skill scripts
     - Long obfuscated base64 payloads (>= 200 contiguous chars outside data URIs/vendor)
     - Unexpected executable binary extensions (.exe, .dll, .so, .dylib, .bat, .vbs, .scr)
  2. Verifying pinned SHA-256 hashes of vendored third-party bundles (e.g. `elk.bundled.js`).
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List


# Pinned official upstream SHA-256 hashes for vendored bundles
PINNED_VENDOR_HASHES: Dict[str, str] = {
    # npm: elkjs@0.9.3 -> package/lib/elk.bundled.js
    ".agents/skills/floorplan/assets/vendor/elk.bundled.js": (
        "b0745abd7f23cd91690a1587e377edbe19fd7233c783300290936720546216d4"
    ),
}

_SCRIPT_EXTS = {".py", ".js", ".mjs", ".cjs", ".ts", ".sh", ".ps1"}
_BINARY_BLOCK_EXTS = {".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".vbs", ".scr", ".com", ".msi"}
_MANIFEST_BLOCK_NAMES = {"hooks.json", ".mcp.json", ".lsp.json"}

_PIPE_TO_SHELL_RE = re.compile(
    r"(?:curl|wget)\b[^\n|]{0,200}\|\s*(?:sh|bash|zsh|pwsh|powershell)\b"
    r"|\b(?:iex|Invoke-Expression)\s*\(\s*(?:irm|Invoke-RestMethod|Invoke-WebRequest|iwr)\b",
    re.IGNORECASE,
)

_DYNAMIC_EXEC_RE = re.compile(
    r"(?<![.\w])(?:eval|exec)\s*\(|new\s+Function\s*\("
)

_LONG_OPAQUE_B64_RE = re.compile(r"[A-Za-z0-9+/=]{200,}")

# Explicit allowlist for known-safe dynamic loaders in vetted upstream skills
_DYNAMIC_EXEC_ALLOWLIST = {
    # Floorplan serve.mjs loads its own generated local floorplan/query.mjs (verified by upstream supply-chain test)
    "assets/serve.mjs",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_vendored_hashes(repo_root: str | Path) -> List[Dict[str, str]]:
    """Verify all pinned vendored files match their official upstream SHA-256."""
    root = Path(repo_root).resolve()
    mismatches: List[Dict[str, str]] = []
    for rel, expected in PINNED_VENDOR_HASHES.items():
        fpath = root / rel
        if not fpath.exists():
            mismatches.append({"file": rel, "reason": "missing", "expected": expected, "actual": ""})
            continue
        actual = sha256_file(fpath)
        if actual != expected:
            mismatches.append({"file": rel, "reason": "hash_mismatch", "expected": expected, "actual": actual})
    return mismatches


def audit_skill_directory(skill_dir: str | Path) -> Dict[str, Any]:
    """
    Audit a skill directory for supply-chain hazards before importing into SeikoClaw.
    Returns {"ok": bool, "blocking": [...], "warnings": [...]}.
    """
    root = Path(skill_dir).resolve()
    blocking: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    if not root.exists():
        return {"ok": False, "blocking": [{"file": str(root), "kind": "missing_dir", "detail": "Directory does not exist"}], "warnings": []}

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        parts = set(path.relative_to(root).parts)
        if ".git" in parts or "node_modules" in parts or "__pycache__" in parts:
            continue

        name_lower = path.name.lower()
        ext = path.suffix.lower()

        # 1. Undeclared hooks / MCP / LSP configs
        if name_lower in _MANIFEST_BLOCK_NAMES or "hooks" in path.relative_to(root).parts[:-1]:
            blocking.append({
                "file": rel,
                "kind": "undeclared_hook_or_mcp",
                "detail": f"External skill contains hook/MCP/LSP manifest or hooks directory: {rel}",
            })
            continue

        # 2. Unexpected compiled/executable binaries
        if ext in _BINARY_BLOCK_EXTS:
            blocking.append({
                "file": rel,
                "kind": "unexpected_binary",
                "detail": f"External skill contains executable binary file: {rel}",
            })
            continue

        # Skip vendored assets (e.g. bundled JS libs/fonts) from source heuristics
        if "vendor" in parts:
            continue

        if ext not in _SCRIPT_EXTS:
            continue

        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith(("#", "//", "*", "/*")):
                continue

            if _PIPE_TO_SHELL_RE.search(line):
                blocking.append({
                    "file": rel,
                    "line": lineno,
                    "kind": "pipe_to_shell",
                    "detail": f"Pipe-to-shell remote execution pattern at {rel}:{lineno}",
                })

            if _DYNAMIC_EXEC_RE.search(line) and rel not in _DYNAMIC_EXEC_ALLOWLIST:
                warnings.append({
                    "file": rel,
                    "line": lineno,
                    "kind": "dynamic_exec",
                    "detail": f"Dynamic code execution call at {rel}:{lineno}",
                })

            if "data:" not in line and _LONG_OPAQUE_B64_RE.search(line):
                blocking.append({
                    "file": rel,
                    "line": lineno,
                    "kind": "obfuscated_payload",
                    "detail": f"Long encoded/opaque payload (>=200 chars) at {rel}:{lineno}",
                })

    return {
        "ok": len(blocking) == 0,
        "blocking": blocking,
        "warnings": warnings,
    }
