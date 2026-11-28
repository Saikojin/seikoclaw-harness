"""Tests for Wave 2 upgrades: vendored vibe-motion sidecar CLI and game-cg-director validator."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
VIBE_CLI = REPO_ROOT / "scripts" / "vibe_motion.py"
CG_VALIDATOR = REPO_ROOT / ".agents" / "skills" / "game-cg-director" / "scripts" / "validate_output.py"


class TestVibeMotionSidecar:
    def test_list_examples(self):
        proc = subprocess.run(
            [sys.executable, str(VIBE_CLI), "--list-examples"],
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(proc.stdout)
        examples = data["examples"]
        assert "male02_landing" in examples
        assert "fox_crouch_tail_spring" in examples
        assert "synthetic_chain" in examples

    def test_generate_synthetic_chain_bvh_and_report(self, tmp_path):
        proc = subprocess.run(
            [
                sys.executable,
                str(VIBE_CLI),
                "--example",
                "synthetic_chain",
                "--out-dir",
                str(tmp_path),
                "--task-id",
                "chain_test",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        result = json.loads(proc.stdout)
        assert result["passed"] is True
        assert result["failures"] == []
        assert result["frames"] > 0
        assert (tmp_path / "chain_test.bvh").is_file()
        assert (tmp_path / "vibe_report.json").is_file()
        bvh_text = (tmp_path / "chain_test.bvh").read_text(encoding="utf-8")
        assert "HIERARCHY" in bvh_text and "MOTION" in bvh_text

    def test_generate_humanoid_landing(self, tmp_path):
        proc = subprocess.run(
            [
                sys.executable,
                str(VIBE_CLI),
                "--example",
                "male02_landing",
                "--out-dir",
                str(tmp_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        result = json.loads(proc.stdout)
        assert result["passed"] is True
        assert result["failures"] == []
        assert (tmp_path / "male02_landing.bvh").is_file()


class TestGameCgDirectorValidator:
    def test_veo_envelope_passes(self, tmp_path):
        envelope = {
            "task_id": "hero_ultimate_01",
            "mode": "first_frame_to_video",
            "model": "veo",
            "scene": "ultimate",
            "duration_sec": 6,
            "aspect_ratio": "16:9",
            "first_frame_path": "artifacts/cg_video/ref_images/hero_start.png",
            "prompt": (
                "Low-angle tracking shot pushes tightly toward the armored knight from the opening frame "
                "as azure runes ignite along the greatsword blade. The knight pivots smoothly, sweeps a bright "
                "crescent arc across the rain-slicked courtyard, and plants the blade into wet stone. "
                "Sharp metallic ring, thunder crack, and rising orchestral brass swell."
            ),
            "meta": {"skill": "game-cg-director", "defaults_applied": ["aspect_ratio:16:9"]},
        }
        p = tmp_path / "veo_ok.json"
        p.write_text(json.dumps(envelope), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(CG_VALIDATOR), str(p)], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stdout + proc.stderr

    def test_veo_duration_exceeding_limit_fails(self, tmp_path):
        envelope = {
            "task_id": "hero_ultimate_02",
            "mode": "text_to_video",
            "model": "veo",
            "scene": "opening",
            "duration_sec": 12,  # Exceeds Veo max_duration_sec=8
            "aspect_ratio": "16:9",
            "prompt": "Wide aerial glide over an ancient citadel bathed in golden dawn light with distant bells.",
            "meta": {"skill": "game-cg-director", "defaults_applied": []},
        }
        p = tmp_path / "veo_too_long.json"
        p.write_text(json.dumps(envelope), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(CG_VALIDATOR), str(p)], capture_output=True, text=True)
        assert proc.returncode == 1
        assert "exceeds veo maximum 8" in proc.stdout

    def test_h3_envelope_passes(self, tmp_path):
        envelope = {
            "task_id": "boss_cutscene_01",
            "mode": "text_to_video",
            "model": "h3",
            "scene": "cutscene",
            "duration_sec": 8,
            "aspect_ratio": "16:9",
            "prompt": (
                "integrated_multimodal_description: [Shot 1] Wide shot of an obsidian throne room as an iron sentinel "
                "(S1) steps forward and speaks in a gravelly tone <d>[English] None shall pass this threshold.</d> "
                "[Shot 2] At 00:04.200, Close-up on the sentinel slamming a halberd into the marble floor.\n"
                "overall_soundscape: Heavy armored footsteps echo across marble followed by a resonant metallic slam.\n"
                "non_diegetic_music: Deep cello ostinato swells steadily into a sharp brass cadence."
            ),
            "meta": {"skill": "game-cg-director", "defaults_applied": []},
        }
        p = tmp_path / "h3_ok.json"
        p.write_text(json.dumps(envelope), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(CG_VALIDATOR), str(p)], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stdout + proc.stderr
