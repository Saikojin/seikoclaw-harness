"""
test_asset_pipeline_upgrades.py - Behavioral tests for all 6 asset-generation upgrades:
1. scripts/optimize_gltf_assets.py (glTF inspection, compression CLI planning, MB budget gate)
2. scripts/prep_audio_assets.py (real ffmpeg silence trim, LUFS norm, mono downmix, duration gate)
3. scripts/validate_blender_asset.py --check-pbr-variation (anti-plastic PBR flatness check)
4. Upgraded templates & skill references (NavMesh bot + stuck-spot capture, IK/Spring Bones,
   WebGPU/TSL + Lookdev 13-14, Runtime Destruction + NavMesh, Blender SDF/PBR/Decimate, Studio Fan-Out)
"""

import json
import math
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path

import pytest

from scripts.optimize_gltf_assets import (
    build_compression_command,
    inspect_glb_summary,
    optimize_assets,
)
from scripts.prep_audio_assets import (
    build_ffmpeg_filter_chain,
    prep_audio_batch,
)
from scripts.validate_blender_asset import validate_glb_file

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_glb(manifest: dict, bin_payload: bytes = b"") -> bytes:
    json_str = json.dumps(manifest)
    json_pad = (4 - (len(json_str) % 4)) % 4
    json_bytes = json_str.encode("utf-8") + (b" " * json_pad)

    bin_pad = (4 - (len(bin_payload) % 4)) % 4
    bin_bytes = bin_payload + (b"\x00" * bin_pad)

    chunk0 = struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    chunk1 = (
        struct.pack("<II", len(bin_bytes), 0x004E4942) + bin_bytes if bin_bytes else b""
    )
    total_len = 12 + len(chunk0) + len(chunk1)
    header = struct.pack("<4sII", b"glTF", 2, total_len)
    return header + chunk0 + chunk1


def _write_padded_stereo_wav(
    path: Path,
    lead_silence_sec: float = 0.4,
    tone_sec: float = 0.4,
    trail_silence_sec: float = 0.4,
    sample_rate: int = 44100,
) -> None:
    """Write a real 16-bit stereo PCM WAV with leading/trailing silence around a 440Hz tone."""
    n_lead = int(lead_silence_sec * sample_rate)
    n_tone = int(tone_sec * sample_rate)
    n_trail = int(trail_silence_sec * sample_rate)
    frames = bytearray()
    for _ in range(n_lead):
        frames.extend(struct.pack("<hh", 0, 0))
    for i in range(n_tone):
        val = int(16000 * math.sin(2.0 * math.pi * 440.0 * i / sample_rate))
        frames.extend(struct.pack("<hh", val, val))
    for _ in range(n_trail):
        frames.extend(struct.pack("<hh", 0, 0))

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


class TestOptimizeGltfAssets:
    def test_inspect_detects_extensions_and_compression_flags(self, tmp_path):
        raw_path = tmp_path / "raw_knight.glb"
        comp_path = tmp_path / "opt_knight.glb"
        raw_path.write_bytes(
            _make_glb({"asset": {"version": "2.0"}, "meshes": [{}], "images": [{}]})
        )
        comp_path.write_bytes(
            _make_glb(
                {
                    "asset": {"version": "2.0"},
                    "extensionsUsed": ["EXT_meshopt_compression", "KHR_texture_basisu"],
                    "meshes": [{}],
                    "images": [{}],
                }
            )
        )

        raw_info = inspect_glb_summary(raw_path)
        comp_info = inspect_glb_summary(comp_path)
        assert raw_info["has_mesh_compression"] is False
        assert raw_info["has_ktx2_textures"] is False
        assert comp_info["has_mesh_compression"] is True
        assert comp_info["has_ktx2_textures"] is True

    def test_build_compression_commands_for_gltf_transform_and_gltfpack(self, tmp_path):
        src = tmp_path / "hero.glb"
        dst = tmp_path / "out" / "hero.glb"
        cmd_gt = build_compression_command(
            "gltf-transform", ["gltf-transform"], src, dst, mesh_codec="meshopt", texture_codec="ktx2", max_texture_size=1024
        )
        assert cmd_gt[:2] == ["gltf-transform", "optimize"]
        assert "--compress" in cmd_gt and "meshopt" in cmd_gt
        assert "--texture-compress" in cmd_gt and "ktx2" in cmd_gt

        cmd_gp = build_compression_command(
            "gltfpack", ["gltfpack"], src, dst, mesh_codec="meshopt", texture_codec="ktx2", simplify_ratio=0.5
        )
        assert "-cc" in cmd_gp and "-tc" in cmd_gp and "-si" in cmd_gp

    def test_dry_run_and_budget_gate_cli(self, tmp_path):
        # Create a ~200 KB GLB so we can verify both PASS (>0.2 MB budget) and FAIL (<0.1 MB budget)
        glb = tmp_path / "big_prop.glb"
        glb.write_bytes(
            _make_glb({"asset": {"version": "2.0"}, "meshes": [{}]}, bin_payload=b"\x01" * (200 * 1024))
        )

        ok_report = optimize_assets(tmp_path, budget_mb=1.0, dry_run=True)
        assert ok_report["passed"] is True
        assert ok_report["budget_exceeded"] is False
        assert ok_report["file_count"] == 1

        proc_fail = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "optimize_gltf_assets.py"),
                str(tmp_path),
                "--dry-run",
                "--budget-mb",
                "0.05",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_fail.returncode == 1
        data = json.loads(proc_fail.stdout)
        assert data["passed"] is False
        assert data["budget_exceeded"] is True


class TestPrepAudioAssets:
    def test_filter_chain_loop_vs_oneshot(self):
        oneshot = build_ffmpeg_filter_chain(trim_silence=True, target_lufs=-18.0, is_loop=False)
        assert "silenceremove" in oneshot
        assert "loudnorm=I=-18.0:TP=-1.0" in oneshot
        assert "afade" in oneshot

        loop = build_ffmpeg_filter_chain(trim_silence=True, target_lufs=-24.0, is_loop=True)
        assert "silenceremove" not in loop
        assert "afade" not in loop
        assert "loudnorm=I=-24.0:TP=-1.0" in loop

    @pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
    def test_real_ffmpeg_trims_silence_downmixes_mono_and_enforces_duration(self, tmp_path):
        raw_dir = tmp_path / "raw"
        out_dir = tmp_path / "out"
        raw_dir.mkdir()
        wav_path = raw_dir / "footstep_01.wav"
        # 0.4s silence + 0.4s tone + 0.4s silence = 1.2s stereo
        _write_padded_stereo_wav(wav_path, lead_silence_sec=0.4, tone_sec=0.4, trail_silence_sec=0.4)

        report = prep_audio_batch(
            input_path=raw_dir,
            output_dir=out_dir,
            output_format="ogg",
            mono=True,
            trim_silence=True,
            target_lufs=-18.0,
            max_duration_sec=0.75,
        )
        assert report["passed"] is True, f"ffmpeg prep failed: {report}"
        entry = report["files"][0]
        assert Path(entry["output"]).exists()
        assert entry["before"]["duration_sec"] == pytest.approx(1.2, abs=0.05)
        # Leading + trailing silence (~0.8s total) must be stripped leaving ~0.4s clip
        assert entry["after"]["duration_sec"] < 0.65
        assert entry["after"]["channels"] == 1

        # Verify max_duration_sec fails cleanly when budget is violated
        tight_report = prep_audio_batch(
            input_path=raw_dir,
            output_dir=tmp_path / "out_tight",
            output_format="wav",
            mono=True,
            trim_silence=True,
            max_duration_sec=0.1,
        )
        assert tight_report["passed"] is False
        assert any("exceeds max" in f for f in tight_report["failures"])

        # Verify --loop preserves original 1.2s boundary without silence trimming
        loop_report = prep_audio_batch(
            input_path=raw_dir,
            output_dir=tmp_path / "out_loop",
            output_format="wav",
            is_loop=True,
        )
        assert loop_report["passed"] is True
        assert loop_report["files"][0]["after"]["duration_sec"] == pytest.approx(1.2, abs=0.05)


class TestAntiPlasticPBRCheck:
    def test_flags_flat_scalar_material_and_passes_textured_or_emissive(self, tmp_path):
        flat_glb = tmp_path / "flat_plastic.glb"
        flat_glb.write_bytes(
            _make_glb(
                {
                    "asset": {"version": "2.0"},
                    "meshes": [{"primitives": [{"indices": 0}]}],
                    "accessors": [{"count": 12, "type": "SCALAR"}],
                    "materials": [
                        {
                            "name": "MAT_PlasticArmor",
                            "pbrMetallicRoughness": {
                                "baseColorFactor": [0.5, 0.5, 0.5, 1.0],
                                "roughnessFactor": 0.4,
                            },
                        }
                    ],
                }
            )
        )
        rep_flat = validate_glb_file(str(flat_glb), check_pbr_variation=True)
        assert rep_flat.passed is True  # Warning, not hard error
        assert rep_flat.metrics["flat_pbr_materials"] == 1
        assert any("flat scalar PBR" in w for w in rep_flat.warnings)

        textured_glb = tmp_path / "weathered_metal.glb"
        textured_glb.write_bytes(
            _make_glb(
                {
                    "asset": {"version": "2.0"},
                    "meshes": [{"primitives": [{"indices": 0}]}],
                    "accessors": [{"count": 12, "type": "SCALAR"}],
                    "materials": [
                        {
                            "name": "MAT_WeatheredArmor",
                            "pbrMetallicRoughness": {
                                "metallicRoughnessTexture": {"index": 0},
                            },
                            "normalTexture": {"index": 1},
                        },
                        {
                            "name": "MAT_NeonBeacon",
                            "emissiveFactor": [1.0, 0.4, 0.1],
                        },
                    ],
                }
            )
        )
        rep_tex = validate_glb_file(str(textured_glb), check_pbr_variation=True)
        assert rep_tex.passed is True
        assert rep_tex.metrics["flat_pbr_materials"] == 0
        assert len(rep_tex.warnings) == 0


class TestSkillAndTemplateWiring:
    def test_all_six_upgrade_artifacts_exist_and_contain_key_contracts(self):
        checks = {
            REPO_ROOT / "templates/bot-playtest.template.ts": [
                "getNavPath",
                "stuckSpots",
                "p95FrameTimeMs",
                "nearestObstacle",
            ],
            REPO_ROOT / ".agents/skill-packs/gamedev/gamedev-threejs-gameplay/assets/threejs-vite-game/tests/bot-playtest.template.ts": [
                "getNavPath",
                "stuckSpots",
                "p95FrameTimeMs",
            ],
            REPO_ROOT / ".agents/skill-packs/gamedev/gamedev-audio-design/references/spatial-audio-and-occlusion.md": [
                "prep_audio_assets.py",
                "PannerNode",
                "BiquadFilterNode",
                "AudioReverbZone",
            ],
            REPO_ROOT / ".agents/skill-packs/blender/bld-rigging/references/runtime-ik-and-spring-bones.md": [
                "rigify_generate",
                "TwoBoneIKConstraint",
                "SpringBoneSimulator3D",
                "stepSpringChain",
            ],
            REPO_ROOT / ".agents/skill-packs/gamedev/gamedev-threejs-graphics/references/shader-cookbook.md": [
                "WebGPU + TSL",
                "MeshStandardNodeMaterial",
                "GTAONode",
                "Contact Shadows",
            ],
            REPO_ROOT / ".agents/skill-packs/blender/bld-physics-sim/references/destruction-pipeline.md": [
                "applyDestruction",
                "GeometryCollection",
                "bake_navigation_mesh",
                "UpdateNavMesh",
            ],
            REPO_ROOT / ".agents/skills/blender-developer/references/bpy_recipes.md": [
                "build_sdf_organic_rock",
                "create_weathered_pbr_material",
                "decimate_and_bake_static_prop",
            ],
            REPO_ROOT / ".agents/skills/game-forge/SKILL.md": [
                "Studio Fan-Out",
                "assets/characters/",
                "optimize_gltf_assets.py",
            ],
        }
        for path, markers in checks.items():
            assert path.exists(), f"Missing upgraded file: {path}"
            text = path.read_text(encoding="utf-8")
            for m in markers:
                assert m in text, f"Expected marker '{m}' in {path}"
