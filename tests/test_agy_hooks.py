import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = REPO_ROOT / ".agents"
HOOKS_JSON = AGENTS_DIR / "hooks.json"
HOOKS_DIR = AGENTS_DIR / "hooks"


def test_hooks_json_schema_compliance():
    assert HOOKS_JSON.exists(), ".agents/hooks.json must exist"
    data = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))

    # SessionStart flat array
    assert "openbrain-session-recall" in data
    ss_entry = data["openbrain-session-recall"]
    assert ss_entry.get("enabled") is True
    assert isinstance(ss_entry.get("SessionStart"), list)
    assert len(ss_entry["SessionStart"]) >= 1
    assert ss_entry["SessionStart"][0]["type"] == "command"
    assert ss_entry["SessionStart"][0]["command"] == "python ./hooks/session-start.py"
    assert (AGENTS_DIR / "hooks" / "session-start.py").exists()

    # Stop flat array
    assert "openbrain-stop-capture" in data
    stop_entry = data["openbrain-stop-capture"]
    assert stop_entry.get("enabled") is True
    assert isinstance(stop_entry.get("Stop"), list)
    assert len(stop_entry["Stop"]) >= 1
    assert stop_entry["Stop"][0]["type"] == "command"
    assert stop_entry["Stop"][0]["command"] == "python ./hooks/sync-history.py"
    assert (AGENTS_DIR / "hooks" / "sync-history.py").exists()

    # PreToolUse matcher wrapper
    assert "deny-dangerous-guard" in data
    ptu_entry = data["deny-dangerous-guard"]
    assert ptu_entry.get("enabled") is True
    assert isinstance(ptu_entry.get("PreToolUse"), list)
    assert len(ptu_entry["PreToolUse"]) >= 1
    wrapper = ptu_entry["PreToolUse"][0]
    assert wrapper.get("matcher") == "run_command"
    assert isinstance(wrapper.get("hooks"), list)
    assert wrapper["hooks"][0]["type"] == "command"
    assert wrapper["hooks"][0]["command"] == "python ./hooks/deny-dangerous.py"
    assert (AGENTS_DIR / "hooks" / "deny-dangerous.py").exists()


def test_deny_dangerous_blocks_rm_rf():
    script = HOOKS_DIR / "deny-dangerous.py"
    payload = {"toolCall": {"args": {"CommandLine": "rm -rf /"}}}
    proc = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=str(AGENTS_DIR),
    )
    assert proc.returncode == 0
    out = json.loads(proc.stdout.strip())
    assert out.get("decision") == "deny"
    assert "reason" in out


def test_deny_dangerous_allows_safe_command():
    script = HOOKS_DIR / "deny-dangerous.py"
    payload = {"toolCall": {"args": {"CommandLine": "pytest -q"}}}
    proc = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=str(AGENTS_DIR),
    )
    assert proc.returncode == 0
    out = json.loads(proc.stdout.strip())
    assert out.get("decision") == "allow"


@pytest.mark.parametrize(
    "cmd",
    [
        "git clean -fdx",
        "git branch -D x",
        "gh pr merge 1",
        'psql -c "DROP TABLE users;"',
        "terraform destroy",
        "npm publish",
    ],
)
def test_deny_dangerous_blocks_one_way_doors(cmd):
    script = HOOKS_DIR / "deny-dangerous.py"
    payload = {"toolCall": {"args": {"CommandLine": cmd}}}
    proc = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=str(AGENTS_DIR),
    )
    assert proc.returncode == 0
    out = json.loads(proc.stdout.strip())
    assert out.get("decision") == "deny"
    assert "reason" in out


@pytest.mark.parametrize(
    "cmd",
    [
        "git clean -n",
        "git branch -d merged",
    ],
)
def test_deny_dangerous_allows_benign_git_commands(cmd):
    script = HOOKS_DIR / "deny-dangerous.py"
    payload = {"toolCall": {"args": {"CommandLine": cmd}}}
    proc = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=str(AGENTS_DIR),
    )
    assert proc.returncode == 0
    out = json.loads(proc.stdout.strip())
    assert out.get("decision") == "allow"


def test_session_start_returns_valid_inject_steps():
    script = HOOKS_DIR / "session-start.py"
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "openbrain.db")
        env = os.environ.copy()
        env["OPENBRAIN_DB_PATH"] = db_path
        payload = {"cwd": str(REPO_ROOT), "workspacePaths": [str(REPO_ROOT)]}
        proc = subprocess.run(
            [sys.executable, str(script)],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            cwd=str(AGENTS_DIR),
            env=env,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout.strip())
        assert "injectSteps" in out
        assert isinstance(out["injectSteps"], list)
        assert len(out["injectSteps"]) >= 1
        msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
        assert isinstance(msg, str) and len(msg) > 0


def test_session_start_recalls_saved_mistakes_and_preferences(tmp_path):
    """Regression test: session-start.py must surface saved mistakes and standing owner preferences."""
    sys.path.insert(0, str(REPO_ROOT))
    from openbrain.memory_engine import MemoryEngine

    script = HOOKS_DIR / "session-start.py"
    db_path = str(tmp_path / "openbrain.db")
    chroma_path = str(tmp_path / "chroma_db")
    engine = MemoryEngine(db_path=db_path, chroma_path=chroma_path)
    engine.save_mistake(
        task_id="sc-recall-1",
        error_trace="TypeError: unexpected keyword argument limit",
        context="SeikoClaw-Harness session start recall",
        hypothesis="Match get_mistakes signature and query SQLite tags directly",
    )
    engine.save_preference(
        scope="SeikoClaw-Harness",
        pref_key="no-backfills",
        rule_text="Avoid table backfills in database latency fixes",
        rationale="Owner prefers non-blocking schema changes",
    )

    env = os.environ.copy()
    env["OPENBRAIN_DB_PATH"] = db_path
    payload = {"cwd": str(REPO_ROOT), "workspacePaths": [str(REPO_ROOT)]}
    proc = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=str(AGENTS_DIR),
        env=env,
    )
    assert proc.returncode == 0
    out = json.loads(proc.stdout.strip())
    msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "## Recent OpenBrain Mistakes / Gotchas" in msg
    assert "SeikoClaw-Harness session start recall" in msg
    assert "## Standing Owner Preferences" in msg
    assert "Avoid table backfills in database latency fixes" in msg


def test_sync_history_agy_stop_writes_memory():
    script = HOOKS_DIR / "sync-history.py"
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "openbrain.db")
        transcript_path = os.path.join(tmpdir, "transcript.jsonl")
        steps = [
            {
                "step_index": 1,
                "type": "USER_INPUT",
                "source": "USER_EXPLICIT",
                "created_at": "2026-12-05T10:00:00Z",
                "content": "Fix the AGY hooks schema",
            },
            {
                "step_index": 2,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-05T10:00:05Z",
                "content": "Updated .agents/hooks.json and verified.",
            },
        ]
        with open(transcript_path, "w", encoding="utf-8") as f:
            for s in steps:
                f.write(json.dumps(s) + "\n")

        env = os.environ.copy()
        env["OPENBRAIN_DB_PATH"] = db_path
        env["SEIKOCLAW_DISABLE_AUTO_REFLECT"] = "1"

        payload = {
            "hookEventName": "Stop",
            "conversationId": "conv-agy-test-1234",
            "transcriptPath": transcript_path,
            "fullyIdle": True,
            "cwd": str(REPO_ROOT),
        }
        proc = subprocess.run(
            [sys.executable, str(script)],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            cwd=str(AGENTS_DIR),
            env=env,
        )
        assert proc.returncode == 0
        assert json.loads(proc.stdout.strip()) == {}

        assert os.path.exists(db_path), "OPENBRAIN_DB_PATH should be created"
        conn = sqlite3.connect(db_path)
        try:
            rows = conn.execute("SELECT tags FROM memories").fetchall()
        finally:
            conn.close()
        assert len(rows) >= 1
        assert any("runtime:agy" in (r[0] or "") for r in rows)


def test_sync_history_skips_when_not_fully_idle():
    script = HOOKS_DIR / "sync-history.py"
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "openbrain.db")
        env = os.environ.copy()
        env["OPENBRAIN_DB_PATH"] = db_path
        env["SEIKOCLAW_DISABLE_AUTO_REFLECT"] = "1"

        payload = {
            "hookEventName": "Stop",
            "conversationId": "conv-agy-idle-false",
            "fullyIdle": False,
        }
        proc = subprocess.run(
            [sys.executable, str(script)],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            cwd=str(AGENTS_DIR),
            env=env,
        )
        assert proc.returncode == 0
        assert json.loads(proc.stdout.strip()) == {}
        assert not os.path.exists(db_path)
