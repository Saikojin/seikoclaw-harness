import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from unittest.mock import patch

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from seikoclaw import SeikoClaw


def _run_cli(args, env):
    return subprocess.run(
        [sys.executable, os.path.join(REPO_ROOT, "seikoclaw.py"), *args],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )


def test_capture_summary_with_evolve_marker():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = os.path.join(tmpdir, "openbrain.db")
        env = os.environ.copy()
        env["OPENBRAIN_DB_PATH"] = db_path

        res = _run_cli(
            [
                "capture",
                "--runtime",
                "codex",
                "--summary",
                "Fixed race condition [SEIKOCLAW:EVOLVE skill=tdd]",
                "--json",
            ],
            env=env,
        )
        data = json.loads(res.stdout)
        assert data["runtime"] == "codex"
        assert data["should_reflect"] is True
        assert data["reflection_skill"] == "tdd"
        assert data["memories_saved"] == 1

        conn = sqlite3.connect(db_path)
        rows = conn.execute("SELECT content, source, tags FROM memories").fetchall()
        conn.close()
        assert len(rows) == 1
        assert "Fixed race condition" in rows[0][0]
        assert rows[0][1] == "capture:codex"
        assert "runtime:codex" in rows[0][2]


def test_capture_decisions_show_me_your_work_tsv():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = os.path.join(tmpdir, "openbrain.db")
        tsv_path = os.path.join(tmpdir, "decisions.tsv")
        with open(tsv_path, "w", encoding="utf-8") as f:
            f.write("ts\tphase\tdecision\twhy\tevidence\tresult\n")
            f.write("2026-12-05T10:00:00Z\timpl\tUse SQLite WAL\tPrevent lock contention\tbench.py\tpassed\n")

        env = os.environ.copy()
        env["OPENBRAIN_DB_PATH"] = db_path

        res = _run_cli(
            ["capture", "--runtime", "cli", "--decisions", tsv_path, "--json"],
            env=env,
        )
        data = json.loads(res.stdout)
        assert data["decisions_ingested"] == 1
        assert data["memories_saved"] == 1

        conn = sqlite3.connect(db_path)
        rows = conn.execute("SELECT content, tags FROM memories").fetchall()
        conn.close()
        assert len(rows) == 1
        assert "Use SQLite WAL" in rows[0][0]
        assert "runtime:cli" in rows[0][1]


def test_capture_transcript_dry_run_does_not_mutate_db():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = os.path.join(tmpdir, "openbrain.db")
        transcript_path = os.path.join(tmpdir, "transcript.jsonl")
        with open(transcript_path, "w", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "step": 1,
                        "timestamp": "2026-12-05T10:00:00Z",
                        "user_request": "Please check [SEIKOCLAW:LEARN skill=tdd]",
                        "model_response": "Checked and verified.",
                    }
                )
                + "\n"
            )

        env = os.environ.copy()
        env["OPENBRAIN_DB_PATH"] = db_path

        res = _run_cli(
            ["capture", "--runtime", "agy", "--transcript", transcript_path, "--dry-run", "--json"],
            env=env,
        )
        data = json.loads(res.stdout)
        assert data["dry_run"] is True
        assert data["runtime"] == "agy"

        if os.path.exists(db_path):
            conn = sqlite3.connect(db_path)
            rows = conn.execute("SELECT COUNT(*) FROM memories").fetchone()
            conn.close()
            assert rows[0] == 0


def test_reflect_on_trajectory_neural_and_heuristic():
    class MockNeuralLLM:
        name = "mock-neural"
        is_neural = True
        is_heuristic = False

        def generate(self, prompt, max_tokens=1024):
            return (
                "---\n"
                "name: test-temp-skill\n"
                "description: Temporary skill for reflection unit test.\n"
                "---\n\n"
                "# Test Temp Skill\n\n"
                "## Instructions\n"
                "1. Always verify with pytest.\n\n"
                "## Boundaries\n"
                "Never skip verification.\n"
            )

    class MockHeuristicLLM:
        name = "heuristic"
        is_neural = False
        is_heuristic = True

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = os.path.join(tmpdir, "openbrain.db")
        cleanup_file = os.path.join(tmpdir, "trajectory.txt")
        with open(cleanup_file, "w", encoding="utf-8") as f:
            f.write("Solved bug by adding lock.")

        old_db_env = os.environ.get("OPENBRAIN_DB_PATH")
        os.environ["OPENBRAIN_DB_PATH"] = db_path
        candidate_dir = os.path.join(REPO_ROOT, ".agents", "skills", ".candidates", "test-temp-skill")
        try:
            claw = SeikoClaw()

            # 1. Neural LLM stages candidate and deletes cleanup_path
            with patch("seikoclaw.get_llm_provider", return_value=MockNeuralLLM()):
                staged = claw.reflect_on_trajectory(
                    trajectory_text="Solved bug by adding lock.",
                    source_label="unit-test",
                    runtime="codex",
                    cleanup_path=cleanup_file,
                )
            assert staged == "test-temp-skill"
            assert os.path.exists(os.path.join(candidate_dir, "SKILL.md"))
            assert not os.path.exists(cleanup_file)

            # 2. Heuristic LLM logs pending reflection memory cleanly
            with patch("seikoclaw.get_llm_provider", return_value=MockHeuristicLLM()):
                res = claw.reflect_on_trajectory(
                    trajectory_text="Another trajectory.",
                    source_label="unit-test-heuristic",
                    runtime="cli",
                )
            assert res is None
            conn = sqlite3.connect(db_path)
            rows = conn.execute(
                "SELECT source, tags FROM memories WHERE source = 'SkillReflectionPending'"
            ).fetchall()
            conn.close()
            assert len(rows) == 1
            assert "runtime:cli" in rows[0][1]
        finally:
            if os.path.exists(candidate_dir):
                shutil.rmtree(candidate_dir, ignore_errors=True)
            if old_db_env is None:
                os.environ.pop("OPENBRAIN_DB_PATH", None)
            else:
                os.environ["OPENBRAIN_DB_PATH"] = old_db_env
