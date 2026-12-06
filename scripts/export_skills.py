"""
Cross-Harness Skill Exporter & External Importer for SeikoClaw.
Exports/symlinks canonical SeikoClaw skills to Claude Code, Codex, Pi, Antigravity, or custom directories,
and imports external skill repositories with namespace isolation to prevent catalog collisions.
"""

import os
import sys
import re
import shutil
import argparse
from pathlib import Path
from typing import Optional, Iterable, List

HARNESS_MAP = {
    "claude": os.path.expanduser("~/.claude/skills"),
    "codex": os.path.expanduser("~/.codex/skills"),
    "pi": os.path.expanduser("~/.pi/skills"),
    "antigravity": os.path.expanduser("~/.gemini/config/skills"),
    "agents": os.path.expanduser("~/.agents/skills")
}


def _remove_path(p: Path) -> None:
    """Safely removes a file, symlink, or directory."""
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.is_dir():
        shutil.rmtree(p)


def export_skills(
    source_dir: str,
    target_dir: str,
    use_symlinks: bool = False,
    overwrite: bool = False,
    sync_packs: bool = True,
    prune_names: Optional[Iterable[str]] = None,
) -> int:
    """Exports all Tier 1 skills from source_dir to target_dir, optionally syncing sibling skill-packs and pruning retired names."""
    source_path = Path(source_dir).resolve()
    target_path = Path(target_dir).resolve()

    if not source_path.exists():
        print(f"[ERROR] Source skills directory does not exist: {source_path}")
        return 0

    target_path.mkdir(parents=True, exist_ok=True)
    exported_count = 0

    for item in source_path.iterdir():
        if not item.is_dir() or item.name.startswith("."):
            continue
        if not (item / "SKILL.md").is_file():
            continue

        dest_item = target_path / item.name
        if dest_item.exists() or dest_item.is_symlink():
            if not overwrite:
                continue
            _remove_path(dest_item)

        if use_symlinks:
            try:
                dest_item.symlink_to(item, target_is_directory=True)
                exported_count += 1
            except OSError:
                # Fallback to copy if symlink privileges are restricted on Windows
                shutil.copytree(item, dest_item)
                exported_count += 1
        else:
            shutil.copytree(item, dest_item)
            exported_count += 1

    if sync_packs:
        packs_src = source_path.parent / "skill-packs"
        if packs_src.is_dir():
            packs_dest = target_path.parent / "skill-packs"
            if packs_dest.exists() or packs_dest.is_symlink():
                if overwrite:
                    _remove_path(packs_dest)
            if not packs_dest.exists() and not packs_dest.is_symlink():
                if use_symlinks:
                    try:
                        packs_dest.symlink_to(packs_src, target_is_directory=True)
                    except OSError:
                        shutil.copytree(packs_src, packs_dest)
                else:
                    shutil.copytree(packs_src, packs_dest)

    if prune_names:
        for name in prune_names:
            stale = target_path / name
            if stale.exists() or stale.is_symlink():
                _remove_path(stale)

    return exported_count


def import_skills(
    source_dir: str,
    target_dir: str,
    namespace: Optional[str] = None,
    overwrite: bool = False,
    audit: bool = True,
    allow_unsafe: bool = False,
) -> int:
    """
    Imports skills from an external repository or directory into target_dir.
    Recursively discovers any directory containing SKILL.md (or skill.md).
    If namespace is provided, the imported skill directory is prefixed with '<namespace>-'
    and its frontmatter name is aligned to prevent collisions with canonical skills.
    When audit=True, runs supply_chain_audit on each candidate skill and skips skills
    with blocking threats (undeclared hooks/MCP, pipe-to-shell, obfuscated payloads,
    binaries) unless allow_unsafe=True.
    """
    source_path = Path(source_dir).resolve()
    target_path = Path(target_dir).resolve()

    if not source_path.exists():
        print(f"[ERROR] Source directory does not exist: {source_path}")
        return 0

    if audit:
        try:
            from scripts.supply_chain_audit import audit_skill_directory
        except ImportError:
            from supply_chain_audit import audit_skill_directory
    else:
        audit_skill_directory = None

    target_path.mkdir(parents=True, exist_ok=True)
    imported_count = 0

    # Recursively find all directories containing SKILL.md or skill.md
    skill_dirs = []
    for p in source_path.rglob("*"):
        if not p.is_dir():
            continue
        # Avoid traversing hidden / VCS directories relative to source
        try:
            rel_parts = p.relative_to(source_path).parts
            if any(part.startswith(".") for part in rel_parts):
                continue
        except ValueError:
            if any(part.startswith(".") for part in p.parts):
                continue

        has_skill_file = (p / "SKILL.md").is_file() or (p / "skill.md").is_file()
        if has_skill_file:
            skill_dirs.append(p)

    seen_skills = set()

    for item in skill_dirs:
        orig_name = item.name
        dest_name = f"{namespace}-{orig_name}" if namespace else orig_name

        if dest_name in seen_skills:
            continue
        seen_skills.add(dest_name)

        if audit_skill_directory is not None:
            report = audit_skill_directory(item)
            for w in report["warnings"]:
                print(f"[AUDIT WARN] {dest_name}: {w['detail']}")
            if not report["ok"]:
                for b in report["blocking"]:
                    print(f"[AUDIT BLOCK] {dest_name}: {b['detail']}")
                if not allow_unsafe:
                    print(f"[BLOCKED] Skipping '{dest_name}' due to supply-chain audit findings (pass --allow-unsafe to override).")
                    continue

        dest_item = target_path / dest_name
        if dest_item.exists() or dest_item.is_symlink():
            if not overwrite:
                print(f"[SKIP] Skill '{dest_name}' already exists in target directory.")
                continue
            if dest_item.is_dir() and not dest_item.is_symlink():
                shutil.rmtree(dest_item)
            else:
                dest_item.unlink()

        shutil.copytree(item, dest_item)

        # If namespaced, update the frontmatter name inside dest_item / SKILL.md
        if namespace:
            skill_files = [dest_item / "SKILL.md", dest_item / "skill.md"]
            for dest_skill_md in skill_files:
                if dest_skill_md.exists():
                    try:
                        content = dest_skill_md.read_text(encoding="utf-8-sig")
                        # Replace name: <orig_name> with name: <dest_name>
                        updated_content = re.sub(
                            r"^name:\s*[\'\"]?([a-zA-Z0-9_\-]+)[\'\"]?",
                            f"name: {dest_name}",
                            content,
                            flags=re.MULTILINE
                        )
                        dest_skill_md.write_text(updated_content, encoding="utf-8")
                    except Exception as e:
                        print(f"[WARN] Failed to update frontmatter name for {dest_name}: {e}")

        imported_count += 1

    return imported_count


def main():
    parser = argparse.ArgumentParser(description="Export or import SeikoClaw skills across agent harnesses")
    parser.add_argument("--action", choices=["export", "import"], default="export", help="Action to perform")
    parser.add_argument("--harness", choices=list(HARNESS_MAP.keys()) + ["all", "custom"], default="agents", help="Target harness (for export)")
    parser.add_argument("--target", type=str, help="Custom target directory")
    parser.add_argument("--source", type=str, help="Source skills directory")
    parser.add_argument("--namespace", type=str, help="Namespace prefix for imported skills (e.g. 'addy')")
    parser.add_argument("--symlink", action="store_true", help="Use symlinks instead of copying (export only)")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing destination skills")
    parser.add_argument("--prune-packs", action="store_true", help="Prune Tier 2 pack leaves and retired twins from target skills dir")
    parser.add_argument("--allow-unsafe", action="store_true", help="Allow importing skills with supply-chain audit warnings/blocks")

    args = parser.parse_args()
    base_dir = Path(__file__).resolve().parent.parent

    if args.action == "import":
        source_dir = args.source
        if not source_dir:
            print("[ERROR] --source <path> is required for import action.")
            sys.exit(1)
        target_dir = args.target or str(base_dir / ".agents" / "skills")
        count = import_skills(
            source_dir,
            target_dir,
            namespace=args.namespace,
            overwrite=args.overwrite,
            allow_unsafe=args.allow_unsafe,
        )
        print(f"[IMPORT SUCCESS] Imported {count} skills into {target_dir} (namespace={args.namespace or 'none'})")
    else:
        source_dir = args.source or str(base_dir / ".agents" / "skills")
        if args.harness == "all":
            targets = list(HARNESS_MAP.values())
        elif args.harness == "custom":
            if not args.target:
                print("[ERROR] --target <path> is required when --harness custom is selected.")
                sys.exit(1)
            targets = [args.target]
        else:
            targets = [HARNESS_MAP[args.harness]]

        prune_list: Optional[List[str]] = None
        if args.prune_packs:
            prune_list = [
                "godot-engine-developer",
                "unity-engine-developer",
                "unreal-engine-developer",
                "gamedev-router",
            ]
            packs_root = Path(source_dir).resolve().parent / "skill-packs"
            if packs_root.is_dir():
                for pack_dir in packs_root.iterdir():
                    if not pack_dir.is_dir() or pack_dir.name.startswith("."):
                        continue
                    for leaf in pack_dir.iterdir():
                        if leaf.is_dir() and not leaf.name.startswith(".") and leaf.name != "references":
                            prune_list.append(leaf.name)

        for t in targets:
            count = export_skills(
                source_dir,
                t,
                use_symlinks=args.symlink,
                overwrite=args.overwrite,
                prune_names=prune_list,
            )
            print(f"[EXPORT SUCCESS] Exported {count} skills to {t} (symlink={args.symlink})")


if __name__ == "__main__":
    main()
