"""Unit tests for scripts/check_evidence.py (current-run manifest & artifact verifier)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import check_evidence as evidence

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_evidence.py"


def _write_json(project: Path, rel_path: str, data) -> Path:
    target = project / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data), encoding="utf-8")
    return target


def _make_capture(project: Path, mode="desktop", state="active-play", run_id="run-123", **overrides) -> dict:
    stem = f"{mode}-{state or 'default'}"
    screenshot = project / f"artifacts/{stem}.png"
    screenshot.parent.mkdir(parents=True, exist_ok=True)
    screenshot.write_bytes(b"screenshot fixture" * 100)
    data = {
        "runId": run_id,
        "mode": mode,
        "state": state,
        "requestedState": state,
        "appliedState": state,
        "screenshotPath": str(screenshot),
        "result": {"ok": True},
        "consoleErrors": [],
        "pageErrors": [],
    }
    data.update(overrides)
    rel_report = f"artifacts/{stem}.json"
    _write_json(project, rel_report, data)
    return {"mode": mode, "state": state, "report": rel_report}


def _verify(project: Path, captures: list[dict], **overrides):
    manifest = {"version": 1, "runId": "run-123", "captures": captures}
    manifest.update(overrides)
    manifest_path = _write_json(project, "artifacts/evidence.json", manifest)
    return evidence.check_manifest(project, manifest_path)


def test_current_run_desktop_and_mobile(tmp_path: Path):
    ok, bad = _verify(tmp_path, [_make_capture(tmp_path), _make_capture(tmp_path, "mobile", "boss")])
    assert bad == []
    assert len(ok) == 2


def test_missing_declared_capture_fails(tmp_path: Path):
    captures = [_make_capture(tmp_path), {"mode": "mobile", "state": "boss", "report": "artifacts/missing.json"}]
    _, bad = _verify(tmp_path, captures)
    assert bad


def test_unrelated_old_reports_are_ignored(tmp_path: Path):
    _write_json(tmp_path, "artifacts/old.json", {"screenshotPath": "gone.png", "result": {"ok": False}})
    (tmp_path / "artifacts/broken.json").write_text("not json", encoding="utf-8")
    _, bad = _verify(tmp_path, [_make_capture(tmp_path)])
    assert bad == []


def test_stale_run_id_and_state_mismatches_fail(tmp_path: Path):
    assert _verify(tmp_path, [_make_capture(tmp_path, run_id="yesterday")])[1]
    assert _verify(tmp_path, [_make_capture(tmp_path, state="boss", appliedState="active-play")])[1]
    assert _verify(tmp_path, [_make_capture(tmp_path, requestedState="unknown")])[1]


def test_null_state_and_duplicate_checks(tmp_path: Path):
    assert _verify(tmp_path, [_make_capture(tmp_path, state=None)])[1] == []
    cap = _make_capture(tmp_path)
    assert _verify(tmp_path, [cap, cap])[1]
    assert _verify(tmp_path, [cap, {**cap, "mode": "mobile"}])[1]


def test_missing_or_stub_screenshot_and_errors_fail(tmp_path: Path):
    cap = _make_capture(tmp_path)
    shot = tmp_path / "artifacts/desktop-active-play.png"
    shot.unlink()
    assert _verify(tmp_path, [cap])[1]
    shot.write_bytes(b"")
    assert _verify(tmp_path, [cap])[1]

    for overrides in (
        {"consoleErrors": ["asset failed"]},
        {"pageErrors": ["boom"]},
        {"result": {"ok": False}},
        {"result": {"ok": "true"}},
    ):
        assert _verify(tmp_path, [_make_capture(tmp_path, **overrides)])[1]


def test_inline_commands_and_urls_ignored_in_report_paths():
    text = (
        "Run `python scripts/check_evidence.py . --manifest artifacts/evidence.json`. "
        "Remote: `https://example.com/model.glb`. "
        "Evidence: [Shot](<artifacts/pause (mobile).png>) and `assets/hero model.glb`."
    )
    assert evidence.find_paths(text) == ["artifacts/pause (mobile).png", "assets/hero model.glb"]


def test_manifest_cli_end_to_end(tmp_path: Path):
    _verify(tmp_path, [_make_capture(tmp_path)])
    _write_json(tmp_path, "old.json", {"screenshotPath": "gone.png", "result": {"ok": False}})
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), str(tmp_path), "--manifest", "artifacts/evidence.json"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_manifest_cannot_combine_skip_inspector(tmp_path: Path):
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), str(tmp_path), "--manifest", "missing.json", "--skip-inspector"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0


def _valid_plan() -> dict:
    return {
        "kind": "plan",
        "previousRevision": 0,
        "reason": "Initial scenario plan",
        "scenarios": [
            {
                "id": "sc-1",
                "source": "user-request",
                "importance": "required",
                "action": "Click play",
                "expected": "Game starts",
                "adverse": "Error toast",
                "environment": "desktop",
                "signal": "canvas active",
                "boundary": "UI only",
            }
        ],
    }


def _valid_run(project: Path) -> dict:
    shot = project / "artifacts/shot.png"
    shot.parent.mkdir(parents=True, exist_ok=True)
    shot.write_bytes(b"pngdata" * 200)
    return {
        "kind": "run",
        "id": "run-1",
        "head": "abc1234",
        "scenarioRevision": 1,
        "completion": "complete",
        "verdict": "go",
        "reason": "All scenarios passed",
        "observations": [
            {
                "scenario": "sc-1",
                "result": "pass",
                "live": True,
                "actual": "Game started",
                "evidence": ["ev-1"],
                "standIns": [],
                "unproven": [],
                "attempted": [],
            }
        ],
        "evidence": [
            {
                "id": "ev-1",
                "path": "artifacts/shot.png",
                "description": "Gameplay screenshot",
            }
        ],
    }


def _valid_review(code: str = "clear", findings: list | None = None) -> dict:
    return {
        "kind": "review",
        "head": "abc1234",
        "revision": 1,
        "code": code,
        "findings": findings if findings is not None else [],
        "risk": {"level": "low", "why": "Focused change"},
    }


def test_validation_valid_plan_run_review(tmp_path: Path):
    for name, payload in (
        ("plan.json", _valid_plan()),
        ("run.json", _valid_run(tmp_path)),
        ("review.json", _valid_review()),
    ):
        p = _write_json(tmp_path, f"artifacts/{name}", payload)
        ok, bad = evidence.check_validation_record(tmp_path, p)
        assert bad == [], f"{name} failed: {bad}"
        assert ok


def test_validation_missing_evidence_file_fails(tmp_path: Path):
    run_data = _valid_run(tmp_path)
    (tmp_path / "artifacts/shot.png").unlink()
    p = _write_json(tmp_path, "artifacts/run.json", run_data)
    _, bad = evidence.check_validation_record(tmp_path, p)
    assert any("does not exist" in msg for msg in bad)


def test_validation_dangling_observation_evidence_id_fails(tmp_path: Path):
    run_data = _valid_run(tmp_path)
    run_data["observations"][0]["evidence"] = ["ev-missing"]
    p = _write_json(tmp_path, "artifacts/run.json", run_data)
    _, bad = evidence.check_validation_record(tmp_path, p)
    assert any("unknown evidence id" in msg for msg in bad)


def test_validation_anti_soft_pass_rejects_go_on_fail_or_incomplete(tmp_path: Path):
    run_fail = _valid_run(tmp_path)
    run_fail["observations"][0]["result"] = "fail"
    p1 = _write_json(tmp_path, "artifacts/run-fail.json", run_fail)
    _, bad1 = evidence.check_validation_record(tmp_path, p1)
    assert any("anti-soft-pass" in msg for msg in bad1)

    run_inc = _valid_run(tmp_path)
    run_inc["completion"] = "interrupted"
    p2 = _write_json(tmp_path, "artifacts/run-inc.json", run_inc)
    _, bad2 = evidence.check_validation_record(tmp_path, p2)
    assert any("anti-soft-pass" in msg for msg in bad2)


def test_validation_review_info_only_clear_vs_warning_clear(tmp_path: Path):
    info_finding = {"id": "f-1", "severity": "info", "text": "Minor note", "action": "no-op"}
    p_ok = _write_json(tmp_path, "artifacts/rev-ok.json", _valid_review("clear", [info_finding]))
    _, bad_ok = evidence.check_validation_record(tmp_path, p_ok)
    assert bad_ok == []

    warn_finding = {"id": "f-2", "severity": "warning", "text": "Needs fix", "action": "auto-fix"}
    p_bad = _write_json(tmp_path, "artifacts/rev-bad.json", _valid_review("clear", [warn_finding]))
    _, bad_warn = evidence.check_validation_record(tmp_path, p_bad)
    assert any("cannot be 'clear'" in msg for msg in bad_warn)


def test_validation_cli_end_to_end(tmp_path: Path):
    _write_json(tmp_path, "artifacts/run.json", _valid_run(tmp_path))
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), str(tmp_path), "--validation", "artifacts/run.json"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
