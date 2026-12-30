#!/usr/bin/env python3
"""
Deterministic Always-Injected Context & Instruction Bloat Auditor.

Measures token/byte footprint of always-loaded agent guidance files (AGENTS.md,
CLAUDE.md, .agents/rules/*.md, .agents/hooks/session-start-context.md, and
installed plugin rule directories), detects duplicate or near-duplicate rule
blocks across files and plugins, and flags stale workspace file references.

Inspired by Gumloop's Software Factory finding that trimming bloated/stale
AGENTS.md files by 44% cut median cloud agent run cost by 20%.

Usage:
    python scripts/audit_context_bloat.py [--root .] [--check-plugins] [--max-tokens 6000] [--fail-on-duplicates] [--json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

_REPO_ROOT = Path(__file__).resolve().parent.parent

# Backticked workspace-relative path references in rule/context markdown
_PATH_REF_RE = re.compile(
    r"`((?:scripts|openbrain|\.agents|references|templates|docs|tests|evals)/[A-Za-z0-9_.\-/]+)`"
)


def estimate_tokens(text: str) -> int:
    """Fast stdlib-only token estimate (~4 chars/token, conservative upper bound)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _word_shingles(text: str, k: int = 5) -> Set[str]:
    words = re.findall(r"[a-z0-9_]+", (text or "").lower())
    if len(words) < k:
        return set(words)
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def _discover_always_loaded_files(
    root: Path,
    check_plugins: bool = False,
    plugins_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Collects always-injected guidance files from workspace and optional plugin directory."""
    entries: List[Dict[str, Any]] = []
    seen_resolved: Set[Path] = set()

    def _add(path: Path, source_kind: str, label: str) -> None:
        try:
            resolved = path.resolve()
        except Exception:
            resolved = path
        if resolved in seen_resolved or not path.is_file():
            return
        seen_resolved.add(resolved)
        raw = path.read_text(encoding="utf-8", errors="replace")
        norm = _normalize_text(raw)
        entries.append(
            {
                "label": label,
                "path": str(resolved),
                "source": source_kind,
                "bytes": len(raw.encode("utf-8")),
                "lines": len(raw.splitlines()),
                "est_tokens": estimate_tokens(raw),
                "sha256": hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16],
                "_raw": raw,
                "_shingles": _word_shingles(raw),
            }
        )

    for top_name in ("AGENTS.md", "CLAUDE.md"):
        p = root / top_name
        if p.is_file():
            _add(p, "workspace", top_name)

    rules_dir = root / ".agents" / "rules"
    if rules_dir.is_dir():
        for md in sorted(rules_dir.glob("*.md")):
            _add(md, "workspace", f".agents/rules/{md.name}")

    session_ctx = root / ".agents" / "hooks" / "session-start-context.md"
    if session_ctx.is_file():
        _add(session_ctx, "workspace", ".agents/hooks/session-start-context.md")

    if check_plugins:
        pdir = plugins_dir or (Path.home() / ".gemini" / "config" / "plugins")
        if pdir.is_dir():
            for plugin_folder in sorted(pdir.iterdir()):
                if not plugin_folder.is_dir():
                    continue
                p_rules = plugin_folder / "rules"
                if not p_rules.is_dir():
                    continue
                for md in sorted(p_rules.glob("*.md")):
                    _add(md, f"plugin:{plugin_folder.name}", f"plugin:{plugin_folder.name}/rules/{md.name}")

    return entries


def _detect_duplicates(entries: List[Dict[str, Any]], similarity_threshold: float = 0.70) -> List[Dict[str, Any]]:
    """Detects exact and high-overlap duplicate rule files across workspace and plugins."""
    duplicates: List[Dict[str, Any]] = []
    for i in range(len(entries)):
        for j in range(i + 1, len(entries)):
            a = entries[i]
            b = entries[j]
            if a["sha256"] == b["sha256"]:
                sim = 1.0
                kind = "exact"
            else:
                sim = _jaccard(a["_shingles"], b["_shingles"])
                kind = "near-duplicate"
            if sim >= similarity_threshold:
                wasted_tokens = min(a["est_tokens"], b["est_tokens"])
                duplicates.append(
                    {
                        "kind": kind,
                        "similarity": round(sim, 3),
                        "file_a": a["label"],
                        "path_a": a["path"],
                        "file_b": b["label"],
                        "path_b": b["path"],
                        "wasted_est_tokens": wasted_tokens,
                    }
                )
    return duplicates


def _detect_stale_references(root: Path, entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Checks backticked local paths inside workspace always-loaded files for dead links."""
    stale: List[Dict[str, Any]] = []
    for entry in entries:
        if entry["source"] != "workspace":
            continue
        raw = entry["_raw"]
        seen_in_file: Set[str] = set()
        for match in _PATH_REF_RE.finditer(raw):
            ref = match.group(1).rstrip(".,:;")
            if "*" in ref or "<" in ref or ">" in ref or ref in seen_in_file:
                continue
            seen_in_file.add(ref)
            target = root / ref
            if not target.exists():
                stale.append(
                    {
                        "file": entry["label"],
                        "missing_path": ref,
                    }
                )
    return stale


def _compute_cluster_wasted_tokens(
    entries: List[Dict[str, Any]],
    duplicates: List[Dict[str, Any]],
) -> int:
    """Computes deduplicated wasted tokens across connected duplicate clusters (cluster total - 1 canonical copy)."""
    if not duplicates:
        return 0
    parent: Dict[str, str] = {e["label"]: e["label"] for e in entries}
    tokens_by_label: Dict[str, int] = {e["label"]: e["est_tokens"] for e in entries}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for d in duplicates:
        if d["file_a"] in parent and d["file_b"] in parent:
            union(d["file_a"], d["file_b"])

    clusters: Dict[str, List[int]] = {}
    for label, tok in tokens_by_label.items():
        clusters.setdefault(find(label), []).append(tok)

    wasted = 0
    for toks in clusters.values():
        if len(toks) > 1:
            wasted += sum(toks) - max(toks)
    return wasted


def audit_context_bloat(
    root: str | Path = ".",
    check_plugins: bool = False,
    plugins_dir: Optional[str | Path] = None,
    max_tokens: int = 6000,
    similarity_threshold: float = 0.70,
) -> Dict[str, Any]:
    """Runs deterministic context bloat, duplicate-rule, and stale-path checks."""
    root_path = Path(root).resolve()
    pdir = Path(plugins_dir).resolve() if plugins_dir else None

    entries = _discover_always_loaded_files(
        root_path,
        check_plugins=check_plugins,
        plugins_dir=pdir,
    )
    duplicates = _detect_duplicates(entries, similarity_threshold=similarity_threshold)
    stale_refs = _detect_stale_references(root_path, entries)

    total_bytes = sum(e["bytes"] for e in entries)
    total_tokens = sum(e["est_tokens"] for e in entries)
    wasted_tokens = _compute_cluster_wasted_tokens(entries, duplicates)
    over_budget = total_tokens > max_tokens

    clean_files = [
        {k: v for k, v in e.items() if not k.startswith("_")}
        for e in entries
    ]

    ok = (not over_budget) and (len(duplicates) == 0) and (len(stale_refs) == 0)
    return {
        "ok": ok,
        "root": str(root_path),
        "checked_plugins": check_plugins,
        "files_checked": len(clean_files),
        "total_bytes": total_bytes,
        "total_est_tokens": total_tokens,
        "max_tokens": max_tokens,
        "over_budget": over_budget,
        "wasted_est_tokens": wasted_tokens,
        "files": clean_files,
        "duplicates": duplicates,
        "stale_references": stale_refs,
    }


def format_audit_report(report: Dict[str, Any]) -> str:
    status = "OK" if report["ok"] else "WARN"
    lines = [
        f"=== SeikoClaw Always-Injected Context Audit [{status}] ===",
        f"Root:              {report['root']}",
        f"Files checked:     {report['files_checked']} (plugins={'on' if report['checked_plugins'] else 'off'})",
        f"Total footprint:   {report['total_bytes']} bytes (~{report['total_est_tokens']}/{report['max_tokens']} est. tokens)",
    ]
    for f in report["files"]:
        lines.append(f"  - {f['label']}: {f['bytes']} bytes (~{f['est_tokens']} tokens, {f['lines']} lines)")

    if report["duplicates"]:
        lines.append("")
        lines.append(f"Duplicate / overlapping rule files ({len(report['duplicates'])}, ~{report['wasted_est_tokens']} wasted tokens):")
        for d in report["duplicates"]:
            lines.append(
                f"  - [{d['kind']} sim={d['similarity']}] {d['file_a']} <-> {d['file_b']} (~{d['wasted_est_tokens']} tokens duplicated)"
            )
    else:
        lines.append("Duplicates:        none")

    if report["stale_references"]:
        lines.append("")
        lines.append(f"Stale / missing file references ({len(report['stale_references'])}):")
        for s in report["stale_references"]:
            lines.append(f"  - {s['file']} -> missing `{s['missing_path']}`")
    else:
        lines.append("Stale references:  none")

    if report["over_budget"]:
        lines.append(
            f"[WARN] Always-injected context (~{report['total_est_tokens']} tokens) exceeds budget ({report['max_tokens']})."
        )
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Audit always-injected agent context for bloat, duplicates, and stale paths.")
    parser.add_argument("--root", type=str, default=str(_REPO_ROOT), help="Workspace root directory to audit.")
    parser.add_argument("--check-plugins", action="store_true", help="Also scan ~/.gemini/config/plugins/*/rules/*.md for duplicates.")
    parser.add_argument("--plugins-dir", type=str, default=None, help="Override plugins directory path when --check-plugins is enabled.")
    parser.add_argument("--max-tokens", type=int, default=6000, help="Maximum allowed estimated tokens across always-injected files.")
    parser.add_argument("--similarity", type=float, default=0.70, help="Jaccard overlap threshold for near-duplicate detection.")
    parser.add_argument("--fail-on-duplicates", action="store_true", help="Exit 1 if duplicate/near-duplicate rule files are detected.")
    parser.add_argument("--fail-on-stale", action="store_true", help="Exit 1 if stale file paths are referenced in workspace rules.")
    parser.add_argument("--fail-on-budget", action="store_true", help="Exit 1 if estimated tokens exceed --max-tokens.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    report = audit_context_bloat(
        root=args.root,
        check_plugins=args.check_plugins,
        plugins_dir=args.plugins_dir,
        max_tokens=args.max_tokens,
        similarity_threshold=args.similarity,
    )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_audit_report(report))

    failed = False
    if args.fail_on_duplicates and report["duplicates"]:
        failed = True
    if args.fail_on_stale and report["stale_references"]:
        failed = True
    if args.fail_on_budget and report["over_budget"]:
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
