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

    def test_cyclic_qa_detects_non_cyclic_clip_discontinuity(self, tmp_path):
        # male02_landing is a one-shot landing, not a closed loop -> --cyclic MUST flag loop_discontinuity
        proc = subprocess.run(
            [
                sys.executable,
                str(VIBE_CLI),
                "--example",
                "male02_landing",
                "--cyclic",
                "--out-dir",
                str(tmp_path),
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 1
        result = json.loads(proc.stdout)
        assert result["passed"] is False
        assert "loop_discontinuity" in result["failures"]

    def test_cyclic_qa_passes_and_trims_duplicate_loop_frame(self, tmp_path):
        # synthetic_chain is a clean periodic 1.0s @ 12fps loop (13 inclusive frames -> 12 discrete frames when trimmed)
        proc = subprocess.run(
            [
                sys.executable,
                str(VIBE_CLI),
                "--example",
                "synthetic_chain",
                "--cyclic",
                "--strict-qa",
                "--trim-loop-frame",
                "--out-dir",
                str(tmp_path / "out"),
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        result = json.loads(proc.stdout)
        assert result["passed"] is True
        assert result["failures"] == []
        assert result["frames"] == 12
        report = json.loads((tmp_path / "out" / "vibe_report.json").read_text(encoding="utf-8"))
        assert report["metrics"]["loop_duplicate_end_frame"] is True
        assert report["metrics"]["bvh_trimmed_loop_frame"] is True
        assert report["metrics"]["loop_end_to_start_max_degrees"] < 0.05

    def test_strict_qa_flags_joint_snapping(self, tmp_path):
        src = json.loads((REPO_ROOT / "sidecars" / "vibe-motion" / "examples" / "synthetic_chain.json").read_text(encoding="utf-8"))
        src["program"]["parts"]["support"] = {
            "category": "trunk",
            "joints": ["origin", "crown"],
            "operator": "rotation",
            "params": {
                "space": "parent",
                "weights": [0.0, 1.0],
                "pitch": {"initial": 0.0},
                "roll": {"initial": 0.0},
                "twist": {
                    "keys": [0.0, 0.48, 0.52, 1.0],
                    "values": [0.0, 0.0, 140.0, 140.0],
                    "interp": "step",
                },
            },
        }
        cfg_path = tmp_path / "snap_chain.json"
        cfg_path.write_text(json.dumps(src), encoding="utf-8")
        proc = subprocess.run(
            [
                sys.executable,
                str(VIBE_CLI),
                "--config",
                str(cfg_path),
                "--strict-qa",
                "--out-dir",
                str(tmp_path / "out"),
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 1, proc.stdout + proc.stderr
        result = json.loads(proc.stdout)
        assert result["passed"] is False
        assert "joint_snapping" in result["failures"]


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
