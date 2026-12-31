"""
test_procedural_foliage.py - Behavioral tests for procedural plant generation,
foliage-aware Blender/GLB validation, and Blender + Unreal foliage skill wiring.
"""

import json
import math
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / ".agents" / "skills" / "blender-developer" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import procedural_foliage as pf
from scripts.eval_skill_routing import (
    check_catalog_budget,
    detect_collisions,
    load_all_skills,
    validate_skill_links,
)
from scripts.validate_blender_asset import validate_glb_file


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


class TestWeberPennProceduralFoliage:
    def test_all_species_presets_generate_deterministic_skeletons(self):
        species_list = pf.list_species()
        assert len(species_list) >= 10
        for expected in (
            "broadleaf_oak",
            "conifer_fir",
            "silver_birch",
            "weeping_willow",
            "tropical_palm",
            "bamboo_clump",
            "stylized_hero_tree",
            "woodland_shrub",
            "forest_fern",
            "meadow_grass_clump",
        ):
            assert expected in species_list

        for species_id in species_list:
            skel_a = pf.generate_plant_skeleton(species_id, seed=42)
            skel_b = pf.generate_plant_skeleton(species_id, seed=42)
            skel_c = pf.generate_plant_skeleton(species_id, seed=99)

            assert skel_a.actual_height_m > 0.1
            assert len(skel_a.branches) >= 1
            assert len(skel_a.leaf_anchors) >= 1
            # Deterministic reproducibility for same seed
            assert skel_a.actual_height_m == pytest.approx(skel_b.actual_height_m)
            assert len(skel_a.branches) == len(skel_b.branches)
            assert skel_a.branches[0].points[-1] == skel_b.branches[0].points[-1]
            # Different seeds yield distinct variations
            assert skel_a.branches[0].points[-1] != skel_c.branches[0].points[-1]

    def test_all_eight_weber_penn_crown_shapes_bounded(self):
        for shape_id in range(8):
            for r in (0.0, 0.25, 0.5, 0.7, 0.85, 1.0):
                val = pf.shape_ratio(shape_id, r)
                assert 0.0 <= val <= 1.0 + 1e-6, f"Shape {shape_id} at r={r} returned {val}"

    def test_vc_wind_rgba_invariants(self):
        crown_center = (0.0, 0.0, 6.0)
        crown_radius = 4.0
        tree_h = 10.0

        root_vc = pf.compute_wind_vertex_color(
            pos=(0.0, 0.0, 0.0),
            tree_height=tree_h,
            crown_center=crown_center,
            crown_radius=crown_radius,
            depth=0,
            branch_phase=0.5,
            leaf_flutter=0.0,
        )
        assert root_vc[0] == 0.0  # R=0 anchored at roots
        assert root_vc[2] == 0.0  # B=0 no leaf flutter on trunk base

        inner_leaf_vc = pf.compute_wind_vertex_color(
            pos=(0.1, 0.0, 6.0),
            tree_height=tree_h,
            crown_center=crown_center,
            crown_radius=crown_radius,
            depth=2,
            branch_phase=0.7,
            leaf_flutter=0.15,
        )
        outer_tip_vc = pf.compute_wind_vertex_color(
            pos=(3.8, 0.0, 10.0),
            tree_height=tree_h,
            crown_center=crown_center,
            crown_radius=crown_radius,
            depth=2,
            branch_phase=0.7,
            leaf_flutter=1.0,
        )
        assert outer_tip_vc[0] == 1.0  # R=1 at crown apex
        assert outer_tip_vc[2] > inner_leaf_vc[2]  # outer leaf tip flutters more than stem
        assert outer_tip_vc[3] > inner_leaf_vc[3]  # outer sunlit shell has higher AO than core
        for ch in outer_tip_vc:
            assert 0.0 <= ch <= 1.0

    def test_radial_canopy_normal_is_unit_and_outward(self):
        crown = (0.0, 0.0, 5.0)
        pos = (3.0, 0.0, 6.0)
        n = pf.compute_radial_canopy_normal(pos, geo_normal=(0.0, 1.0, 0.0), crown_center=crown, blend=0.8)
        length = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
        assert length == pytest.approx(1.0, abs=1e-5)
        # Must point outward along +X away from crown center
        assert n[0] > 0.5

    def test_manifest_lod_reduction_and_unreal_pcg_contract(self, tmp_path):
        skel = pf.generate_plant_skeleton("broadleaf_oak", seed=42)
        manifest = pf.build_plant_manifest(skel, asset_name="SM_Tree_Oak_01")

        lods = manifest["lods"]
        assert lods["LOD0"]["total_tris"] > lods["LOD1"]["total_tris"]
        assert lods["LOD1"]["total_tris"] > lods["LOD2"]["total_tris"]
        assert lods["LOD2"]["total_tris"] > lods["LOD3"]["total_tris"]
        assert lods["LOD3"]["total_tris"] == 4
        assert lods["LOD3"]["is_impostor"] is True

        # Trunk-only collision contract for trees, none for groundcover
        assert manifest["collision"]["type"] == "trunk_only_convex"
        assert manifest["collision"]["ucx_name"] == "UCX_SM_Tree_Oak_01_01"
        assert manifest["collision"]["canopy_has_collision"] is False

        pcg = manifest["unreal_pcg_profile"]
        assert pcg["vertex_color_import_option"] == "REPLACE"
        assert pcg["nanite_preserve_area"] is True
        assert pcg["wpo_disable_distance_cm"] > 0
        assert pcg["min_spacing_cm"] > 100.0
        assert pcg["align_to_normal"] is False  # trees grow vertically

        grass_skel = pf.generate_plant_skeleton("meadow_grass_clump", seed=7)
        grass_manifest = pf.build_plant_manifest(grass_skel, asset_name="SM_Grass_01")
        assert grass_manifest["collision"]["type"] == "none"
        assert grass_manifest["collision"]["ucx_name"] is None
        assert grass_manifest["unreal_pcg_profile"]["align_to_normal"] is True

        # Pure-Python CLI dry-run writes manifest cleanly
        out_manifest = tmp_path / "oak.plant.json"
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "procedural_foliage.py"),
                "--species",
                "conifer_fir",
                "--seed",
                "12",
                "--dry-run",
                "--manifest-out",
                str(out_manifest),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        saved = json.loads(out_manifest.read_text(encoding="utf-8"))
        assert saved["species_id"] == "conifer_fir"


class TestFoliageValidatorAndSkillWiring:
    def test_glb_foliage_validation_checks_wind_vc_and_uvs(self, tmp_path):
        good_manifest = {
            "asset": {"version": "2.0"},
            "meshes": [
                {
                    "name": "SM_Tree_Oak_LOD0",
                    "primitives": [
                        {
                            "attributes": {"POSITION": 0, "TEXCOORD_0": 1, "COLOR_0": 2},
                            "indices": 3,
                        }
                    ],
                }
            ],
            "accessors": [
                {"count": 4, "type": "VEC3"},
                {"count": 4, "type": "VEC2"},
                {"count": 4, "type": "VEC4"},
                {"count": 6, "type": "SCALAR"},
            ],
        }
        good_glb = tmp_path / "good_tree.glb"
        good_glb.write_bytes(_make_glb(good_manifest))
        res_good = validate_glb_file(str(good_glb), max_tris=100, foliage=True)
        assert res_good.passed is True
        assert res_good.metrics["has_wind_vertex_colors"] is True
        assert res_good.metrics["has_uv_coordinates"] is True
        assert len(res_good.warnings) == 0

        # Missing COLOR_0 -> warns; missing TEXCOORD_0 -> fails
        bad_manifest = {
            "asset": {"version": "2.0"},
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
            "accessors": [
                {"count": 4, "type": "VEC3"},
                {"count": 6, "type": "SCALAR"},
            ],
        }
        bad_glb = tmp_path / "bad_tree.glb"
        bad_glb.write_bytes(_make_glb(bad_manifest))
        res_bad = validate_glb_file(str(bad_glb), max_tris=100, foliage=True)
        assert res_bad.passed is False
        assert res_bad.metrics["has_wind_vertex_colors"] is False
        assert any("VC_Wind" in w for w in res_bad.warnings)
        assert any("TEXCOORD_0" in e for e in res_bad.errors)

    def test_foliage_skills_loaded_linked_and_collision_free(self):
        skills_dir = str(REPO_ROOT / ".agents" / "skills")
        skills, lint_errors = load_all_skills(skills_dir, include_packs=True)
        assert lint_errors == {}, f"Unexpected lint errors: {lint_errors}"
        assert "bld-vegetation-artist" in skills
        assert "gamedev-unreal-foliage" in skills

        link_errors = validate_skill_links(skills_dir, include_packs=True)
        for target in (
            "blender-developer",
            "unreal-developer",
            "blender/bld-vegetation-artist",
            "blender/bld-unreal-export",
            "gamedev/gamedev-unreal-foliage",
        ):
            assert target not in link_errors, f"Broken links in {target}: {link_errors.get(target)}"

        collisions = detect_collisions(skills, threshold=0.65)
        foliage_collisions = [
            c for c in collisions
            if "foliage" in c["skill_a"] or "foliage" in c["skill_b"]
            or "vegetation" in c["skill_a"] or "vegetation" in c["skill_b"]
        ]
        assert foliage_collisions == [], f"Unexpected foliage skill collisions: {foliage_collisions}"

        budget = check_catalog_budget(skills_dir, max_desc_chars=240, max_total_tokens=12000)
        assert budget["passed"], f"Catalog over budget: {budget}"

    def test_live_blender_end_to_end_if_installed(self, tmp_path):
        blender_candidates = [
            shutil.which("blender"),
            r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
        ]
        blender_exe = next((p for p in blender_candidates if p and Path(p).exists()), None)
        if not blender_exe:
            pytest.skip("Blender executable not installed on host")

        out_glb = tmp_path / "SM_Tree_Oak_Live.glb"
        out_manifest = tmp_path / "SM_Tree_Oak_Live.plant.json"
        runner = tmp_path / "run_live_check.py"
        runner.write_text(
            f"""
import json, sys
sys.path.insert(0, {str(SCRIPTS_DIR)!r})
sys.path.insert(0, {str(REPO_ROOT / "scripts")!r})
import procedural_foliage as pf
import validate_blender_asset as vba

manifest = pf.build_plant_in_blender(
    species_id="broadleaf_oak",
    seed=42,
    asset_name="SM_Tree_Oak_Live",
    clear_scene=True,
    export_glb={str(out_glb)!r},
    manifest_out={str(out_manifest)!r},
)
scene_report = vba.validate_active_scene(max_tris=15000, foliage=True, check_pbr_variation=True)
print("LIVE_SCENE_REPORT=" + json.dumps(scene_report))
assert scene_report["passed"], f"Live scene validation failed: {{scene_report}}"
""",
            encoding="utf-8",
        )
        proc = subprocess.run(
            [blender_exe, "--background", "--factory-startup", "--python", str(runner)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Blender live test failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        assert out_glb.exists() and out_manifest.exists()
        glb_report = validate_glb_file(str(out_glb), max_tris=15000, foliage=True)
        assert glb_report.passed is True, glb_report.to_json()
        assert glb_report.metrics["has_wind_vertex_colors"] is True
        assert glb_report.metrics["has_uv_coordinates"] is True
