#!/usr/bin/env python3
"""
SeikoAGY Plugin Compiler & Validator for Google Antigravity (AGY).

Compiles platform-agnostic canonical sources from SeikoClaw-Harness
(.agents/skills/, .agents/rules/principles.md, .agents/hooks/) into
self-contained, schema-validated Antigravity plugin bundles — either:
  - modular (default): seikoagy-core, seikoagy-gamedev, seikoagy-blender
    inside a standalone SeikoAGY repo (avoids AGY skill context truncation
    and lets users toggle packs live), OR
  - full (--profile full): a single unified `seikoagy` plugin at the output root.

Usage:
    python scripts/build_agy_plugin.py --out ../SeikoAGY
    python scripts/build_agy_plugin.py --out ../SeikoAGY --profile modular --version 1.0.0
    python scripts/build_agy_plugin.py --out ../SeikoAGY-Full --profile full
    python scripts/build_agy_plugin.py --out ../SeikoAGY --install --packs core,gamedev
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

_REPO_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_OUT = _REPO_ROOT.parent / "SeikoAGY"

_PLUGIN_SCHEMA_URL = "https://antigravity.google/schemas/v1/plugin.json"
_KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_FORBIDDEN_BRAND_PREFIXES = ("antigravity", "gemini", "claude", "cursor")
_ALLOWED_PLUGIN_JSON_KEYS = {
    "$schema",
    "name",
    "displayName",
    "description",
    "version",
    "disabled",
    "logo",
    "suggestedPrompts",
    "skills",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "extensions",
}
_ALLOWED_PLUGIN_TOP_ENTRIES = {
    "plugin.json",
    "README.md",
    "LICENSE",
    "assets",
    "scripts",
    "mcp_config.json",
    "hooks.json",
    "skills",
    "agents",
    "rules",
    "references",
}
_VALID_LOGO_EXTS = {".svg", ".png", ".jpg", ".jpeg", ".webp"}
_SKIP_DIR_NAMES = {"__pycache__", ".pytest_cache", "node_modules", ".git"}

# Explicit domain classification for modular packs (canonical source stays flat & agnostic)
GAMEDEV_EXACT_SKILLS = frozenset({
    "asset-generator",
    "effigy-asset-pipeline",
    "gamedev-roblox",
    "gamedev-threejs",
    "gameplay-atlas",
    "gdd-generator",
    "genre-competitor-analysis",
    "godot-developer",
    "mood-board-curator",
    "playtest-feedback-loop",
    "polyhaven-assets",
    "scope-surgeon",
    "shadowdark-bard-ranger",
    "topdown-pixel-architecture",
    "unity-developer",
    "unreal-developer",
    "vibe-motion",
})

BLENDER_EXACT_SKILLS = frozenset({
    "blender-developer",
})

# Self-contained CLI scripts (stdlib Python / Node.js) bundled into plugin packs
# so skills work standalone without a local SeikoClaw-Harness checkout.
CORE_PORTABLE_SCRIPTS: Tuple[str, ...] = (
    "scripts/app_probe.mjs",
    "scripts/check_contract_sync.py",
    "scripts/check_evidence.py",
    "scripts/check_spec_coverage.py",
    "scripts/inspect_web_canvas.mjs",
    "scripts/promote_correction_check.py",
)

GAMEDEV_PORTABLE_SCRIPTS: Tuple[str, ...] = (
    "scripts/app_probe.mjs",
    "scripts/check_contract_sync.py",
    "scripts/check_evidence.py",
    "scripts/check_spec_coverage.py",
    "scripts/inspect_web_canvas.mjs",
    "scripts/optimize_gltf_assets.py",
    "scripts/prep_audio_assets.py",
)

BLENDER_PORTABLE_SCRIPTS: Tuple[str, ...] = (
    "scripts/optimize_gltf_assets.py",
    "scripts/validate_blender_asset.py",
    "scripts/visual_diff_ruler.py",
)

GAMEDEV_REFERENCE_FILES: Tuple[str, ...] = (
    "references/asset-recovery-and-routing.md",
    "references/deterministic-app-hooks.md",
    "references/evidence-manifest.md",
    "references/mechanic-contract.md",
    "templates/bot-playtest.template.ts",
)


@dataclass(frozen=True)
class PackSpec:
    key: str
    name: str
    display_name: str
    description: str
    accent_color: str
    badge_text: str
    suggested_prompts: Tuple[str, ...]
    keywords: Tuple[str, ...]
    include_rules: bool = False
    include_hooks: bool = False
    bundled_scripts: Tuple[str, ...] = ()
    bundled_reference_dirs: Tuple[str, ...] = ()
    bundled_reference_files: Tuple[str, ...] = ()
    bundled_skill_packs: Tuple[str, ...] = ()
    disabled_by_default: bool = False


MODULAR_PACKS: Dict[str, PackSpec] = {
    "core": PackSpec(
        key="core",
        name="seikoagy-core",
        display_name="SeikoAGY Core",
        description=(
            "24 First-Principle engineering directives, PreToolUse safety guardrails, "
            "contract/spec-coverage/app-probe validators, QA & spec-review gates, and core developer skills."
        ),
        accent_color="#2563EB",
        badge_text="SC",
        suggested_prompts=(
            "Run a preflight security and code-quality audit on this repository",
            "Design a formal specification and ticket plan before implementing this feature",
            "Review my current diff for root causes, blast radius, and code slop",
        ),
        keywords=(
            "seikoclaw",
            "harness",
            "engineering",
            "tdd",
            "code-review",
            "security-audit",
            "qa",
            "architecture",
        ),
        include_rules=True,
        include_hooks=True,
        bundled_scripts=CORE_PORTABLE_SCRIPTS,
        bundled_reference_dirs=("references",),
        bundled_skill_packs=("frontend",),
    ),
    "gamedev": PackSpec(
        key="gamedev",
        name="seikoagy-gamedev",
        display_name="SeikoAGY GameDev",
        description=(
            "Game Forge autonomous pipelines, Gameplay Atlas mechanics, Three.js 3D/VFX, "
            "deterministic canvas/bot QA scripts, and Godot, Unity, Unreal, Phaser, and Roblox skills."
        ),
        accent_color="#7C3AED",
        badge_text="GD",
        suggested_prompts=(
            "Critique my game loop and cut scope to a playable vertical micro-slice",
            "Scaffold a Three.js TypeScript browser game with real-GPU QA hooks",
            "Design a Godot or Unity gameplay subsystem using canonical engine patterns",
        ),
        keywords=(
            "seikoclaw",
            "gamedev",
            "godot",
            "unity",
            "unreal",
            "threejs",
            "game-design",
            "vfx",
        ),
        bundled_scripts=GAMEDEV_PORTABLE_SCRIPTS,
        bundled_reference_files=GAMEDEV_REFERENCE_FILES,
        bundled_skill_packs=("gamedev",),
    ),
    "blender": PackSpec(
        key="blender",
        name="seikoagy-blender",
        display_name="SeikoAGY Blender",
        description=(
            "Blender MCP 3D modeling, art direction, lookdev, rigging, animation, "
            "optimization, asset validation, and game-engine export workflows."
        ),
        accent_color="#EA580C",
        badge_text="3D",
        suggested_prompts=(
            "Plan a game-ready Blender hard-surface asset pipeline with LODs and UVs",
            "Direct a stylized or horror lookdev pass with PBR materials and lighting",
            "Audit and optimize a Blender scene for Godot, Unity, or Unreal export",
        ),
        keywords=(
            "seikoclaw",
            "blender",
            "3d",
            "modeling",
            "art-direction",
            "pbr",
            "rigging",
        ),
        bundled_scripts=BLENDER_PORTABLE_SCRIPTS,
        bundled_reference_dirs=(".agents/skills/references",),
        bundled_skill_packs=("blender",),
    ),
}

FULL_PACK = PackSpec(
    key="full",
    name="seikoagy",
    display_name="SeikoAGY Harness",
    description=(
        "Full SeikoClaw engineering, QA, security, GameDev, and Blender 3D skill suite "
        "with 24 First-Principle rules, PreToolUse command guardrails, and portable QA/contract scripts."
    ),
    accent_color="#0F766E",
    badge_text="SC",
    suggested_prompts=(
        "Run a preflight security and code-quality audit on this repository",
        "Review my current diff for root causes, blast radius, and code slop",
        "Critique my game design and scope a playable vertical micro-slice",
    ),
    keywords=(
        "seikoclaw",
        "harness",
        "engineering",
        "qa",
        "security-audit",
        "gamedev",
        "blender",
    ),
    include_rules=True,
    include_hooks=True,
    bundled_scripts=tuple(sorted(set(CORE_PORTABLE_SCRIPTS) | set(GAMEDEV_PORTABLE_SCRIPTS) | set(BLENDER_PORTABLE_SCRIPTS))),
    bundled_reference_dirs=("references", ".agents/skills/references"),
    bundled_reference_files=("templates/bot-playtest.template.ts",),
    bundled_skill_packs=("frontend", "gamedev", "blender"),
)


def classify_skill(skill_name: str) -> str:
    """Classify a canonical skill directory name into 'blender', 'gamedev', or 'core'."""
    if skill_name.startswith("bld-") or skill_name in BLENDER_EXACT_SKILLS:
        return "blender"
    if (
        skill_name.startswith("gamedev-")
        or skill_name.startswith("game-")
        or skill_name in GAMEDEV_EXACT_SKILLS
    ):
        return "gamedev"
    return "core"


def parse_skill_frontmatter(skill_md: Path) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Return (name, description, error) parsed from a SKILL.md YAML frontmatter block."""
    text = skill_md.read_text(encoding="utf-8-sig", errors="replace")
    match = re.match(r"^---\s*\r?\n(.*?)\r?\n---", text, re.DOTALL)
    if not match:
        return None, None, "missing YAML frontmatter block"

    fm = match.group(1)
    name_match = re.search(r"^name:\s*['\"]?([^\r\n'\"]+)['\"]?\s*$", fm, re.MULTILINE)
    name = name_match.group(1).strip() if name_match else None

    # Support single-line and YAML folded/literal block descriptions (>, >-, |, |-)
    desc: Optional[str] = None
    lines = fm.splitlines()
    for idx, line in enumerate(lines):
        dm = re.match(r"^description:\s*(.*)$", line)
        if not dm:
            continue
        raw_val = dm.group(1).strip()
        if raw_val in {">", ">-", "|", "|-"}:
            block_parts: List[str] = []
            for sub in lines[idx + 1 :]:
                if sub.startswith((" ", "\t")) or not sub.strip():
                    if sub.strip():
                        block_parts.append(sub.strip())
                else:
                    break
            desc = " ".join(block_parts).strip()
        else:
            desc = raw_val.strip("'\"")
        break

    return name, desc, None


def discover_valid_skills(skills_root: Path) -> Tuple[List[Path], List[str]]:
    """Return (valid_skill_dirs, skipped_non_skill_names) sorted deterministically."""
    valid: List[Path] = []
    skipped: List[str] = []
    if not skills_root.exists():
        return valid, skipped

    for entry in sorted(skills_root.iterdir(), key=lambda p: p.name):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        if (entry / "SKILL.md").is_file():
            valid.append(entry)
        else:
            skipped.append(entry.name)
    return valid, skipped


def _git_source_commit(repo_root: Path) -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return "unknown"


def _render_logo_svg(accent_color: str, badge_text: str) -> str:
    """Render a clean 128x128 1:1 SVG logo with ~10% transparent margin legible on light/dark themes."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">\n'
        '  <rect x="12" y="12" width="104" height="104" rx="24" fill="#0F172A" '
        f'stroke="{accent_color}" stroke-width="6"/>\n'
        f'  <path d="M36 42 L64 26 L92 42 L92 86 L64 102 L36 86 Z" '
        f'fill="none" stroke="{accent_color}" stroke-width="4" stroke-linejoin="round" opacity="0.45"/>\n'
        f'  <text x="64" y="75" text-anchor="middle" font-family="system-ui, -apple-system, Segoe UI, sans-serif" '
        f'font-size="38" font-weight="800" fill="#F8FAFC" letter-spacing="1">{badge_text}</text>\n'
        "</svg>\n"
    )


def _render_agy_guard_mjs() -> str:
    """
    Antigravity-native cross-platform PreToolUse guard (Node.js ESM).
    Reads JSON event on stdin, checks command against ./dangerous-patterns.txt,
    and ALWAYS exits 0 with JSON on stdout (`{"decision":"deny","reason":...}` or `{}`).
    """
    return """#!/usr/bin/env node
// SeikoAGY Antigravity-native PreToolUse command guard.
// Antigravity hooks MUST exit 0 and emit JSON on stdout (non-zero fails open).

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const patternsPath = path.join(__dirname, "dangerous-patterns.txt");

function extractCommand(payload) {
  if (!payload || typeof payload !== "object") return "";
  const candidates = [
    payload.toolCall?.args?.CommandLine,
    payload.toolCall?.args?.command,
    payload.command,
    payload.CommandLine,
    payload.tool_input?.command,
    payload.tool_input?.CommandLine,
    payload.toolInput?.command,
    payload.toolInput?.CommandLine,
    payload.arguments?.command,
    payload.arguments?.CommandLine,
    payload.input?.command,
    payload.input?.CommandLine,
  ];
  for (const c of candidates) {
    if (typeof c === "string" && c.trim().length > 0) return c;
  }
  return "";
}

function compilePatterns(rawText) {
  const regexes = [];
  for (const rawLine of rawText.split(/\\r?\\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    // Normalize POSIX [:space:] inside character classes for JS RegExp compatibility.
    const jsPattern = line.replaceAll("[:space:]", "\\\\s");
    try {
      regexes.push({ raw: line, re: new RegExp(jsPattern) });
    } catch {
      // Skip uncompilable patterns rather than crashing the guard
    }
  }
  return regexes;
}

function main() {
  let rawInput = "";
  try {
    rawInput = fs.readFileSync(0, "utf8");
  } catch {
    process.stdout.write("{}\\n");
    return;
  }

  if (!rawInput.trim()) {
    process.stdout.write("{}\\n");
    return;
  }

  let command = "";
  try {
    const parsed = JSON.parse(rawInput);
    command = extractCommand(parsed);
  } catch {
    command = rawInput.trim();
  }

  if (!command) {
    process.stdout.write("{}\\n");
    return;
  }

  if (!fs.existsSync(patternsPath)) {
    const response = {
      decision: "deny",
      reason: "SeikoAGY guard fail-closed: missing dangerous-patterns.txt",
    };
    process.stdout.write(JSON.stringify(response) + "\\n");
    return;
  }

  try {
    const patterns = compilePatterns(fs.readFileSync(patternsPath, "utf8"));
    for (const { raw, re } of patterns) {
      if (re.test(command)) {
        const response = {
          decision: "deny",
          reason: `SeikoAGY guard blocked dangerous command matching pattern: ${raw}`,
        };
        process.stdout.write(JSON.stringify(response) + "\\n");
        return;
      }
    }
  } catch (err) {
    const response = {
      decision: "deny",
      reason: `SeikoAGY guard fail-closed: ${err?.message || err}`,
    };
    process.stdout.write(JSON.stringify(response) + "\\n");
    return;
  }

  process.stdout.write("{}\\n");
}

main();
"""


def _render_agy_session_start_mjs() -> str:
    """
    Antigravity-native cross-platform SessionStart hook (Node.js ESM).
    Injects session-start-context.md via `{"injectSteps": [{"userMessage": ...}]}`.
    """
    return """#!/usr/bin/env node
// SeikoAGY Antigravity-native SessionStart directive injector.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const contextPath = path.join(__dirname, "session-start-context.md");

function main() {
  if (!fs.existsSync(contextPath)) {
    process.stdout.write("{}\\n");
    return;
  }
  const content = fs.readFileSync(contextPath, "utf8").trim();
  if (!content) {
    process.stdout.write("{}\\n");
    return;
  }
  const response = {
    injectSteps: [{ userMessage: content }],
  };
  process.stdout.write(JSON.stringify(response) + "\\n");
}

main();
"""


def _render_hooks_json() -> dict:
    """Return Antigravity-compliant hooks.json using portable relative paths."""
    return {
        "seikoagy-guard": {
            "enabled": True,
            "PreToolUse": [
                {
                    "matcher": "run_command",
                    "hooks": [
                        {
                            "type": "command",
                            "command": "node ./scripts/agy_guard.mjs",
                            "timeout": 10,
                        }
                    ],
                }
            ],
            "SessionStart": [
                {
                    "type": "command",
                    "command": "node ./scripts/agy_session_start.mjs",
                    "timeout": 10,
                }
            ],
        }
    }


def _render_plugin_json(spec: PackSpec, version: str, repo_url: str) -> dict:
    return {
        "$schema": _PLUGIN_SCHEMA_URL,
        "name": spec.name,
        "displayName": spec.display_name,
        "version": version,
        "description": spec.description,
        "logo": "assets/logo.svg",
        "suggestedPrompts": list(spec.suggested_prompts),
        "author": {
            "name": "Saikojin",
            "url": "https://github.com/Saikojin",
        },
        "homepage": repo_url,
        "repository": repo_url,
        "license": "MIT",
        "keywords": list(spec.keywords),
    }


def _render_pack_readme(
    spec: PackSpec,
    skill_names: Sequence[str],
    version: str,
    repo_url: str,
    bundled_scripts: Sequence[str] = (),
    has_references: bool = False,
) -> str:
    components = [f"- **Skills ({len(skill_names)})**: Loaded on demand via progressive disclosure or `/<skill-name>`."]
    if spec.include_rules:
        components.append("- **Rules (`rules/AGENTS.md`)**: 24 First-Principle Engineering Directives (always-on).")
    if spec.include_hooks:
        components.append(
            "- **Hooks (`hooks.json`)**: Cross-platform `PreToolUse` destructive-command guard and `SessionStart` operating directive."
        )
    if bundled_scripts:
        script_list = ", ".join(f"`{name}`" for name in bundled_scripts)
        components.append(f"- **Portable Scripts (`scripts/`)**: {script_list}.")
    if has_references:
        components.append("- **References (`references/`)**: Shared contracts, QA standards, checklists, and templates.")

    sample_skills = ", ".join(f"`{s}`" for s in skill_names[:12])
    more = f", and {len(skill_names) - 12} more." if len(skill_names) > 12 else "."

    return (
        f"# {spec.display_name}\n\n"
        f"> Compiled Antigravity plugin (v{version}) generated from [SeikoClaw-Harness](https://github.com/Saikojin/seikoclaw-harness).\n\n"
        f"{spec.description}\n\n"
        "## Included Components\n\n"
        + "\n".join(components)
        + "\n\n"
        f"Highlights: {sample_skills}{more}\n\n"
        "## Installation\n\n"
        "```bash\n"
        f"agy plugin install ./{spec.name}\n"
        "```\n\n"
        f"Or copy this directory into `~/.gemini/config/plugins/{spec.name}`.\n\n"
        f"Source repository: {repo_url}\n"
    )


def _render_monorepo_readme(
    pack_counts: Dict[str, int],
    version: str,
    source_commit: str,
    repo_url: str,
) -> str:
    total = sum(pack_counts.values())
    return (
        "# SeikoAGY — Antigravity Plugin Suite for SeikoClaw\n\n"
        f"Generated automatically from platform-agnostic [SeikoClaw-Harness](https://github.com/Saikojin/seikoclaw-harness) "
        f"(v{version}, source commit `{source_commit}`).\n\n"
        "Keeping **SeikoClaw-Harness** platform-agnostic and compiling **SeikoAGY** as modular Antigravity plugins:\n"
        "- Prevents Antigravity's skill context-budget truncation by splitting 280+ skills into toggleable packs.\n"
        "- Translates shell guardrails into Antigravity's native exit-0 JSON `PreToolUse` / `SessionStart` hook protocol.\n"
        "- Bundles portable contract, spec-coverage, interactive app-probe, and canvas QA scripts plus shared references so packs work standalone.\n"
        "- Works locally, over SSH on remote Linux hosts, in Antigravity Remote Agents (via `.agents/skills.json`), and for Marketplace submission.\n\n"
        "## Modular Plugin Packs\n\n"
        "| Plugin | Skills | Rules, Hooks, Scripts & References | Toggle Strategy |\n"
        "| :--- | :---: | :--- | :--- |\n"
        f"| `seikoagy-core` | {pack_counts.get('core', 0)} | 24 First Principles + Command Guard + SessionStart + Contract/Spec/Probe Scripts & References | Keep **Enabled** globally |\n"
        f"| `seikoagy-gamedev` | {pack_counts.get('gamedev', 0)} | Game QA/Canvas/Contract Scripts + Playtest & Mechanic References | Enable when building games |\n"
        f"| `seikoagy-blender` | {pack_counts.get('blender', 0)} | Blender Asset Validator + Shared 3D/Blender References | Enable when doing Blender 3D work |\n"
        f"| **Total** | **{total}** | | |\n\n"
        "## Quick Install\n\n"
        "### Antigravity CLI (Local or Remote SSH Linux)\n\n"
        "```bash\n"
        f"git clone {repo_url}.git\n"
        "agy plugin install ./SeikoAGY/seikoagy-core\n"
        "# Optional domain packs:\n"
        "agy plugin install ./SeikoAGY/seikoagy-gamedev\n"
        "agy plugin install ./SeikoAGY/seikoagy-blender\n"
        "```\n\n"
        "### Cross-Platform Installer Scripts (No CLI Required)\n\n"
        "```bash\n"
        "# macOS / Linux / SSH\n"
        "./install.sh                  # installs seikoagy-core\n"
        "./install.sh core gamedev     # installs core + gamedev\n"
        "./install.sh all              # installs all three packs\n"
        "```\n\n"
        "```powershell\n"
        "# Windows PowerShell\n"
        ".\\install.ps1                # installs seikoagy-core\n"
        ".\\install.ps1 -Packs core,gamedev\n"
        ".\\install.ps1 -Packs all\n"
        "```\n\n"
        "### Antigravity Remote Agents (Cloud Sandbox)\n\n"
        "Attach this repository (`Saikojin/SeikoAGY`) as a **GitHub Resource** in your Remote Project. "
        "Its root `.agents/skills.json` and `.agents/rules/AGENTS.md` automatically register `seikoagy-core` in cloud sessions.\n\n"
        "## Updating from SeikoClaw-Harness\n\n"
        "Do not edit generated skill copies here directly. Edit canonical sources in `SeikoClaw-Harness` and run:\n\n"
        "```bash\n"
        "python seikoclaw.py build-agy-plugin --out ../SeikoAGY\n"
        "```\n"
    )


def _render_install_sh() -> str:
    return """#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_ROOT="${HOME}/.gemini/config/plugins"

if [ "$#" -eq 0 ]; then
  PACKS=("core")
elif [ "$1" = "all" ]; then
  PACKS=("core" "gamedev" "blender")
else
  PACKS=("$@")
fi

mkdir -p "$TARGET_ROOT"

for pack in "${PACKS[@]}"; do
  case "$pack" in
    core|gamedev|blender) dir_name="seikoagy-${pack}" ;;
    seikoagy-*) dir_name="$pack" ;;
    *) echo "[ERROR] Unknown pack: $pack (expected core, gamedev, blender, or all)" >&2; exit 1 ;;
  esac

  src="${SCRIPT_DIR}/${dir_name}"
  if [ ! -d "$src" ]; then
    echo "[ERROR] Pack directory not found: $src" >&2
    exit 1
  fi

  if command -v agy >/dev/null 2>&1; then
    echo "[INSTALL] agy plugin install $src"
    agy plugin install "$src"
  else
    dest="${TARGET_ROOT}/${dir_name}"
    rm -rf "$dest"
    cp -R "$src" "$dest"
    echo "[INSTALL] Installed ${dir_name} -> ${dest}"
  fi
done
"""


def _render_install_ps1() -> str:
    return """param(
    [string[]]$Packs = @("core")
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$TargetRoot = Join-Path $env:USERPROFILE ".gemini\\config\\plugins"

if ($Packs.Count -eq 1 -and $Packs[0] -eq "all") {
    $Packs = @("core", "gamedev", "blender")
}

New-Item -ItemType Directory -Force -Path $TargetRoot | Out-Null

foreach ($pack in $Packs) {
    $dirName = switch -Regex ($pack) {
        "^(core|gamedev|blender)$" { "seikoagy-$pack" }
        "^seikoagy-" { $pack }
        default { throw "Unknown pack: $pack (expected core, gamedev, blender, or all)" }
    }

    $src = Join-Path $ScriptDir $dirName
    if (-not (Test-Path $src)) {
        throw "Pack directory not found: $src"
    }

    $agyCmd = Get-Command agy -ErrorAction SilentlyContinue
    if ($agyCmd) {
        Write-Host "[INSTALL] agy plugin install $src"
        & agy plugin install $src
    } else {
        $dest = Join-Path $TargetRoot $dirName
        if (Test-Path $dest) {
            Remove-Item -Recurse -Force $dest
        }
        Copy-Item -Recurse -Force $src $dest
        Write-Host "[INSTALL] Installed $dirName -> $dest"
    }
}
"""


def _copy_tree_clean(src: Path, dst: Path, dirs_exist_ok: bool = False) -> None:
    def _ignore(_dir: str, names: List[str]) -> List[str]:
        return [n for n in names if n in _SKIP_DIR_NAMES or n.endswith(".pyc")]

    shutil.copytree(src, dst, ignore=_ignore, dirs_exist_ok=dirs_exist_ok)


def _clean_directory_preserving_git(target: Path) -> None:
    """Remove generated files inside target while preserving .git metadata."""
    if not target.exists():
        target.mkdir(parents=True, exist_ok=True)
        return
    for entry in list(target.iterdir()):
        if entry.name == ".git":
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()


def _write_text_lf(path: Path, content: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Normalize to LF so cross-platform git diffs stay deterministic
    normalized = content.replace("\r\n", "\n")
    path.write_text(normalized, encoding="utf-8", newline="\n")
    if executable:
        try:
            mode = path.stat().st_mode
            path.chmod(mode | 0o755)
        except OSError:
            pass


def build_single_plugin(
    source_root: Path,
    dest_dir: Path,
    spec: PackSpec,
    skill_dirs: Sequence[Path],
    version: str,
    repo_url: str,
) -> Dict[str, object]:
    """Build one standalone Antigravity plugin directory cleanly and deterministically."""
    _clean_directory_preserving_git(dest_dir)

    # 1. plugin.json
    plugin_manifest = _render_plugin_json(spec, version=version, repo_url=repo_url)
    _write_text_lf(dest_dir / "plugin.json", json.dumps(plugin_manifest, indent=2) + "\n")

    # 2. assets/logo.svg
    _write_text_lf(
        dest_dir / "assets" / "logo.svg",
        _render_logo_svg(spec.accent_color, spec.badge_text),
    )

    # 3. skills/<name>/
    skills_dest = dest_dir / "skills"
    skills_dest.mkdir(parents=True, exist_ok=True)
    skill_names: List[str] = []
    for skill_src in sorted(skill_dirs, key=lambda p: p.name):
        dest_skill_dir = skills_dest / skill_src.name
        _copy_tree_clean(skill_src, dest_skill_dir)
        skill_md = dest_skill_dir / "SKILL.md"
        if skill_md.is_file():
            raw = skill_md.read_text(encoding="utf-8-sig")
            if "../../skill-packs/" in raw:
                _write_text_lf(skill_md, raw.replace("../../skill-packs/", "../../references/skill-packs/"))
        skill_names.append(skill_src.name)

    # 4. rules/AGENTS.md (always-on)
    if spec.include_rules:
        principles_src = source_root / ".agents" / "rules" / "principles.md"
        if principles_src.is_file():
            principles_text = principles_src.read_text(encoding="utf-8-sig")
            _write_text_lf(dest_dir / "rules" / "AGENTS.md", principles_text)

    # 5. hooks.json + portable Node.js hook shims
    if spec.include_hooks:
        hooks_src_dir = source_root / ".agents" / "hooks"
        scripts_dest = dest_dir / "scripts"
        scripts_dest.mkdir(parents=True, exist_ok=True)

        _write_text_lf(scripts_dest / "agy_guard.mjs", _render_agy_guard_mjs(), executable=True)
        _write_text_lf(scripts_dest / "agy_session_start.mjs", _render_agy_session_start_mjs(), executable=True)

        patterns_src = hooks_src_dir / "dangerous-patterns.txt"
        if patterns_src.is_file():
            _write_text_lf(
                scripts_dest / "dangerous-patterns.txt",
                patterns_src.read_text(encoding="utf-8-sig"),
            )

        ctx_src = hooks_src_dir / "session-start-context.md"
        if ctx_src.is_file():
            _write_text_lf(
                scripts_dest / "session-start-context.md",
                ctx_src.read_text(encoding="utf-8-sig"),
            )

        _write_text_lf(dest_dir / "hooks.json", json.dumps(_render_hooks_json(), indent=2) + "\n")

    # 6. Portable standalone scripts (contract, spec-coverage, interactive probe, canvas/asset QA)
    copied_scripts: List[str] = []
    if spec.bundled_scripts:
        scripts_dest = dest_dir / "scripts"
        scripts_dest.mkdir(parents=True, exist_ok=True)
        for rel_script in spec.bundled_scripts:
            src_script = source_root / rel_script
            if src_script.is_file():
                _write_text_lf(
                    scripts_dest / src_script.name,
                    src_script.read_text(encoding="utf-8-sig"),
                    executable=True,
                )
                copied_scripts.append(src_script.name)

    # 7. Shared references, templates, and Tier 2 skill-packs
    refs_dest = dest_dir / "references"
    for rel_dir in spec.bundled_reference_dirs:
        src_ref_dir = source_root / rel_dir
        if src_ref_dir.is_dir():
            _copy_tree_clean(src_ref_dir, refs_dest, dirs_exist_ok=True)

    for rel_file in spec.bundled_reference_files:
        src_ref_file = source_root / rel_file
        if src_ref_file.is_file():
            _write_text_lf(
                refs_dest / src_ref_file.name,
                src_ref_file.read_text(encoding="utf-8-sig"),
            )

    pack_playbooks = 0
    for pack_name in spec.bundled_skill_packs:
        pack_src = source_root / ".agents" / "skill-packs" / pack_name
        if pack_src.is_dir():
            pack_dest = refs_dest / "skill-packs" / pack_name
            _copy_tree_clean(pack_src, pack_dest, dirs_exist_ok=True)
            pack_playbooks += sum(
                1 for item in pack_dest.iterdir()
                if item.is_dir() and not item.name.startswith(".") and (item / "SKILL.md").is_file()
            )

    has_references = refs_dest.is_dir() and any(refs_dest.iterdir())

    # 8. README.md
    _write_text_lf(
        dest_dir / "README.md",
        _render_pack_readme(
            spec,
            skill_names,
            version=version,
            repo_url=repo_url,
            bundled_scripts=copied_scripts,
            has_references=has_references,
        ),
    )

    return {
        "name": spec.name,
        "path": str(dest_dir),
        "skills": len(skill_names),
        "has_rules": (dest_dir / "rules" / "AGENTS.md").is_file(),
        "has_hooks": (dest_dir / "hooks.json").is_file(),
        "bundled_scripts": len(copied_scripts),
        "has_references": has_references,
    }


def validate_plugin_dir(plugin_dir: Path) -> Tuple[bool, List[str], List[str]]:
    """
    Validate a plugin directory against Antigravity's plugin specification
    (https://antigravity.google/schemas/v1/plugin.json and build-plugins docs).
    Returns (ok, errors, warnings).
    """
    errors: List[str] = []
    warnings: List[str] = []

    manifest_path = plugin_dir / "plugin.json"
    if not manifest_path.is_file():
        return False, [f"{plugin_dir}: missing plugin.json"], warnings

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, [f"{plugin_dir}/plugin.json: invalid JSON ({exc})"], warnings

    if not isinstance(manifest, dict):
        return False, [f"{plugin_dir}/plugin.json: root must be a JSON object"], warnings

    unknown_keys = set(manifest.keys()) - _ALLOWED_PLUGIN_JSON_KEYS
    if unknown_keys:
        errors.append(f"plugin.json: unknown top-level keys (additionalProperties=false): {sorted(unknown_keys)}")

    name = manifest.get("name")
    if not isinstance(name, str) or not _KEBAB_RE.match(name):
        errors.append(f"plugin.json: invalid kebab-case name {name!r}")
    elif any(name.startswith(p) for p in _FORBIDDEN_BRAND_PREFIXES):
        errors.append(f"plugin.json: name {name!r} must not start with forbidden brand prefix")

    display_name = manifest.get("displayName", "")
    if isinstance(display_name, str) and display_name:
        if any(display_name.lower().startswith(p) for p in _FORBIDDEN_BRAND_PREFIXES):
            errors.append(f"plugin.json: displayName {display_name!r} must not start with forbidden brand prefix")
    else:
        warnings.append("plugin.json: missing displayName")

    for req_market in ("version", "description", "author"):
        if not manifest.get(req_market):
            warnings.append(f"plugin.json: missing Marketplace field '{req_market}'")

    prompts = manifest.get("suggestedPrompts")
    if prompts is not None:
        if not isinstance(prompts, list) or len(prompts) > 3:
            errors.append("plugin.json: suggestedPrompts must be a list of at most 3 strings")

    logo = manifest.get("logo")
    if logo:
        if logo.startswith(("http://", "https://", "/")):
            errors.append(f"plugin.json: logo must be a relative local path, got {logo!r}")
        else:
            logo_path = plugin_dir / logo
            if not logo_path.is_file():
                errors.append(f"plugin.json: logo file not found: {logo}")
            elif logo_path.suffix.lower() not in _VALID_LOGO_EXTS:
                errors.append(f"plugin.json: unsupported logo extension: {logo_path.suffix}")
    else:
        warnings.append("plugin.json: missing logo")

    # Top-level entry hygiene check (mirrors agy plugin validate --strict)
    for entry in sorted(plugin_dir.iterdir(), key=lambda p: p.name):
        if entry.name == ".git":
            continue
        if entry.name not in _ALLOWED_PLUGIN_TOP_ENTRIES:
            warnings.append(f"unrecognized top-level entry: {entry.name}")

    # Validate skills/
    skills_dir = plugin_dir / "skills"
    if skills_dir.is_dir():
        for entry in sorted(skills_dir.iterdir(), key=lambda p: p.name):
            if not entry.is_dir():
                warnings.append(f"skills/{entry.name}: non-directory file inside skills/")
                continue
            sm = entry / "SKILL.md"
            if not sm.is_file():
                errors.append(f"skills/{entry.name}: missing SKILL.md")
                continue
            sname, sdesc, err = parse_skill_frontmatter(sm)
            if err:
                errors.append(f"skills/{entry.name}/SKILL.md: {err}")
                continue
            if sname != entry.name:
                errors.append(f"skills/{entry.name}/SKILL.md: frontmatter name {sname!r} != dir name {entry.name!r}")
            if not sname or not _KEBAB_RE.match(sname) or len(sname) > 64:
                errors.append(f"skills/{entry.name}/SKILL.md: invalid skill name {sname!r}")
            if not sdesc:
                errors.append(f"skills/{entry.name}/SKILL.md: missing description")
            elif len(sdesc) > 1024:
                warnings.append(f"skills/{entry.name}/SKILL.md: description exceeds 1024 chars ({len(sdesc)})")

    # Validate hooks.json
    hooks_path = plugin_dir / "hooks.json"
    if hooks_path.is_file():
        try:
            hooks_data = json.loads(hooks_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"hooks.json: invalid JSON ({exc})")
            hooks_data = {}

        if not isinstance(hooks_data, dict):
            errors.append("hooks.json: root must be a JSON object")
        else:
            for group_name, group_val in hooks_data.items():
                if not isinstance(group_val, dict):
                    errors.append(f"hooks.json: group {group_name!r} must be an object")
                    continue
                for event_name in ("PreToolUse", "PostToolUse"):
                    if event_name not in group_val:
                        continue
                    arr = group_val[event_name]
                    if not isinstance(arr, list):
                        errors.append(f"hooks.json:{group_name}.{event_name} must be an array")
                        continue
                    for idx, item in enumerate(arr):
                        if not isinstance(item, dict) or "hooks" not in item or not isinstance(item["hooks"], list):
                            errors.append(f"hooks.json:{group_name}.{event_name}[{idx}] must wrap handlers in {{matcher, hooks}}")
                            continue
                        for h in item["hooks"]:
                            _validate_hook_handler(plugin_dir, h, f"{group_name}.{event_name}[{idx}]", errors)
                for event_name in ("SessionStart", "PreInvocation", "PostInvocation", "Stop"):
                    if event_name not in group_val:
                        continue
                    arr = group_val[event_name]
                    if not isinstance(arr, list):
                        errors.append(f"hooks.json:{group_name}.{event_name} must be a flat array")
                        continue
                    for idx, h in enumerate(arr):
                        if isinstance(h, dict) and "hooks" in h:
                            errors.append(f"hooks.json:{group_name}.{event_name}[{idx}] must be a flat handler, not matcher-wrapped")
                        else:
                            _validate_hook_handler(plugin_dir, h, f"{group_name}.{event_name}[{idx}]", errors)

    return len(errors) == 0, errors, warnings


def _validate_hook_handler(plugin_dir: Path, handler: object, label: str, errors: List[str]) -> None:
    if not isinstance(handler, dict):
        errors.append(f"hooks.json:{label}: handler must be an object")
        return
    cmd = handler.get("command", "")
    if not isinstance(cmd, str) or not cmd.strip():
        errors.append(f"hooks.json:{label}: missing command")
        return
    if "${PLUGIN_ROOT}" in cmd:
        errors.append(f"hooks.json:{label}: use relative paths (./scripts/...) instead of ${{PLUGIN_ROOT}}")
    for token in cmd.split():
        if token.startswith("./"):
            rel_target = plugin_dir / token[2:]
            if not rel_target.is_file():
                errors.append(f"hooks.json:{label}: referenced script missing: {token}")


def build_seikoagy(
    source_root: Path,
    out_dir: Path,
    profile: str = "modular",
    version: str = "1.0.0",
    repo_url: str = "https://github.com/Saikojin/SeikoAGY",
    install: bool = False,
    install_packs: Optional[Sequence[str]] = None,
    install_dir: Optional[Path] = None,
    init_git: bool = False,
) -> Dict[str, object]:
    """
    Compile SeikoClaw-Harness canonical sources into SeikoAGY Antigravity plugin(s),
    validate every generated plugin, and optionally install selected packs locally.
    """
    source_root = source_root.resolve()
    out_dir = out_dir.resolve()
    skills_root = source_root / ".agents" / "skills"

    valid_skills, skipped_non_skills = discover_valid_skills(skills_root)
    if not valid_skills:
        raise RuntimeError(f"No valid skills (with SKILL.md) found under {skills_root}")

    source_commit = _git_source_commit(source_root)
    built_plugins: List[Dict[str, object]] = []
    validation_results: Dict[str, Dict[str, object]] = {}

    if profile == "full":
        info = build_single_plugin(
            source_root=source_root,
            dest_dir=out_dir,
            spec=FULL_PACK,
            skill_dirs=valid_skills,
            version=version,
            repo_url=repo_url,
        )
        built_plugins.append(info)
        ok, errs, warns = validate_plugin_dir(out_dir)
        validation_results[FULL_PACK.name] = {"ok": ok, "errors": errs, "warnings": warns}
    elif profile == "modular":
        _clean_directory_preserving_git(out_dir)

        grouped: Dict[str, List[Path]] = {"core": [], "gamedev": [], "blender": []}
        for sdir in valid_skills:
            grouped[classify_skill(sdir.name)].append(sdir)

        pack_counts: Dict[str, int] = {}
        for pack_key, spec in MODULAR_PACKS.items():
            pack_dir = out_dir / spec.name
            info = build_single_plugin(
                source_root=source_root,
                dest_dir=pack_dir,
                spec=spec,
                skill_dirs=grouped[pack_key],
                version=version,
                repo_url=repo_url,
            )
            built_plugins.append(info)
            pack_counts[pack_key] = len(grouped[pack_key])
            ok, errs, warns = validate_plugin_dir(pack_dir)
            validation_results[spec.name] = {"ok": ok, "errors": errs, "warnings": warns}

        # Root metadata, installers, license, and Remote-Agent .agents/ pointer
        _write_text_lf(
            out_dir / "README.md",
            _render_monorepo_readme(pack_counts, version=version, source_commit=source_commit, repo_url=repo_url),
        )
        _write_text_lf(out_dir / "install.sh", _render_install_sh(), executable=True)
        _write_text_lf(out_dir / "install.ps1", _render_install_ps1())
        _write_text_lf(
            out_dir / ".gitignore",
            ".DS_Store\nThumbs.db\n*.pyc\n__pycache__/\n",
        )
        _write_text_lf(
            out_dir / "LICENSE",
            (
                "MIT License\n\n"
                "Copyright (c) 2026 Saikojin (SeikoClaw)\n\n"
                "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
                "of this software and associated documentation files (the \"Software\"), to deal\n"
                "in the Software without restriction, including without limitation the rights\n"
                "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
                "copies of the Software, and to permit persons to whom the Software is\n"
                "furnished to do so, subject to the following conditions:\n\n"
                "The above copyright notice and this permission notice shall be included in all\n"
                "copies or substantial portions of the Software.\n\n"
                "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n"
                "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
                "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\n"
                "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\n"
                "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\n"
                "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\n"
                "SOFTWARE.\n"
            ),
        )

        # Remote-Agent auto-discovery pointer at SeikoAGY repo root
        _write_text_lf(
            out_dir / ".agents" / "skills.json",
            json.dumps({"entries": [{"path": "seikoagy-core/skills"}]}, indent=2) + "\n",
        )
        principles_src = source_root / ".agents" / "rules" / "principles.md"
        if principles_src.is_file():
            _write_text_lf(
                out_dir / ".agents" / "rules" / "AGENTS.md",
                principles_src.read_text(encoding="utf-8-sig"),
            )

        # Deterministic sync metadata (no wall-clock timestamp so CI diffs stay clean)
        sync_meta = {
            "generator": "scripts/build_agy_plugin.py",
            "profile": profile,
            "version": version,
            "sourceRepo": "https://github.com/Saikojin/seikoclaw-harness",
            "sourceCommit": source_commit,
            "packs": {spec.name: pack_counts[k] for k, spec in MODULAR_PACKS.items()},
            "frontloadedSkills": len(valid_skills),
            "packPlaybooks": sum(r.get("pack_playbooks", 0) for r in pack_results.values()) if "pack_results" in locals() else 0,
            "totalSkills": len(valid_skills),
            "skippedNonSkillDirs": skipped_non_skills,
        }
        _write_text_lf(out_dir / "sync-meta.json", json.dumps(sync_meta, indent=2) + "\n")
    else:
        raise ValueError(f"Unsupported profile: {profile!r} (expected 'modular' or 'full')")

    if init_git and not (out_dir / ".git").exists():
        subprocess.run(["git", "init", "-b", "main"], cwd=str(out_dir), check=False, capture_output=True)

    installed_paths: List[str] = []
    if install:
        target_plugins_root = (install_dir or (Path.home() / ".gemini" / "config" / "plugins")).resolve()
        target_plugins_root.mkdir(parents=True, exist_ok=True)
        if profile == "full":
            dest = target_plugins_root / FULL_PACK.name
            _clean_directory_preserving_git(dest)
            shutil.rmtree(dest)
            _copy_tree_clean(out_dir, dest)
            installed_paths.append(str(dest))
        else:
            selected = list(install_packs or ["core"])
            if "all" in selected:
                selected = list(MODULAR_PACKS.keys())
            for key in selected:
                norm_key = key.replace("seikoagy-", "")
                if norm_key not in MODULAR_PACKS:
                    raise ValueError(f"Unknown pack for --install: {key!r}")
                spec = MODULAR_PACKS[norm_key]
                src_pack = out_dir / spec.name
                dest_pack = target_plugins_root / spec.name
                if dest_pack.exists():
                    shutil.rmtree(dest_pack)
                _copy_tree_clean(src_pack, dest_pack)
                installed_paths.append(str(dest_pack))

    all_valid = all(v["ok"] for v in validation_results.values())
    return {
        "ok": all_valid,
        "profile": profile,
        "version": version,
        "source_commit": source_commit,
        "out_dir": str(out_dir),
        "plugins": built_plugins,
        "skipped_non_skills": skipped_non_skills,
        "validation": validation_results,
        "installed": installed_paths,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compile platform-agnostic SeikoClaw-Harness into SeikoAGY Antigravity plugin(s)."
    )
    parser.add_argument(
        "--source",
        type=str,
        default=str(_REPO_ROOT),
        help="Path to SeikoClaw-Harness repository root (default: this repo)",
    )
    parser.add_argument(
        "--out",
        type=str,
        default=str(_DEFAULT_OUT),
        help="Output directory for SeikoAGY repo/plugin (default: ../SeikoAGY)",
    )
    parser.add_argument(
        "--profile",
        choices=["modular", "full"],
        default="modular",
        help="Build modular packs (seikoagy-core/gamedev/blender) or a single unified plugin (full)",
    )
    parser.add_argument("--version", type=str, default="1.0.0", help="Semantic version for plugin.json")
    parser.add_argument(
        "--repo-url",
        type=str,
        default="https://github.com/Saikojin/SeikoAGY",
        help="Public repository URL written to plugin.json and README",
    )
    parser.add_argument(
        "--install",
        action="store_true",
        help="Also install built pack(s) into ~/.gemini/config/plugins/",
    )
    parser.add_argument(
        "--packs",
        type=str,
        default="core",
        help="Comma-separated packs to install when --install is set (core,gamedev,blender,all)",
    )
    parser.add_argument(
        "--install-dir",
        type=str,
        help="Override target Antigravity plugins directory when --install is set",
    )
    parser.add_argument(
        "--init-git",
        action="store_true",
        help="Initialize a git repository (branch 'main') in --out if not already initialized",
    )
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON summary")

    args = parser.parse_args(argv)
    packs = [p.strip() for p in args.packs.split(",") if p.strip()]

    result = build_seikoagy(
        source_root=Path(args.source),
        out_dir=Path(args.out),
        profile=args.profile,
        version=args.version,
        repo_url=args.repo_url,
        install=args.install,
        install_packs=packs,
        install_dir=Path(args.install_dir) if args.install_dir else None,
        init_git=args.init_git,
    )

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"[SEIKOAGY] Built profile={result['profile']} v{result['version']} -> {result['out_dir']}")
        for p in result["plugins"]:
            v = result["validation"][p["name"]]
            status = "PASS" if v["ok"] else "FAIL"
            print(
                f"  - {p['name']}: {p['skills']} skills | rules={p['has_rules']} | hooks={p['has_hooks']} "
                f"| scripts={p['bundled_scripts']} | refs={p['has_references']} "
                f"| validate={status} ({len(v['errors'])} errors, {len(v['warnings'])} warnings)"
            )
            for err in v["errors"]:
                print(f"      [ERROR] {err}")
            for warn in v["warnings"]:
                print(f"      [WARN]  {warn}")
        if result["skipped_non_skills"]:
            print(f"  Skipped non-skill directories: {', '.join(result['skipped_non_skills'])}")
        if result["installed"]:
            print(f"  Installed to: {', '.join(result['installed'])}")

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
