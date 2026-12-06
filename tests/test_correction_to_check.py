import ast
import json
import subprocess
import sys
from pathlib import Path

from openbrain.history_sync import ConversationHistorySyncer, detect_user_corrections, extract_reflection_markers


SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "promote_correction_check.py"


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_promote_guard_blocks_bad_self_test_and_is_idempotent(tmp_path: Path) -> None:
    patterns_file = tmp_path / "dangerous-patterns.txt"

    # Bad regex
    bad_regex = _run_cli(
        "--kind", "guard",
        "--pattern", "[unclosed",
        "--reason", "broken",
        "--must-block", "rm -rf /",
        "--patterns-file", str(patterns_file),
        "--json",
    )
    assert bad_regex.returncode == 1
    assert not patterns_file.exists()

    # Fails must-block
    miss_block = _run_cli(
        "--kind", "guard",
        "--pattern", r"git\s+push\s+--force",
        "--reason", "no force push",
        "--must-block", "rm -rf /",
        "--patterns-file", str(patterns_file),
        "--json",
    )
    assert miss_block.returncode == 1
    assert not patterns_file.exists()

    # Matches must-allow
    hit_allow = _run_cli(
        "--kind", "guard",
        "--pattern", r"git\s+push",
        "--reason", "no push",
        "--must-block", "git push --force",
        "--must-allow", "git push origin main",
        "--patterns-file", str(patterns_file),
        "--json",
    )
    assert hit_allow.returncode == 1
    assert not patterns_file.exists()

    # Valid pattern
    ok = _run_cli(
        "--kind", "guard",
        "--pattern", r"git[[:space:]]+push[[:space:]]+--force",
        "--reason", "Block force push",
        "--must-block", "git push --force origin main",
        "--must-allow", "git push origin main",
        "--patterns-file", str(patterns_file),
        "--json",
    )
    assert ok.returncode == 0
    payload = json.loads(ok.stdout)
    assert payload["ok"] is True
    assert payload["status"] == "added"
    assert patterns_file.exists()

    # Idempotent second run
    second = _run_cli(
        "--kind", "guard",
        "--pattern", r"git[[:space:]]+push[[:space:]]+--force",
        "--reason", "Block force push",
        "--must-block", "git push --force origin main",
        "--must-allow", "git push origin main",
        "--patterns-file", str(patterns_file),
        "--json",
    )
    assert second.returncode == 0
    payload2 = json.loads(second.stdout)
    assert payload2["ok"] is True
    assert payload2["status"] == "already_present"


def test_promote_pytest_generates_valid_file_and_respects_force(tmp_path: Path) -> None:
    res = _run_cli(
        "--kind", "pytest",
        "--slug", "parse-empty-input",
        "--correction", "Handle empty input without crashing",
        "--out-dir", str(tmp_path),
        "--trigger", "parse('')",
        "--invariant", "returns []",
        "--json",
    )
    assert res.returncode == 0
    payload = json.loads(res.stdout)
    assert payload["ok"] is True
    assert payload["status"] == "created"

    generated = Path(payload["path"])
    assert generated.exists()
    source = generated.read_text(encoding="utf-8")
    ast.parse(source)
    assert "def test_regression_parse_empty_input" in source

    # Second run without --force does not overwrite
    generated.write_text("# custom sentinel\n", encoding="utf-8")
    res2 = _run_cli(
        "--kind", "pytest",
        "--slug", "parse-empty-input",
        "--correction", "Handle empty input without crashing",
        "--out-dir", str(tmp_path),
        "--json",
    )
    assert res2.returncode == 0
    assert json.loads(res2.stdout)["status"] == "already_exists"
    assert generated.read_text(encoding="utf-8") == "# custom sentinel\n"

    # With --force overwrites
    res3 = _run_cli(
        "--kind", "pytest",
        "--slug", "parse-empty-input",
        "--correction", "Handle empty input without crashing",
        "--out-dir", str(tmp_path),
        "--force",
        "--json",
    )
    assert res3.returncode == 0
    assert json.loads(res3.stdout)["status"] == "created"
    assert "def test_regression_parse_empty_input" in generated.read_text(encoding="utf-8")


def test_promote_classify_distinguishes_mechanical_and_judgment() -> None:
    guard_res = _run_cli(
        "--kind", "classify",
        "--correction", "Never run git push --force in this repo",
        "--json",
    )
    assert guard_res.returncode == 0
    guard_data = json.loads(guard_res.stdout)
    assert guard_data["classification"] == "mechanical"
    assert guard_data["target"] == "guard-hook"

    pytest_res = _run_cli(
        "--kind", "classify",
        "--correction", "Add a regression test when parse returns None",
        "--json",
    )
    assert pytest_res.returncode == 0
    pytest_data = json.loads(pytest_res.stdout)
    assert pytest_data["classification"] == "mechanical"
    assert pytest_data["target"] == "pytest-regression"

    judgment_res = _run_cli(
        "--kind", "classify",
        "--correction", "Keep the prose tone concise and direct",
        "--json",
    )
    assert judgment_res.returncode == 0
    judgment_data = json.loads(judgment_res.stdout)
    assert judgment_data["classification"] == "judgment"
    assert judgment_data["target"] == "standards-doc"


def test_history_sync_detects_user_correction_and_check_marker(tmp_path: Path) -> None:
    assert extract_reflection_markers("[SEIKOCLAW:CHECK]") == [{"kind": "check", "skill": ""}]
    assert detect_user_corrections([{"user_request": "Never run rm -rf on tmp", "reflection_markers": []}]) is True
    assert detect_user_corrections([{"user_request": "Please list the files", "reflection_markers": []}]) is False

    # Normal transcript -> correction_detected=False
    normal_log = tmp_path / "normal.jsonl"
    normal_log.write_text(
        json.dumps({"type": "user", "message": {"content": "Please list the files in src"}}) + "\n"
        + json.dumps({"type": "assistant", "message": {"content": "Here are the files."}}) + "\n",
        encoding="utf-8",
    )
    syncer = ConversationHistorySyncer()
    normal_res = syncer.sync_transcript(str(normal_log), dry_run=True)
    assert normal_res["correction_detected"] is False
    assert normal_res["correction_check_recommended"] is False

    # Correction transcript -> correction_detected=True, correction_check_recommended=True, should_reflect=True
    corr_log = tmp_path / "correction.jsonl"
    corr_log.write_text(
        json.dumps({"type": "user", "message": {"content": "Never run git push --force again"}}) + "\n"
        + json.dumps({"type": "assistant", "message": {"content": "Understood."}}) + "\n",
        encoding="utf-8",
    )
    corr_res = syncer.sync_transcript(str(corr_log), dry_run=True)
    assert corr_res["correction_detected"] is True
    assert corr_res["correction_check_recommended"] is True
    assert corr_res["should_reflect"] is True

    # Explicit [SEIKOCLAW:CHECK] marker -> correction_detected=True, should_reflect=True
    marker_log = tmp_path / "marker.jsonl"
    marker_log.write_text(
        json.dumps({"type": "user", "message": {"content": "Remember this [SEIKOCLAW:CHECK]"}}) + "\n"
        + json.dumps({"type": "assistant", "message": {"content": "Noted."}}) + "\n",
        encoding="utf-8",
    )
    marker_res = syncer.sync_transcript(str(marker_log), dry_run=True)
    assert marker_res["correction_detected"] is True
    assert marker_res["correction_check_recommended"] is True
    assert marker_res["should_reflect"] is True
