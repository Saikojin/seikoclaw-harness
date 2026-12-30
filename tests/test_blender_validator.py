"""
test_blender_validator.py - Comprehensive Unit & Integration Tests for Blender Asset Validation
"""

import os
import struct
import json
import tempfile
import pytest
from PIL import Image

from scripts.validate_blender_asset import (
    ValidationResult,
    validate_glb_file,
    _validate_vertex_weights,
    HAS_BPY
)
from scripts.fetch_asset_references import (
    clean_query_keywords,
    build_sxs_composite
)


class TestValidationResult:
    def test_default_state(self):
        res = ValidationResult("test_asset")
        assert res.passed is True
        assert len(res.errors) == 0
        assert len(res.warnings) == 0
        d = res.to_dict()
        assert d["status"] == "PASS"

    def test_error_sets_failure(self):
        res = ValidationResult("test_asset")
        res.add_error("Scale unapplied")
        assert res.passed is False
        assert len(res.errors) == 1
        d = res.to_dict()
        assert d["status"] == "FAIL"

    def test_warning_keeps_pass(self):
        res = ValidationResult("test_asset")
        res.add_warning("Uncommon material name")
        assert res.passed is True
        assert len(res.warnings) == 1
        d = res.to_dict()
        assert d["status"] == "PASS"


class TestGLBValidator:
    def _create_synthetic_glb(
        self,
        json_content: dict,
        bin_content: bytes = b"",
        magic: bytes = b"glTF",
        version: int = 2,
        corrupt_length: bool = False
    ) -> bytes:
        """Helper to assemble a binary glTF 2.0 file in memory."""
        json_str = json.dumps(json_content)
        # Pad JSON to 4-byte boundary with spaces (0x20)
        padding_len = (4 - (len(json_str) % 4)) % 4
        json_bytes = json_str.encode("utf-8") + (b" " * padding_len)

        # Pad BIN to 4-byte boundary with 0x00
        bin_pad_len = (4 - (len(bin_content) % 4)) % 4
        padded_bin = bin_content + (b"\x00" * bin_pad_len)

        chunk0_header = struct.pack("<II", len(json_bytes), 0x4E4F534A)  # "JSON"
        chunk0 = chunk0_header + json_bytes

        chunk1 = b""
        if padded_bin:
            chunk1_header = struct.pack("<II", len(padded_bin), 0x004E4942)  # "BIN\x00"
            chunk1 = chunk1_header + padded_bin

        total_length = 12 + len(chunk0) + len(chunk1)
        if corrupt_length:
            header_length = total_length + 100
        else:
            header_length = total_length

        header = struct.pack("<4sII", magic, version, header_length)
        return header + chunk0 + chunk1

    def test_valid_minimal_glb(self, tmp_path):
        manifest = {
            "asset": {"version": "2.0", "generator": "TestGLBGenerator"},
            "meshes": [
                {
                    "primitives": [
                        {
                            "attributes": {"POSITION": 0},
                            "indices": 1
                        }
                    ]
                }
            ],
            "accessors": [
                {"count": 8, "type": "VEC3"},     # Positions
                {"count": 12, "type": "SCALAR"}   # Indices: 12 indices = 4 triangles
            ]
        }
        glb_bytes = self._create_synthetic_glb(manifest)
        filepath = os.path.join(tmp_path, "cube.glb")
        with open(filepath, "wb") as f:
            f.write(glb_bytes)

        report = validate_glb_file(filepath, max_tris=10)
        assert report.passed is True
        assert report.metrics["total_triangle_count"] == 4
        assert report.metrics["gltf_version"] == 2
        assert report.metrics["mesh_count"] == 1

    def test_exceed_triangle_budget(self, tmp_path):
        manifest = {
            "asset": {"version": "2.0"},
            "meshes": [
                {
                    "primitives": [{"indices": 0}]
                }
            ],
            "accessors": [
                {"count": 300, "type": "SCALAR"}  # 300 indices = 100 triangles
            ]
        }
        glb_bytes = self._create_synthetic_glb(manifest)
        filepath = os.path.join(tmp_path, "dense.glb")
        with open(filepath, "wb") as f:
            f.write(glb_bytes)

        report = validate_glb_file(filepath, max_tris=50)
        assert report.passed is False
        assert any("exceeds limit" in err for err in report.errors)
        assert report.metrics["total_triangle_count"] == 100

    def test_bad_magic_header(self, tmp_path):
        manifest = {"asset": {"version": "2.0"}}
        glb_bytes = self._create_synthetic_glb(manifest, magic=b"BAD!")
        filepath = os.path.join(tmp_path, "corrupt.glb")
        with open(filepath, "wb") as f:
            f.write(glb_bytes)

        report = validate_glb_file(filepath)
        assert report.passed is False
        assert any("Invalid magic header" in err for err in report.errors)

    def test_corrupt_file_length(self, tmp_path):
        manifest = {"asset": {"version": "2.0"}}
        glb_bytes = self._create_synthetic_glb(manifest, corrupt_length=True)
        filepath = os.path.join(tmp_path, "mismatch.glb")
        with open(filepath, "wb") as f:
            f.write(glb_bytes)

        report = validate_glb_file(filepath)
        assert report.passed is False
        assert any("does not match actual file size" in err for err in report.errors)

    def test_missing_file(self):
        report = validate_glb_file("non_existent_file.glb")
        assert report.passed is False
        assert any("File not found" in err for err in report.errors)

    def _build_unit_cube_glb(self, invert_winding: bool = False, nodes: list = None) -> bytes:
        """Build a closed 8-vertex, 12-triangle unit cube GLB with real binary buffers."""
        verts = [
            (-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5),
            (-0.5, -0.5,  0.5), (0.5, -0.5,  0.5), (0.5, 0.5,  0.5), (-0.5, 0.5,  0.5),
        ]
        # Outward CCW triangles
        tris = [
            (0, 2, 1), (0, 3, 2),  # -Z
            (4, 5, 6), (4, 6, 7),  # +Z
            (0, 1, 5), (0, 5, 4),  # -Y
            (2, 3, 7), (2, 7, 6),  # +Y
            (0, 4, 7), (0, 7, 3),  # -X
            (1, 2, 6), (1, 6, 5),  # +X
        ]
        if invert_winding:
            tris = [(a, c, b) for (a, b, c) in tris]

        pos_bytes = b"".join(struct.pack("<3f", *v) for v in verts)
        idx_bytes = b"".join(struct.pack("<3H", *t) for t in tris)
        bin_data = pos_bytes + idx_bytes

        manifest = {
            "asset": {"version": "2.0", "generator": "UnitTestCube"},
            "buffers": [{"byteLength": len(bin_data)}],
            "bufferViews": [
                {"buffer": 0, "byteOffset": 0, "byteLength": len(pos_bytes)},
                {"buffer": 0, "byteOffset": len(pos_bytes), "byteLength": len(idx_bytes)},
            ],
            "accessors": [
                {"bufferView": 0, "componentType": 5126, "count": len(verts), "type": "VEC3"},
                {"bufferView": 1, "componentType": 5123, "count": len(tris) * 3, "type": "SCALAR"},
            ],
            "meshes": [{"name": "Cube", "primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
        }
        if nodes is not None:
            manifest["nodes"] = nodes
        return self._create_synthetic_glb(manifest, bin_content=bin_data)

    def test_winding_pass_outward_cube(self, tmp_path):
        filepath = os.path.join(tmp_path, "outward_cube.glb")
        with open(filepath, "wb") as f:
            f.write(self._build_unit_cube_glb(invert_winding=False))
        report = validate_glb_file(filepath)
        assert report.passed is True
        assert report.metrics["inverted_winding_primitives"] == 0

    def test_winding_fails_inside_out_cube(self, tmp_path):
        filepath = os.path.join(tmp_path, "inverted_cube.glb")
        with open(filepath, "wb") as f:
            f.write(self._build_unit_cube_glb(invert_winding=True))
        report = validate_glb_file(filepath)
        assert report.passed is False
        assert report.metrics["inverted_winding_primitives"] == 1
        assert any("Inverted winding" in err for err in report.errors)

    def test_chirality_detects_double_axis_rotation(self, tmp_path):
        nodes = [
            {"name": "headlight-l", "translation": [-0.6, 0.5, 1.2]},
            {"name": "headlight-r", "translation": [0.6, 0.5, -1.2]},  # X and Z both negated (180-deg rot, not mirror)
        ]
        filepath = os.path.join(tmp_path, "bad_chirality.glb")
        with open(filepath, "wb") as f:
            f.write(self._build_unit_cube_glb(invert_winding=False, nodes=nodes))
        report = validate_glb_file(filepath)
        assert report.passed is False
        assert any("Chirality defect" in err for err in report.errors)

    def test_chirality_passes_true_lateral_mirror(self, tmp_path):
        nodes = [
            {"name": "headlight-l", "translation": [-0.6, 0.5, 1.2]},
            {"name": "headlight-r", "translation": [0.6, 0.5, 1.2]},
        ]
        filepath = os.path.join(tmp_path, "good_chirality.glb")
        with open(filepath, "wb") as f:
            f.write(self._build_unit_cube_glb(invert_winding=False, nodes=nodes))
        report = validate_glb_file(filepath)
        assert report.passed is True

    def test_orientation_metadata_validation(self, tmp_path):
        filepath = os.path.join(tmp_path, "char.glb")
        meta_ok = os.path.join(tmp_path, "char.meta.json")
        meta_bad = os.path.join(tmp_path, "char_bad.meta.json")
        with open(filepath, "wb") as f:
            f.write(self._build_unit_cube_glb(invert_winding=False))
        with open(meta_ok, "w", encoding="utf-8") as f:
            json.dump({"forward_axis": "+z", "scale_hint_metres": 1.8, "verified_by": "agent_vision"}, f)
        with open(meta_bad, "w", encoding="utf-8") as f:
            json.dump({"forward_axis": "front", "verified_by": ""}, f)

        assert validate_glb_file(filepath, orientation_meta=meta_ok).passed is True
        bad_report = validate_glb_file(filepath, orientation_meta=meta_bad)
        assert bad_report.passed is False
        assert any("forward_axis" in err for err in bad_report.errors)

    def _build_rigged_cube_glb(
        self,
        weights0: list = None,
        joints0: list = None,
        weights1: list = None,
        include_skin: bool = True,
        joint_count: int = 2,
    ) -> bytes:
        """Build a closed 8-vertex unit cube GLB with optional skin, JOINTS_0, WEIGHTS_0, WEIGHTS_1."""
        verts = [
            (-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5),
            (-0.5, -0.5,  0.5), (0.5, -0.5,  0.5), (0.5, 0.5,  0.5), (-0.5, 0.5,  0.5),
        ]
        tris = [
            (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7),
            (0, 1, 5), (0, 5, 4), (2, 3, 7), (2, 7, 6),
            (0, 4, 7), (0, 7, 3), (1, 2, 6), (1, 6, 5),
        ]
        if joints0 is None:
            joints0 = [(0, 1, 0, 0)] * len(verts)
        if weights0 is None:
            weights0 = [(0.6, 0.4, 0.0, 0.0)] * len(verts)

        pos_bytes = b"".join(struct.pack("<3f", *v) for v in verts)
        idx_bytes = b"".join(struct.pack("<3H", *t) for t in tris)
        j0_bytes = b"".join(struct.pack("<4H", *j) for j in joints0)
        w0_bytes = b"".join(struct.pack("<4f", *w) for w in weights0)

        chunks = [pos_bytes, idx_bytes, j0_bytes, w0_bytes]
        if weights1 is not None:
            w1_bytes = b"".join(struct.pack("<4f", *w) for w in weights1)
            chunks.append(w1_bytes)

        offsets = []
        cursor = 0
        for ch in chunks:
            offsets.append((cursor, len(ch)))
            cursor += len(ch)
        bin_data = b"".join(chunks)

        buffer_views = [{"buffer": 0, "byteOffset": off, "byteLength": ln} for off, ln in offsets]
        accessors = [
            {"bufferView": 0, "componentType": 5126, "count": len(verts), "type": "VEC3"},
            {"bufferView": 1, "componentType": 5123, "count": len(tris) * 3, "type": "SCALAR"},
            {"bufferView": 2, "componentType": 5123, "count": len(verts), "type": "VEC4"},
            {"bufferView": 3, "componentType": 5126, "count": len(verts), "type": "VEC4"},
        ]
        prim_attrs = {"POSITION": 0, "JOINTS_0": 2, "WEIGHTS_0": 3}
        if weights1 is not None:
            accessors.append({"bufferView": 4, "componentType": 5126, "count": len(verts), "type": "VEC4"})
            prim_attrs["WEIGHTS_1"] = 4

        manifest = {
            "asset": {"version": "2.0", "generator": "UnitTestRiggedCube"},
            "buffers": [{"byteLength": len(bin_data)}],
            "bufferViews": buffer_views,
            "accessors": accessors,
            "meshes": [{"name": "CharacterMesh", "primitives": [{"attributes": prim_attrs, "indices": 1}]}],
            "nodes": [{"name": "CharacterNode", "mesh": 0, **({"skin": 0} if include_skin else {})}]
            + [{"name": f"Bone_{i}"} for i in range(joint_count)],
        }
        if include_skin:
            manifest["skins"] = [{"joints": list(range(1, 1 + joint_count))}]
        return self._create_synthetic_glb(manifest, bin_content=bin_data)

    def test_rigged_glb_passes_clean_skinning(self, tmp_path):
        filepath = os.path.join(tmp_path, "rigged_ok.glb")
        with open(filepath, "wb") as f:
            f.write(self._build_rigged_cube_glb())
        report = validate_glb_file(filepath, rigged=True)
        assert report.passed is True
        assert report.metrics["skin_count"] == 1
        assert report.metrics["joint_count"] == 2
        assert report.metrics["unskinned_vertices"] == 0
        assert report.metrics["over_influence_limit_vertices"] == 0
        assert report.metrics["unnormalized_vertices"] == 0

    def test_rigged_glb_fails_missing_skin(self, tmp_path):
        filepath = os.path.join(tmp_path, "unrigged.glb")
        with open(filepath, "wb") as f:
            f.write(self._build_rigged_cube_glb(include_skin=False))
        report = validate_glb_file(filepath, rigged=True)
        assert report.passed is False
        assert any("0 skins" in err for err in report.errors)

    def test_rigged_glb_fails_unskinned_and_unnormalized_weights(self, tmp_path):
        bad_weights = [(0.0, 0.0, 0.0, 0.0)] + [(0.3, 0.2, 0.0, 0.0)] * 7  # 1 unskinned, 7 unnormalized
        filepath = os.path.join(tmp_path, "bad_weights.glb")
        with open(filepath, "wb") as f:
            f.write(self._build_rigged_cube_glb(weights0=bad_weights))
        report = validate_glb_file(filepath, rigged=True)
        assert report.passed is False
        assert report.metrics["unskinned_vertices"] == 1
        assert report.metrics["unnormalized_vertices"] == 7
        assert any("unskinned" in err for err in report.errors)
        assert any("unnormalized" in err for err in report.errors)

    def test_rigged_glb_fails_over_4_influences_via_weights1(self, tmp_path):
        w0 = [(0.2, 0.2, 0.2, 0.2)] * 8
        w1 = [(0.2, 0.0, 0.0, 0.0)] * 8  # 5 influences summing to 1.0
        filepath = os.path.join(tmp_path, "five_influences.glb")
        with open(filepath, "wb") as f:
            f.write(self._build_rigged_cube_glb(weights0=w0, weights1=w1, joint_count=5))
        report = validate_glb_file(filepath, rigged=True, max_influences=4)
        assert report.passed is False
        assert report.metrics["over_influence_limit_vertices"] == 8
        assert any("exceeding 4 bone influences" in err for err in report.errors)

    def test_rigged_glb_fails_oob_joint_index(self, tmp_path):
        bad_joints = [(0, 9, 0, 0)] * 8  # joint 9 out of bounds for 2-joint skin
        filepath = os.path.join(tmp_path, "oob_joints.glb")
        with open(filepath, "wb") as f:
            f.write(self._build_rigged_cube_glb(joints0=bad_joints, joint_count=2))
        report = validate_glb_file(filepath, rigged=True)
        assert report.passed is False
        assert any("out-of-bounds joint indices" in err for err in report.errors)

    def test_validate_vertex_weights_helper(self):
        stats = _validate_vertex_weights(
            [
                [0.5, 0.5],
                [0.0, 0.0],
                [0.2, 0.2, 0.2, 0.2, 0.2],
                [0.4, 0.2],
            ],
            max_influences=4,
        )
        assert stats["unskinned_vertices"] == 1
        assert stats["over_influence_limit_vertices"] == 1
        assert stats["unnormalized_vertices"] == 1
        assert stats["max_influences_per_vertex"] == 5


class TestReferenceAcquisitionAndSxS:
    def test_clean_keywords_extraction(self):
        prompt = "Create a detailed medieval iron-banded wooden treasure chest with brass latch"
        keywords = clean_query_keywords(prompt)
        # Should drop 'create', 'a', 'detailed', 'with' and retain nouns/adjectives
        assert "medieval" in keywords
        assert "iron-banded" in keywords or "wooden" in keywords

    def test_build_sxs_composite(self, tmp_path):
        # Create synthetic test images
        ref_path = os.path.join(tmp_path, "test_ref.png")
        cap_path = os.path.join(tmp_path, "test_cap.png")
        out_path = os.path.join(tmp_path, "composite.png")

        img1 = Image.new("RGB", (400, 300), color=(180, 50, 50))
        img1.save(ref_path)

        img2 = Image.new("RGB", (600, 400), color=(50, 150, 200))
        img2.save(cap_path)

        result_path = build_sxs_composite(
            ref_image_path=ref_path,
            capture_image_path=cap_path,
            output_path=out_path,
            ref_label="Museum Sample",
            capture_label="Blender Model"
        )

        assert os.path.exists(result_path)
        comp_img = Image.open(result_path)
        # Height should be target_height (600) + header_height (60) = 660
        assert comp_img.height == 660
        assert comp_img.width > 1000
