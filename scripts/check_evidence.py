#!/usr/bin/env python3
"""Verify that a web/Three.js game report's cited evidence exists on disk.

Manifest mode checks a declared capture set from one run (runId, viewport,
acknowledged state, non-blank canvas, zero browser errors, non-stub files).
Legacy report mode checks cited paths and discovered inspector reports.

    python scripts/check_evidence.py ./my-game --manifest artifacts/evidence.json
    python scripts/check_evidence.py ./my-game --report artifacts/final-evidence.md
    python scripts/check_evidence.py ./my-game --validation artifacts/validation.json

Exit 0 when every declared/cited artifact resolves; exit 1 with specific failures.
Adapted for SeikoClaw-Harness from threejs-game-skills (MIT).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

MEDIA_FLOORS = {
    ".png": 1024,
    ".jpg": 1024,
    ".jpeg": 1024,
    ".webp": 512,
    ".gif": 512,
    ".glb": 1024,
    ".gltf": 512,
    ".fbx": 1024,
    ".obj": 512,
    ".mp3": 512,
    ".wav": 512,
    ".ogg": 512,
    ".m4a": 512,
    ".mp4": 1024,
    ".webm": 1024,
    ".json": 2,
}

PATH_TOKEN = re.compile(
    r"(?<![\w/.:~-])((?:/|~/|\.{1,2}/)?(?:[\w.-]+/)+[\w.-]+\.(?:"
    + "|".join(ext.lstrip(".") for ext in MEDIA_FLOORS)
    + r"))(?![\w/])",
    re.IGNORECASE,
)
MARKDOWN_LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*(?:<([^>\n]+)>|([^\n]+?))\s*\)")
INLINE_CODE = re.compile(r"`([^`\n]+)`")
COMMAND_NAMES = {"python", "python3", "node", "npm", "npx", "uv", "bash", "sh", "zsh", "powershell", "pwsh"}

BUILD_CLAIM = re.compile(
    r"production build|npm run build|vite build|preview server|dist/", re.IGNORECASE
)

SKIP_PREFIXES = ("node_modules/", "skills/", "scripts/", "src/", "tests/")


def find_paths(report_text: str) -> list[str]:
    """Read link/code destinations intact, then unquoted legacy path tokens."""
    candidates: list[tuple[int, str]] = []
    remaining = list(report_text)
    for pattern in (MARKDOWN_LINK, INLINE_CODE):
        for match in pattern.finditer("".join(remaining)):
            raw = next(group for group in match.groups() if group is not None).strip()
            if pattern is INLINE_CODE:
                try:
                    words = shlex.split(raw)
                except ValueError:
                    words = []
                is_command = bool(words) and (
                    words[0] in COMMAND_NAMES or any(word.startswith("--") for word in words[1:])
                )
                if is_command or raw.startswith(("https://", "http://")):
                    remaining[match.start():match.end()] = " " * (match.end() - match.start())
                    continue
            if pattern is MARKDOWN_LINK:
                raw = re.sub(r"\s+[\"'].*[\"']$", "", raw)
                parsed = urlsplit(raw)
                if parsed.scheme or parsed.netloc:
                    raw = ""
                else:
                    raw = unquote(parsed.path)
            if Path(raw).suffix.lower() in MEDIA_FLOORS:
                candidates.append((match.start(), raw))
                remaining[match.start():match.end()] = " " * (match.end() - match.start())
            elif pattern is MARKDOWN_LINK:
                remaining[match.start():match.end()] = " " * (match.end() - match.start())
    candidates.extend((match.start(), match.group(1)) for match in PATH_TOKEN.finditer("".join(remaining)))
    return list(dict.fromkeys(
        candidate for _, candidate in sorted(candidates)
        if not candidate.lower().startswith(SKIP_PREFIXES)
    ))


def resolve(candidate: str, roots: list[Path], *, allow_cwd: bool = True) -> Path | None:
    """Resolve a cited path against each root, then as given."""
    expanded = Path(candidate).expanduser()
    if expanded.is_absolute():
        return expanded if expanded.exists() else None
    for root in roots:
        resolved = root / expanded
        if resolved.exists():
            return resolved
    direct = Path(candidate)
    return direct if allow_cwd and direct.exists() else None


def check_artifacts(paths: list[str], roots: list[Path], *, allow_cwd: bool = True) -> tuple[list[str], list[str]]:
    failures: list[str] = []
    confirmed: list[str] = []
    for candidate in paths:
        resolved = resolve(candidate, roots, allow_cwd=allow_cwd)
        if resolved is None:
            failures.append(f"cited path does not exist: {candidate}")
            continue
        if not resolved.is_file():
            failures.append(f"cited path is not a file: {candidate}")
            continue
        try:
            size = resolved.stat().st_size
        except OSError as exc:
            failures.append(f"cannot inspect {candidate}: {exc}")
            continue
        floor = MEDIA_FLOORS.get(resolved.suffix.lower(), 1)
        if size < floor:
            failures.append(
                f"cited path is a stub ({size} bytes, expected >= {floor}): {candidate}"
            )
            continue
        confirmed.append(f"{candidate} ({size:,} bytes)")
    return confirmed, failures


PRUNED_DIRS = {"node_modules", ".git", "dist", ".vite", "test-results", "playwright-report"}


def _project_json_files(project: Path):
    """Walk the project without descending into dependency or build output trees."""
    for root, dirs, files in os.walk(project):
        dirs[:] = [name for name in dirs if name not in PRUNED_DIRS]
        for name in files:
            if name.endswith(".json") and name != "package-lock.json":
                yield Path(root) / name


def find_inspector_reports(project: Path) -> list[Path]:
    """JSON files written by inspect_web_canvas.mjs, wherever they landed."""
    found: list[Path] = []
    for path in _project_json_files(project):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if isinstance(data, dict) and "screenshotPath" in data and "result" in data:
            found.append(path)
    return sorted(found)


def read_json_object(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def inspect_report(report: Path, project: Path, data: dict, *, strict_paths: bool = False) -> tuple[list[str], list[str]]:
    result = data.get("result")
    if not isinstance(result, dict) or result.get("ok") is not True:
        return [], [f"inspector {report} does not report a non-blank canvas"]
    shot = data.get("screenshotPath")
    if not isinstance(shot, str) or not shot.strip():
        return [], [f"inspector {report} has no screenshotPath"]
    roots = [project] if strict_paths else [project, report.parent]
    _, failures = check_artifacts([shot], roots, allow_cwd=not strict_paths)
    for field in ("consoleErrors", "pageErrors"):
        errors = data.get(field, [])
        if not isinstance(errors, list) or errors:
            failures.append(f"inspector {report} has {field}: {errors}")
    if failures:
        return [], failures
    metrics = result.get("metrics") or {}
    entropy = metrics.get("colorEntropyBits") if isinstance(metrics, dict) else None
    detail = f", colorEntropyBits={entropy:.2f}" if isinstance(entropy, (int, float)) else ""
    label = f"{data.get('mode', '?')}/{data.get('state') or 'default'}"
    return [f"{report} ({label}) non-blank{detail}"], []


def check_inspector(project: Path) -> tuple[list[str], list[str]]:
    reports = find_inspector_reports(project)
    if not reports:
        return [], [
            "no canvas inspector JSON found under "
            f"{project} - run `node scripts/inspect_web_canvas.mjs` or "
            "`npm run inspect:canvas` before claiming visual evidence"
        ]

    confirmed: list[str] = []
    failures: list[str] = []
    for report in reports:
        try:
            ok, bad = inspect_report(report, project, read_json_object(report))
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            ok, bad = [], [f"cannot read inspector {report}: {exc}"]
        confirmed.extend(ok)
        failures.extend(bad)

    return confirmed, failures


def check_manifest(project: Path, manifest_path: Path) -> tuple[list[str], list[str]]:
    """Validate only the reports explicitly assigned to this run and state set."""
    try:
        manifest = read_json_object(manifest_path)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        return [], [f"cannot read manifest {manifest_path}: {exc}"]
    run_id = manifest.get("runId")
    captures = manifest.get("captures")
    if type(manifest.get("version")) is not int or manifest["version"] != 1:
        return [], ["manifest version must be 1"]
    if not isinstance(run_id, str) or not run_id.strip():
        return [], ["manifest requires a nonempty runId"]
    if not isinstance(captures, list) or not captures:
        return [], ["manifest requires a nonempty captures list"]

    confirmed: list[str] = []
    failures: list[str] = []
    seen: set[tuple[str, str | None]] = set()
    reports: set[Path] = set()
    for index, capture in enumerate(captures):
        if not isinstance(capture, dict):
            failures.append(f"capture {index} must be an object")
            continue
        mode, state, report_name = capture.get("mode"), capture.get("state"), capture.get("report")
        if mode not in ("desktop", "mobile") or "state" not in capture or not (
            state is None or isinstance(state, str) and state.strip()
        ) or not isinstance(report_name, str) or not report_name.strip():
            failures.append(f"capture {index} requires mode desktop|mobile, state string|null, and report path")
            continue
        key = (mode, state)
        if key in seen:
            failures.append(f"duplicate capture {mode}/{state or 'default'}")
            continue
        seen.add(key)
        report = Path(report_name).expanduser()
        report = (report if report.is_absolute() else project / report).resolve()
        if report in reports:
            failures.append(f"inspector report reused for multiple captures: {report}")
            continue
        reports.add(report)
        try:
            data = read_json_object(report)
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            failures.append(f"cannot read declared capture {report}: {exc}")
            continue
        expected = {
            "runId": run_id,
            "mode": mode,
            "state": state,
            "requestedState": state,
            "appliedState": state,
        }
        mismatches = [field for field, value in expected.items() if field not in data or data[field] != value]
        if mismatches:
            failures.append(f"inspector {report} mismatches declared capture: {', '.join(mismatches)}")
            continue
        ok, bad = inspect_report(report, project, data, strict_paths=True)
        confirmed.extend(ok)
        failures.extend(bad)

    artifacts = manifest.get("artifacts", [])
    if not isinstance(artifacts, list) or any(not isinstance(item, str) or not item.strip() for item in artifacts):
        failures.append("manifest artifacts must be a list of nonempty file paths")
    else:
        ok, bad = check_artifacts(artifacts, [project], allow_cwd=False)
        confirmed.extend(ok)
        failures.extend(bad)
    return confirmed, failures


def check_build(project: Path) -> tuple[list[str], list[str]]:
    dist = project / "dist"
    if not dist.is_dir():
        return [], [
            "report claims a production build but there is no dist/ directory in "
            f"{project}"
        ]
    entries = [p for p in dist.rglob("*") if p.is_file()]
    if not entries:
        return [], [f"report claims a production build but {dist} is empty"]
    return [f"dist/ present ({len(entries)} files)"], []


def _is_non_neg_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_nonempty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_plan_record(data: dict) -> tuple[list[str], list[str]]:
    confirmed: list[str] = []
    failures: list[str] = []
    if not _is_non_neg_int(data.get("previousRevision")):
        failures.append("plan.previousRevision must be an integer >= 0")
    if not _is_nonempty_str(data.get("reason")):
        failures.append("plan.reason must be a non-empty string")
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        failures.append("plan.scenarios must be a non-empty list")
        return confirmed, failures

    required_fields = (
        "id", "source", "importance", "action", "expected",
        "adverse", "environment", "signal", "boundary",
    )
    seen_ids: set[str] = set()
    for idx, sc in enumerate(scenarios):
        if not isinstance(sc, dict):
            failures.append(f"plan.scenarios[{idx}] must be an object")
            continue
        for field in required_fields:
            if field not in sc:
                failures.append(f"plan.scenarios[{idx}] missing required field: {field}")
        sc_id = sc.get("id")
        if not _is_nonempty_str(sc_id):
            failures.append(f"plan.scenarios[{idx}].id must be a non-empty string")
        elif sc_id in seen_ids:
            failures.append(f"duplicate scenario id in plan: {sc_id}")
        else:
            seen_ids.add(sc_id)
        if sc.get("importance") not in {"required", "supplementary"}:
            failures.append(f"plan.scenarios[{idx}].importance must be 'required' or 'supplementary'")
    if not failures:
        confirmed.append(f"validation plan ({len(scenarios)} scenario(s))")
    return confirmed, failures


def _check_run_record(project: Path, data: dict) -> tuple[list[str], list[str]]:
    confirmed: list[str] = []
    failures: list[str] = []
    for field in ("id", "head"):
        if not _is_nonempty_str(data.get(field)):
            failures.append(f"run.{field} must be a non-empty string")
    if not _is_non_neg_int(data.get("scenarioRevision")):
        failures.append("run.scenarioRevision must be an integer >= 0")
    completion = data.get("completion")
    if completion not in {"complete", "interrupted", "unknown"}:
        failures.append("run.completion must be 'complete', 'interrupted', or 'unknown'")
    verdict = data.get("verdict")
    if verdict not in {"go", "no-go", "inconclusive", "no-surface"}:
        failures.append("run.verdict must be 'go', 'no-go', 'inconclusive', or 'no-surface'")
    if not isinstance(data.get("reason"), str):
        failures.append("run.reason must be a string")

    evidence_list = data.get("evidence")
    evidence_ids: set[str] = set()
    if not isinstance(evidence_list, list):
        failures.append("run.evidence must be a list")
    else:
        project_root = project.resolve()
        for idx, item in enumerate(evidence_list):
            if not isinstance(item, dict):
                failures.append(f"run.evidence[{idx}] must be an object")
                continue
            ev_id = item.get("id")
            ev_path = item.get("path")
            if not _is_nonempty_str(ev_id):
                failures.append(f"run.evidence[{idx}].id must be a non-empty string")
            elif ev_id in evidence_ids:
                failures.append(f"duplicate evidence id in run: {ev_id}")
            else:
                evidence_ids.add(ev_id)
            if "description" not in item or not isinstance(item.get("description"), str):
                failures.append(f"run.evidence[{idx}].description must be a string")
            if not _is_nonempty_str(ev_path):
                failures.append(f"run.evidence[{idx}].path must be a non-empty string")
            else:
                resolved = resolve(ev_path, [project], allow_cwd=False)
                if resolved is None:
                    failures.append(f"run.evidence[{idx}] path does not exist inside project: {ev_path}")
                else:
                    try:
                        resolved.resolve().relative_to(project_root)
                    except ValueError:
                        failures.append(f"run.evidence[{idx}] path escapes project root: {ev_path}")
                        continue
                    ok, bad = check_artifacts([ev_path], [project], allow_cwd=False)
                    confirmed.extend(ok)
                    failures.extend(bad)

    observations = data.get("observations")
    if not isinstance(observations, list):
        failures.append("run.observations must be a list")
    else:
        req_obs_fields = (
            "scenario", "result", "live", "actual",
            "evidence", "standIns", "unproven", "attempted",
        )
        for idx, obs in enumerate(observations):
            if not isinstance(obs, dict):
                failures.append(f"run.observations[{idx}] must be an object")
                continue
            for field in req_obs_fields:
                if field not in obs:
                    failures.append(f"run.observations[{idx}] missing required field: {field}")
            if obs.get("result") not in {"pass", "fail", "untested"}:
                failures.append(f"run.observations[{idx}].result must be 'pass', 'fail', or 'untested'")
            if not isinstance(obs.get("live"), bool):
                failures.append(f"run.observations[{idx}].live must be a boolean")
            for list_field in ("standIns", "unproven", "attempted"):
                if list_field in obs and not isinstance(obs.get(list_field), list):
                    failures.append(f"run.observations[{idx}].{list_field} must be a list")
            obs_ev = obs.get("evidence")
            if not isinstance(obs_ev, list):
                failures.append(f"run.observations[{idx}].evidence must be a list")
            elif isinstance(evidence_list, list):
                for ev_ref in obs_ev:
                    if ev_ref not in evidence_ids:
                        failures.append(
                            f"run.observations[{idx}] references unknown evidence id: {ev_ref}"
                        )

        if verdict == "go":
            if completion != "complete":
                failures.append("anti-soft-pass: verdict 'go' requires completion == 'complete'")
            if not observations:
                failures.append("anti-soft-pass: verdict 'go' requires at least one observation")
            if any(isinstance(o, dict) and o.get("result") != "pass" for o in observations):
                failures.append("anti-soft-pass: verdict 'go' refused because an observation did not pass")

    if not failures:
        confirmed.append(f"validation run {data.get('id')} ({verdict})")
    return confirmed, failures


def _check_review_record(data: dict) -> tuple[list[str], list[str]]:
    confirmed: list[str] = []
    failures: list[str] = []
    if not _is_nonempty_str(data.get("head")):
        failures.append("review.head must be a non-empty string")
    if not _is_non_neg_int(data.get("revision")):
        failures.append("review.revision must be an integer >= 0")
    code = data.get("code")
    if code not in {"clear", "findings", "blocked"}:
        failures.append("review.code must be 'clear', 'findings', or 'blocked'")

    risk = data.get("risk")
    if not isinstance(risk, dict):
        failures.append("review.risk must be an object")
    else:
        if risk.get("level") not in {"low", "medium", "high"}:
            failures.append("review.risk.level must be 'low', 'medium', or 'high'")
        if not isinstance(risk.get("why"), str):
            failures.append("review.risk.why must be a string")

    findings = data.get("findings")
    if not isinstance(findings, list):
        failures.append("review.findings must be a list")
    else:
        has_blocking_severity = False
        for idx, finding in enumerate(findings):
            if not isinstance(finding, dict):
                failures.append(f"review.findings[{idx}] must be an object")
                continue
            for field in ("id", "severity", "text", "action"):
                if field not in finding:
                    failures.append(f"review.findings[{idx}] missing required field: {field}")
            sev = finding.get("severity")
            if sev not in {"error", "warning", "info"}:
                failures.append(f"review.findings[{idx}].severity must be 'error', 'warning', or 'info'")
            elif sev in {"error", "warning"}:
                has_blocking_severity = True
            if finding.get("action") not in {"auto-fix", "ask-user", "no-op"}:
                failures.append(f"review.findings[{idx}].action must be 'auto-fix', 'ask-user', or 'no-op'")
        if code == "clear" and has_blocking_severity:
            failures.append("review.code cannot be 'clear' when findings contain 'error' or 'warning'")

    if not failures:
        confirmed.append(f"validation review ({code})")
    return confirmed, failures


def check_validation_record(project: Path, validation_path: Path) -> tuple[list[str], list[str]]:
    """Validate a structured validation-shape JSON record (plan, run, or review)."""
    if not validation_path.exists():
        return [], [f"missing validation file: {validation_path}"]
    try:
        data = json.loads(validation_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return [], [f"invalid validation JSON {validation_path}: {exc}"]
    if not isinstance(data, dict):
        return [], [f"validation record must be a JSON object: {validation_path}"]

    kind = data.get("kind")
    if kind == "plan":
        return _check_plan_record(data)
    if kind == "run":
        return _check_run_record(project, data)
    if kind == "review":
        return _check_review_record(data)
    return [], [f"validation.kind must be 'plan', 'run', or 'review' (got {kind!r})"]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify a web/Three.js game report's cited evidence exists on disk."
    )
    parser.add_argument("project", help="game project directory")
    parser.add_argument("--manifest", help="version 1 JSON capture manifest, relative to the project or absolute")
    parser.add_argument(
        "--report",
        help="markdown report whose cited paths should be resolved "
        "(relative to the project directory unless absolute)",
    )
    parser.add_argument(
        "--validation",
        help="structured validation-shape JSON record (plan, run, or review)",
    )
    parser.add_argument(
        "--skip-inspector",
        action="store_true",
        help="do not require canvas inspector output (use for non-visual work)",
    )
    args = parser.parse_args()
    if args.manifest and args.skip_inspector:
        parser.error("--manifest requires inspector verification; do not combine with --skip-inspector")

    project = Path(args.project).expanduser().resolve()
    if not project.is_dir():
        print(f"Not a directory: {project}", file=sys.stderr)
        return 1

    confirmed: list[str] = []
    failures: list[str] = []

    if args.report:
        report_path = Path(args.report).expanduser()
        if not report_path.is_absolute():
            candidate = project / report_path
            report_path = candidate if candidate.exists() else report_path
        if not report_path.exists():
            print(f"Missing report file: {report_path}", file=sys.stderr)
            return 1

        try:
            text = report_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            print(f"Cannot read report {report_path}: {exc}", file=sys.stderr)
            return 1
        roots = [project, report_path.parent, Path.cwd()]

        cited = find_paths(text)
        if cited:
            ok, bad = check_artifacts(cited, roots)
            confirmed.extend(ok)
            failures.extend(bad)
        else:
            failures.append(
                f"{report_path.name} cites no artifact paths - a report with no "
                "screenshots, models, or audio files is not evidence"
            )

        if BUILD_CLAIM.search(text):
            ok, bad = check_build(project)
            confirmed.extend(ok)
            failures.extend(bad)

    if args.validation:
        validation_path = Path(args.validation).expanduser()
        if not validation_path.is_absolute():
            validation_path = project / validation_path
        ok, bad = check_validation_record(project, validation_path)
        confirmed.extend(ok)
        failures.extend(bad)

    if args.manifest:
        manifest_path = Path(args.manifest).expanduser()
        if not manifest_path.is_absolute():
            manifest_path = project / manifest_path
        ok, bad = check_manifest(project, manifest_path)
        confirmed.extend(ok)
        failures.extend(bad)
    elif not args.skip_inspector and not args.validation:
        print("Legacy mode checks existing files, not current-run coverage; use --manifest for capture verification.")
        ok, bad = check_inspector(project)
        confirmed.extend(ok)
        failures.extend(bad)

    for line in confirmed:
        print(f"  ok    {line}")
    for line in failures:
        print(f"  FAIL  {line}")

    print()
    if failures:
        print(f"Evidence check failed: {len(failures)} problem(s), {len(confirmed)} confirmed.")
        return 1
    print(f"Evidence check passed: {len(confirmed)} artifact(s) confirmed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
