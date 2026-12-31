#!/usr/bin/env python3
"""
validate_blender_asset.py - Deterministic 3D DCC & glTF Asset Validator

Provides comprehensive geometric, topological, transform, material, and binary
validation for 3D visual assets in the SeikoClaw Harness / Game Forge pipeline.

Can be executed in two modes:
1. Live inside Blender's bpy runtime (via execute_blender_code or blender --python)
2. Standalone CLI against exported .glb / .gltf files (zero dependencies, pure Python)
"""

import os
import sys
import json
import struct
import argparse
from typing import Dict, List, Any, Optional, Tuple

# Try importing bpy (only available inside live Blender)
try:
    import bpy
    import mathutils
    import bmesh
    HAS_BPY = True
except ImportError:
    HAS_BPY = False


class ValidationResult:
    """Encapsulates the structured outcome of asset validation."""
    def __init__(self, target_name: str):
        self.target_name = target_name
        self.passed = True
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.metrics: Dict[str, Any] = {}

    def add_error(self, message: str) -> None:
        self.passed = False
        self.errors.append(message)

    def add_warning(self, message: str) -> None:
        self.warnings.append(message)

    def set_metric(self, key: str, value: Any) -> None:
        self.metrics[key] = value

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target": self.target_name,
            "status": "PASS" if self.passed else "FAIL",
            "passed": self.passed,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "errors": self.errors,
            "warnings": self.warnings,
            "metrics": self.metrics
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)


def _validate_vertex_weights(
    weights_per_vert: List[List[float]],
    max_influences: int = 4,
    norm_tolerance: float = 0.05,
    zero_eps: float = 1e-4,
) -> Dict[str, Any]:
    """
    Validate per-vertex skinning weights (shared between live BPY and standalone GLB).
    Catches unskinned vertices (mesh spikes/voids), >4 GPU bone influences, and unnormalized sums.
    """
    unskinned = 0
    over_limit = 0
    unnormalized = 0
    max_seen_influences = 0

    for weights in weights_per_vert:
        active = [w for w in weights if w > zero_eps]
        count = len(active)
        if count > max_seen_influences:
            max_seen_influences = count
        if count == 0:
            unskinned += 1
            continue
        if count > max_influences:
            over_limit += 1
        total = sum(active)
        if abs(total - 1.0) > norm_tolerance:
            unnormalized += 1

    return {
        "vertex_count": len(weights_per_vert),
        "unskinned_vertices": unskinned,
        "over_influence_limit_vertices": over_limit,
        "unnormalized_vertices": unnormalized,
        "max_influences_per_vertex": max_seen_influences,
    }


def _check_chirality_pairs(entries: List[Tuple[str, Tuple[float, float, float], Tuple[float, float, float]]]) -> List[str]:
    """
    Detect chirality bugs on left/right sibling pairs (`-l`/`-r`, `_l`/`_r`, `.l`/`.r`).
    A valid lateral mirror across X negates X while preserving Y and Z positions/extents.
    Negating two axes (e.g., X and Z) is a 180-degree rotation rather than a mirror and
    produces two same-handed parts (adapted from OpenDCAI GameFactory-3A chirality gate).
    `entries` items are (name, center_xyz, scale_xyz).
    """
    import re
    by_stem: Dict[str, Dict[str, Tuple[str, Tuple[float, float, float], Tuple[float, float, float]]]] = {}
    pattern = re.compile(r"^(.*?)([._-])([lrLR])$")
    for name, center, scale in entries:
        m = pattern.match(name)
        if not m:
            continue
        stem = m.group(1).lower()
        side = m.group(3).lower()
        by_stem.setdefault(stem, {})[side] = (name, center, scale)

    errors: List[str] = []
    for stem, sides in by_stem.items():
        if "l" not in sides or "r" not in sides:
            continue
        lname, lpos, _ = sides["l"]
        rname, rpos, _ = sides["r"]
        # Only check off-center pairs
        if abs(lpos[0]) < 1e-3 and abs(rpos[0]) < 1e-3:
            continue
        # If X is mirrored (opposite signs) AND Z is also opposite with significant magnitude -> likely 180-deg Y rotation
        x_mirrored = (lpos[0] * rpos[0]) < -1e-6
        z_opposite = (lpos[2] * rpos[2]) < -1e-6 and abs(lpos[2] - rpos[2]) > 0.02 and abs(abs(lpos[2]) - abs(rpos[2])) < 0.02
        y_opposite = (lpos[1] * rpos[1]) < -1e-6 and abs(lpos[1] - rpos[1]) > 0.02 and abs(abs(lpos[1]) - abs(rpos[1])) < 0.02
        if x_mirrored and (z_opposite or y_opposite):
            axis = "Z" if z_opposite else "Y"
            errors.append(
                f"Chirality defect on pair ('{lname}', '{rname}'): both X and {axis} are negated "
                f"(L={tuple(round(v, 3) for v in lpos)}, R={tuple(round(v, 3) for v in rpos)}). "
                f"Negating two axes is a 180-deg rotation, not a lateral mirror — negate only the lateral axis."
            )
    return errors


# ---------------------------------------------------------------------------
# In-Engine BPY Validation (Executes inside Blender)
# ---------------------------------------------------------------------------

def validate_bpy_mesh_object(
    obj: Any,
    max_tris: Optional[int] = None,
    allow_unapplied_scale: bool = False,
    allow_unapplied_rotation: bool = False,
    ground_tolerance: float = 0.005,
    check_manifold: bool = True,
    no_ngons: bool = False,
    check_winding: bool = True,
    rigged: bool = False,
    min_quad_ratio: float = 0.85,
    max_influences: int = 4,
    check_pbr_variation: bool = False,
    foliage: bool = False,
) -> ValidationResult:
    """Validates a single Blender MESH object inside bpy runtime."""
    res = ValidationResult(target_name=obj.name)

    if obj.type != 'MESH':
        res.add_error(f"Object '{obj.name}' is of type '{obj.type}', expected 'MESH'")
        return res

    # Detect open-card foliage meshes & trunk-only collision proxies when foliage=True
    lower_name = obj.name.lower()
    is_ucx_proxy = lower_name.startswith("ucx_")
    is_foliage_mesh = foliage and (
        any(tok in lower_name for tok in ("leaf", "leaves", "foliage", "canopy", "frond", "grass", "fern", "card", "impostor", "plant", "tree", "shrub", "bush"))
        or any(
            m is not None and any(tok in m.name.lower() for tok in ("leaf", "foliage", "canopy", "grass", "fern"))
            for m in (obj.data.materials or [])
        )
    )
    effective_check_manifold = False if (foliage and is_foliage_mesh and not is_ucx_proxy) else check_manifold
    effective_check_winding = False if (foliage and is_foliage_mesh and not is_ucx_proxy) else check_winding

    # 1. Transform & Scale Verification
    scale = obj.scale
    if not allow_unapplied_scale:
        if abs(scale.x - 1.0) > 1e-4 or abs(scale.y - 1.0) > 1e-4 or abs(scale.z - 1.0) > 1e-4:
            res.add_error(
                f"Unapplied scale: ({scale.x:.4f}, {scale.y:.4f}, {scale.z:.4f}). "
                f"Must apply transforms (bpy.ops.object.transform_apply(scale=True))."
            )

    rot = obj.rotation_euler
    if not allow_unapplied_rotation:
        if abs(rot.x) > 1e-4 or abs(rot.y) > 1e-4 or abs(rot.z) > 1e-4:
            res.add_warning(
                f"Non-zero rotation: ({rot.x:.4f}, {rot.y:.4f}, {rot.z:.4f}). "
                f"Ensure rotation is intentional or apply rotation."
            )

    # 2. Bounding Box & Ground Alignment
    if obj.bound_box:
        bbox_corners = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
        min_z = min(c.z for c in bbox_corners)
        max_z = max(c.z for c in bbox_corners)
        height = max_z - min_z
        res.set_metric("bounding_box_min_z", round(min_z, 5))
        res.set_metric("bounding_box_height", round(height, 5))

        if abs(min_z) > ground_tolerance:
            res.add_error(
                f"Asset not grounded: bounding box min-Z is {min_z:.4f}m (expected 0.0m +/- {ground_tolerance}m). "
                f"Snap lowest vertex to Z=0 ground plane."
            )

    mesh = obj.data
    # 3. Polygon & Triangle Metrics
    # Calculate triangles cleanly
    tri_count = sum(len(p.vertices) - 2 for p in mesh.polygons)
    poly_count = len(mesh.polygons)
    vert_count = len(mesh.vertices)
    res.set_metric("vertex_count", vert_count)
    res.set_metric("polygon_count", poly_count)
    res.set_metric("triangle_count", tri_count)

    if max_tris and tri_count > max_tris:
        res.add_error(f"Polygon budget exceeded: {tri_count} triangles (budget: {max_tris}).")

    # 4. Topology Invariants (Using BMesh)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.edges.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # Non-manifold checks
    non_manifold_edges = [e for e in bm.edges if not e.is_manifold]
    non_manifold_verts = [v for v in bm.verts if not v.is_manifold]
    loose_verts = [v for v in bm.verts if len(v.link_edges) == 0]
    loose_edges = [e for e in bm.edges if len(e.link_faces) == 0]

    res.set_metric("non_manifold_edges", len(non_manifold_edges))
    res.set_metric("non_manifold_verts", len(non_manifold_verts))
    res.set_metric("loose_verts", len(loose_verts))
    res.set_metric("loose_edges", len(loose_edges))

    if effective_check_manifold and non_manifold_edges:
        res.add_error(f"Found {len(non_manifold_edges)} non-manifold edges. Mesh is not watertight.")

    if effective_check_manifold and non_manifold_verts:
        res.add_error(f"Found {len(non_manifold_verts)} non-manifold vertices.")

    if loose_verts:
        res.add_error(f"Found {len(loose_verts)} loose/unconnected vertices.")

    if loose_edges:
        res.add_error(f"Found {len(loose_edges)} loose edges with no faces.")

    # Degenerate geometry (0-area faces, 0-length edges)
    zero_area_faces = [f for f in bm.faces if f.calc_area() < 1e-7]
    zero_length_edges = [e for e in bm.edges if e.calc_length() < 1e-6]

    if zero_area_faces:
        res.add_error(f"Found {len(zero_area_faces)} zero-area degenerate faces.")
    if zero_length_edges:
        res.add_error(f"Found {len(zero_length_edges)} zero-length degenerate edges.")

    # N-gon & Quad-Dominance Check (enforced strictly for rigged/deforming meshes)
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    quads = [f for f in bm.faces if len(f.verts) == 4]
    tris_faces = [f for f in bm.faces if len(f.verts) == 3]
    total_faces = len(bm.faces)
    quad_ratio = (len(quads) / total_faces) if total_faces > 0 else 0.0
    res.set_metric("quad_count", len(quads))
    res.set_metric("tri_face_count", len(tris_faces))
    res.set_metric("ngon_count", len(ngons))
    res.set_metric("quad_ratio", round(quad_ratio, 4))

    if (no_ngons or rigged) and ngons:
        res.add_error(f"Found {len(ngons)} n-gons (faces with > 4 vertices). Triangulate or quad-remesh.")

    if rigged and total_faces > 0:
        if quad_ratio < min_quad_ratio:
            res.add_error(
                f"Rigged mesh quad ratio {quad_ratio:.2%} is below minimum {min_quad_ratio:.0%}. "
                f"Retopologize deforming zones with even-sized quads and clean joint edge loops."
            )
        # Flag extreme sliver quads (> 6:1 edge length ratio) that crease/pinch during joint bends
        sliver_quads = 0
        for f in quads:
            lengths = [e.calc_length() for e in f.edges]
            min_len = min(lengths) if lengths else 0.0
            max_len = max(lengths) if lengths else 0.0
            if min_len > 1e-6 and (max_len / min_len) > 6.0:
                sliver_quads += 1
        res.set_metric("sliver_quad_count", sliver_quads)
        if sliver_quads > max(4, int(len(quads) * 0.05)):
            res.add_warning(
                f"Found {sliver_quads} stretched sliver quads (>6:1 aspect ratio). "
                f"Even out quad sizes across elbows, knees, neck, and facial loops to avoid deformation artifacts."
            )

    # Winding / signed volume check for closed meshes (catches inside-out inverted normals)
    if effective_check_winding and len(bm.faces) >= 4 and len(non_manifold_edges) == 0:
        signed_vol = bm.calc_volume(signed=True)
        res.set_metric("signed_volume", round(signed_vol, 6))
        if signed_vol < -1e-7:
            res.add_error(
                f"Inverted face winding detected (signed_volume={signed_vol:.6f} < 0). "
                f"Mesh will render inside-out under backface culling — recalculate normals outward."
            )

    bm.free()

    # 5. UV Mapping & Foliage Wind Vertex Color Contract
    uv_layers = mesh.uv_layers
    res.set_metric("uv_layer_count", len(uv_layers))
    if not uv_layers or not uv_layers.active:
        if not is_ucx_proxy:
            res.add_warning("No active UV map found on mesh.")

    if foliage and not is_ucx_proxy:
        color_attrs = list(getattr(mesh, "color_attributes", []))
        color_names = [attr.name for attr in color_attrs]
        has_wind_vc = any(n.lower() in ("vc_wind", "wind", "color", "color_0") for n in color_names)
        res.set_metric("color_attributes", color_names)
        res.set_metric("has_wind_vertex_colors", has_wind_vc)
        if not has_wind_vc:
            res.add_warning(
                f"Foliage mesh '{obj.name}' lacks a 'VC_Wind' vertex color attribute "
                f"(R=trunk sway, G=branch phase, B=leaf flutter, A=canopy AO) required for zero-plugin wind shaders."
            )

    # 6. Materials & Shaders
    materials = mesh.materials
    res.set_metric("material_count", len(materials))
    if not materials or len(materials) == 0:
        res.add_warning("Mesh has no materials assigned.")
    else:
        for idx, mat in enumerate(materials):
            if mat is None:
                res.add_error(f"Material slot {idx} is empty/unassigned.")
                continue

            if not mat.use_nodes:
                res.add_warning(f"Material '{mat.name}' does not use shader nodes.")
                continue

            # Check for Principled BSDF
            principled_nodes = [n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED']
            if not principled_nodes:
                res.add_error(f"Material '{mat.name}' lacks a 'BSDF_PRINCIPLED' shader node.")
            else:
                p_node = principled_nodes[0]
                if check_pbr_variation:
                    rough_inp = p_node.inputs.get("Roughness")
                    norm_inp = p_node.inputs.get("Normal")
                    trans_inp = p_node.inputs.get("Transmission Weight") or p_node.inputs.get("Transmission")
                    emit_inp = p_node.inputs.get("Emission Strength")
                    is_glass = bool(trans_inp and getattr(trans_inp, "default_value", 0.0) > 0.5)
                    is_emissive = bool(emit_inp and getattr(emit_inp, "default_value", 0.0) > 0.5)
                    has_rough_var = bool(rough_inp and rough_inp.is_linked)
                    has_normal_var = bool(norm_inp and norm_inp.is_linked)
                    if not is_glass and not is_emissive and not has_rough_var and not has_normal_var:
                        res.set_metric("flat_pbr_materials", res.metrics.get("flat_pbr_materials", 0) + 1)
                        res.add_warning(
                            f"Material '{mat.name}' uses flat scalar roughness with no roughness/normal map or procedural noise "
                            f"(plastic AI look risk — add edge wear/AO/noise via bpy_recipes.md Sec 15)."
                        )
                # Check for texture nodes and verify file paths
                tex_nodes = [n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE']
                for t_node in tex_nodes:
                    img = t_node.image
                    if not img:
                        res.add_error(f"Material '{mat.name}' texture node '{t_node.name}' has no image assigned.")
                    else:
                        img_path = bpy.path.abspath(img.filepath)
                        if img.source == 'FILE' and not os.path.exists(img_path) and not img.packed_file:
                            res.add_error(
                                f"Material '{mat.name}' references missing texture file: {img.filepath} "
                                f"(resolved: {img_path}). Fix texture path to avoid pink renders."
                            )

    # 7. Rigging & Skinning Hygiene (when rigged=True)
    if rigged:
        arm_mods = [m for m in obj.modifiers if m.type == 'ARMATURE' and getattr(m, 'object', None) is not None]
        res.set_metric("armature_modifier_count", len(arm_mods))
        res.set_metric("vertex_group_count", len(obj.vertex_groups))
        if not arm_mods:
            res.add_error(
                f"Rigged mesh '{obj.name}' has no active ARMATURE modifier bound to an armature object."
            )
        if len(obj.vertex_groups) == 0:
            res.add_error(f"Rigged mesh '{obj.name}' has 0 vertex groups (mesh is not skinned).")
        else:
            deform_group_indices = set()
            if arm_mods and arm_mods[0].object and arm_mods[0].object.type == 'ARMATURE':
                deform_bones = {b.name for b in arm_mods[0].object.data.bones if b.use_deform}
                deform_group_indices = {vg.index for vg in obj.vertex_groups if vg.name in deform_bones}
            if not deform_group_indices:
                deform_group_indices = {vg.index for vg in obj.vertex_groups}

            weights_per_vert = [
                [g.weight for g in v.groups if g.group in deform_group_indices]
                for v in mesh.vertices
            ]
            wstats = _validate_vertex_weights(weights_per_vert, max_influences=max_influences)
            for k, val in wstats.items():
                if k != "vertex_count":
                    res.set_metric(k, val)
            if wstats["unskinned_vertices"] > 0:
                res.add_error(
                    f"Found {wstats['unskinned_vertices']} unskinned (zero-weight) vertices on '{obj.name}'. "
                    f"Unweighted vertices stay frozen at bind origin during animation."
                )
            if wstats["over_influence_limit_vertices"] > 0:
                res.add_error(
                    f"Found {wstats['over_influence_limit_vertices']} vertices with >{max_influences} bone influences "
                    f"(max seen: {wstats['max_influences_per_vertex']}). Run Limit Total ({max_influences}) & Normalize All."
                )
            if wstats["unnormalized_vertices"] > 0:
                res.add_error(
                    f"Found {wstats['unnormalized_vertices']} vertices with unnormalized weights (sum != 1.0). "
                    f"Run bpy.ops.object.vertex_group_normalize_all()."
                )

    return res


def validate_active_scene(
    max_tris: Optional[int] = None,
    allow_unapplied_scale: bool = False,
    allow_unapplied_rotation: bool = False,
    ground_tolerance: float = 0.005,
    check_manifold: bool = True,
    no_ngons: bool = False,
    check_winding: bool = True,
    check_chirality: bool = True,
    rigged: bool = False,
    min_quad_ratio: float = 0.85,
    max_influences: int = 4,
    check_pbr_variation: bool = False,
    foliage: bool = False,
) -> Dict[str, Any]:
    """Validates all MESH objects in the active Blender scene."""
    if not HAS_BPY:
        raise RuntimeError("validate_active_scene requires bpy runtime (run inside Blender).")

    scene = bpy.context.scene
    mesh_objects = [obj for obj in scene.objects if obj.type == 'MESH']
    
    total_tris = 0
    total_verts = 0
    all_passed = True
    object_reports = []
    chirality_entries = []

    for obj in mesh_objects:
        if foliage and obj.hide_viewport and "_LOD" in obj.name and not obj.name.endswith("_LOD0"):
            continue
        obj_report = validate_bpy_mesh_object(
            obj=obj,
            max_tris=max_tris,
            allow_unapplied_scale=allow_unapplied_scale,
            allow_unapplied_rotation=allow_unapplied_rotation,
            ground_tolerance=ground_tolerance,
            check_manifold=check_manifold,
            no_ngons=no_ngons,
            check_winding=check_winding,
            rigged=rigged,
            min_quad_ratio=min_quad_ratio,
            max_influences=max_influences,
            check_pbr_variation=check_pbr_variation,
            foliage=foliage,
        )
        if not obj_report.passed:
            all_passed = False
        total_tris += obj_report.metrics.get("triangle_count", 0)
        total_verts += obj_report.metrics.get("vertex_count", 0)
        object_reports.append(obj_report.to_dict())
        if obj.bound_box:
            corners = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
            cx = sum(c.x for c in corners) / 8.0
            cy = sum(c.y for c in corners) / 8.0
            cz = sum(c.z for c in corners) / 8.0
            chirality_entries.append((obj.name, (cx, cy, cz), tuple(obj.scale)))

    scene_errors: List[str] = []
    if check_chirality and chirality_entries:
        c_errs = _check_chirality_pairs(chirality_entries)
        if c_errs:
            all_passed = False
            scene_errors.extend(c_errs)

    overall_status = "PASS" if (all_passed and len(mesh_objects) > 0) else "FAIL"
    if len(mesh_objects) == 0:
        overall_status = "FAIL"

    return {
        "status": overall_status,
        "passed": overall_status == "PASS",
        "scene_name": scene.name,
        "mesh_object_count": len(mesh_objects),
        "total_triangle_count": total_tris,
        "total_vertex_count": total_verts,
        "scene_errors": scene_errors,
        "objects": object_reports
    }


# ---------------------------------------------------------------------------
# Standalone glTF / GLB Binary Validation (Pure Python, No BPY Required)
# ---------------------------------------------------------------------------

def _read_glb_accessor(
    json_data: Dict[str, Any],
    bin_bytes: Optional[bytes],
    accessor_idx: int
) -> Optional[List[Tuple[float, ...]]]:
    """Read raw scalar or VEC3 numeric values from a GLB binary chunk (pure stdlib)."""
    if not bin_bytes:
        return None
    accessors = json_data.get("accessors", [])
    buffer_views = json_data.get("bufferViews", [])
    if accessor_idx >= len(accessors):
        return None
    acc = accessors[accessor_idx]
    bv_idx = acc.get("bufferView")
    if bv_idx is None or bv_idx >= len(buffer_views):
        return None
    bv = buffer_views[bv_idx]
    comp_type = acc.get("componentType")
    acc_type = acc.get("type")
    count = acc.get("count", 0)
    fmt_map = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
    num_map = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
    if comp_type not in fmt_map or acc_type not in num_map:
        return None
    ch, csize = fmt_map[comp_type]
    ncomp = num_map[acc_type]
    elem_size = csize * ncomp
    stride = bv.get("byteStride") or elem_size
    offset = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    if offset + (count - 1) * stride + elem_size > len(bin_bytes) and count > 0:
        return None
    item_fmt = "<" + (ch * ncomp)
    out = []
    for i in range(count):
        pos = offset + i * stride
        out.append(struct.unpack_from(item_fmt, bin_bytes, pos))
    return out


def _check_glb_winding(
    positions: List[Tuple[float, ...]],
    indices: List[int]
) -> Tuple[bool, float]:
    """
    Compute signed volume for a triangle mesh and detect whether it is closed.
    Returns (is_closed, signed_volume). A closed mesh with negative signed volume
    has inside-out (inverted) triangle windings and will fail backface culling.
    """
    if len(indices) < 12 or len(indices) % 3 != 0:
        return False, 0.0
    # Weld coincident positions slightly so UV-split closed meshes still register as closed
    def vkey(v: Tuple[float, ...]) -> Tuple[int, int, int]:
        return (round(v[0] * 10000), round(v[1] * 10000), round(v[2] * 10000))

    directed_edges: Dict[Tuple[Tuple[int, int, int], Tuple[int, int, int]], int] = {}
    vol6 = 0.0
    for i in range(0, len(indices), 3):
        i0, i1, i2 = indices[i], indices[i + 1], indices[i + 2]
        if i0 >= len(positions) or i1 >= len(positions) or i2 >= len(positions):
            return False, 0.0
        a, b, c = positions[i0], positions[i1], positions[i2]
        # Signed volume contribution = dot(a, cross(b, c)) / 6
        cx = b[1] * c[2] - b[2] * c[1]
        cy = b[2] * c[0] - b[0] * c[2]
        cz = b[0] * c[1] - b[1] * c[0]
        vol6 += a[0] * cx + a[1] * cy + a[2] * cz
        ka, kb, kc = vkey(a), vkey(b), vkey(c)
        for u, v in ((ka, kb), (kb, kc), (kc, ka)):
            if u != v:
                directed_edges[(u, v)] = directed_edges.get((u, v), 0) + 1

    # A closed orientable manifold has every directed edge matched by its reverse
    is_closed = len(directed_edges) > 0 and all(
        directed_edges.get((v, u), 0) == cnt for (u, v), cnt in directed_edges.items()
    )
    return is_closed, vol6 / 6.0


def validate_glb_file(
    filepath: str,
    max_tris: Optional[int] = None,
    check_winding: bool = True,
    check_chirality: bool = True,
    orientation_meta: Optional[str] = None,
    rigged: bool = False,
    max_influences: int = 4,
    check_pbr_variation: bool = False,
    foliage: bool = False,
) -> ValidationResult:
    """Validates a binary glTF (.glb) file against the glTF 2.0 specification."""
    res = ValidationResult(target_name=os.path.basename(filepath))

    if not os.path.exists(filepath):
        res.add_error(f"File not found: {filepath}")
        return res

    file_size = os.path.getsize(filepath)
    res.set_metric("file_size_bytes", file_size)

    if file_size < 12:
        res.add_error("File too small to contain valid glTF 2.0 header (< 12 bytes).")
        return res

    bin_data: Optional[bytes] = None
    with open(filepath, "rb") as f:
        # Read 12-byte header: magic (4), version (4), length (4)
        magic, version, total_length = struct.unpack("<4sII", f.read(12))

        if magic != b"glTF":
            res.add_error(f"Invalid magic header: {magic!r}. Expected b'glTF' (0x46546C67).")
            return res

        res.set_metric("gltf_version", version)
        if version != 2:
            res.add_warning(f"Uncommon glTF version: {version}. Expected version 2.")

        if total_length != file_size:
            res.add_error(
                f"Header declared length {total_length} bytes does not match actual file size {file_size} bytes."
            )

        # Parse chunks
        chunk_index = 0
        json_data: Optional[Dict[str, Any]] = None

        while f.tell() < file_size:
            chunk_header = f.read(8)
            if len(chunk_header) < 8:
                break

            chunk_len, chunk_type = struct.unpack("<I4s", chunk_header)
            chunk_bytes = f.read(chunk_len)

            if chunk_index == 0:
                # First chunk MUST be JSON (0x4E4F534A / b"JSON")
                if chunk_type != b"JSON":
                    res.add_error(f"First chunk must be JSON, found: {chunk_type!r}")
                    break
                try:
                    json_str = chunk_bytes.decode("utf-8").strip()
                    json_data = json.loads(json_str)
                except Exception as e:
                    res.add_error(f"Failed to decode or parse glTF JSON chunk: {e}")
                    break
            elif chunk_index == 1:
                # Second chunk is typically BIN (0x004E4942 / b"BIN\x00")
                if chunk_type not in (b"BIN\x00", b"BIN "):
                    res.add_warning(f"Second chunk has non-standard type: {chunk_type!r}")
                res.set_metric("bin_chunk_bytes", chunk_len)
                bin_data = chunk_bytes

            chunk_index += 1

    if json_data is None:
        res.add_error("glTF structure missing valid JSON content.")
        return res

    # Inspect JSON scene structure
    asset_info = json_data.get("asset", {})
    res.set_metric("generator", asset_info.get("generator", "Unknown"))

    meshes = json_data.get("meshes", [])
    materials = json_data.get("materials", [])
    accessors = json_data.get("accessors", [])

    res.set_metric("mesh_count", len(meshes))
    res.set_metric("material_count", len(materials))

    if check_pbr_variation:
        flat_pbr_count = 0
        for m_idx, mat in enumerate(materials):
            mat_name = mat.get("name", f"material_{m_idx}")
            pbr = mat.get("pbrMetallicRoughness", {})
            exts = mat.get("extensions", {})
            emissive = mat.get("emissiveFactor", [0, 0, 0])
            is_unlit_or_glass = (
                "KHR_materials_unlit" in exts
                or "KHR_materials_transmission" in exts
                or (isinstance(emissive, list) and any(v > 0.5 for v in emissive))
            )
            has_variation = bool(
                pbr.get("metallicRoughnessTexture")
                or mat.get("normalTexture")
                or mat.get("occlusionTexture")
            )
            if not is_unlit_or_glass and not has_variation:
                flat_pbr_count += 1
                res.add_warning(
                    f"Material '{mat_name}' has flat scalar PBR values with no metallicRoughnessTexture, "
                    f"normalTexture, or occlusionTexture (plastic AI look risk)."
                )
        res.set_metric("flat_pbr_materials", flat_pbr_count)

    # Calculate total triangle count & optionally verify closed-mesh winding
    total_tris = 0
    inverted_primitives = 0
    for m_idx, mesh in enumerate(meshes):
        mesh_name = mesh.get("name", f"mesh_{m_idx}")
        for p_idx, prim in enumerate(mesh.get("primitives", [])):
            indices_idx = prim.get("indices")
            pos_idx = prim.get("attributes", {}).get("POSITION")
            if indices_idx is not None and indices_idx < len(accessors):
                acc = accessors[indices_idx]
                count = acc.get("count", 0)
                total_tris += count // 3
            elif pos_idx is not None and pos_idx < len(accessors):
                acc = accessors[pos_idx]
                count = acc.get("count", 0)
                total_tris += count // 3

            # Winding check when raw binary geometry is present
            if check_winding and bin_data and pos_idx is not None and prim.get("mode", 4) == 4:
                positions = _read_glb_accessor(json_data, bin_data, pos_idx)
                if positions:
                    if indices_idx is not None:
                        idx_raw = _read_glb_accessor(json_data, bin_data, indices_idx)
                        indices = [int(x[0]) for x in idx_raw] if idx_raw else []
                    else:
                        indices = list(range(len(positions)))
                    is_closed, signed_vol = _check_glb_winding(positions, indices)
                    if is_closed and signed_vol < -1e-7:
                        inverted_primitives += 1
                        res.add_error(
                            f"Inverted winding on '{mesh_name}' primitive {p_idx} "
                            f"(closed signed_volume={signed_vol:.6f} < 0). Flip face normals outward."
                        )

    res.set_metric("total_triangle_count", total_tris)
    if check_winding and bin_data:
        res.set_metric("inverted_winding_primitives", inverted_primitives)

    # Chirality check on named node pairs (`-l`/`-r`, `_l`/`_r`, `.l`/`.r`)
    if check_chirality:
        nodes = json_data.get("nodes", [])
        chirality_entries: List[Tuple[str, Tuple[float, float, float], Tuple[float, float, float]]] = []
        for node in nodes:
            name = node.get("name")
            trans = node.get("translation")
            if name and isinstance(trans, list) and len(trans) == 3:
                scale = tuple(node.get("scale", [1.0, 1.0, 1.0]))
                chirality_entries.append((name, (float(trans[0]), float(trans[1]), float(trans[2])), scale))
        for err in _check_chirality_pairs(chirality_entries):
            res.add_error(err)

    # Optional orientation metadata verification (5-view vision check contract)
    if orientation_meta:
        if not os.path.exists(orientation_meta):
            res.add_error(f"Orientation metadata file not found: {orientation_meta}")
        else:
            try:
                with open(orientation_meta, "r", encoding="utf-8") as mf:
                    meta = json.load(mf)
                valid_axes = {"+x", "-x", "+y", "-y", "+z", "-z"}
                fwd = str(meta.get("forward_axis", "")).lower()
                verified_by = meta.get("verified_by", "")
                scale_m = meta.get("scale_hint_metres")
                if fwd not in valid_axes:
                    res.add_error(f"Orientation metadata missing valid forward_axis ({sorted(valid_axes)}), got: {fwd!r}")
                if not verified_by:
                    res.add_error("Orientation metadata missing verified_by (expected 'agent_vision' or 'spec').")
                if scale_m is not None and (not isinstance(scale_m, (int, float)) or scale_m <= 0):
                    res.add_error(f"Orientation metadata scale_hint_metres must be positive, got: {scale_m!r}")
                res.set_metric("orientation_forward_axis", fwd)
                res.set_metric("orientation_verified_by", verified_by)
            except Exception as exc:
                res.add_error(f"Failed to parse orientation metadata '{orientation_meta}': {exc}")

    if max_tris and total_tris > max_tris:
        res.add_error(f"glTF triangle count ({total_tris}) exceeds limit ({max_tris}).")

    if len(meshes) == 0:
        res.add_error("glTF contains 0 meshes.")

    # Rigged / Skinned GLB verification (skins, JOINTS_0/WEIGHTS_0, normalized <=4 weights, valid joint bounds)
    if rigged:
        skins = json_data.get("skins", [])
        nodes = json_data.get("nodes", [])
        res.set_metric("skin_count", len(skins))
        if not skins:
            res.add_error("Rigged glTF contains 0 skins (missing armature/skeleton export).")
        else:
            total_joints = sum(len(s.get("joints", [])) for s in skins)
            res.set_metric("joint_count", total_joints)
            for s_idx, skin in enumerate(skins):
                joints = skin.get("joints", [])
                if not joints:
                    res.add_error(f"Skin {s_idx} has 0 joints.")
                ibm_idx = skin.get("inverseBindMatrices")
                if ibm_idx is not None and ibm_idx < len(accessors):
                    ibm_count = accessors[ibm_idx].get("count", 0)
                    if ibm_count != len(joints):
                        res.add_error(
                            f"Skin {s_idx} inverseBindMatrices count ({ibm_count}) != joint count ({len(joints)})."
                        )

            skinned_mesh_to_joint_count: Dict[int, int] = {}
            for node in nodes:
                if "skin" in node and "mesh" in node:
                    s_idx = node["skin"]
                    m_idx = node["mesh"]
                    if 0 <= s_idx < len(skins):
                        skinned_mesh_to_joint_count[m_idx] = len(skins[s_idx].get("joints", []))
            if not skinned_mesh_to_joint_count and meshes:
                # Fallback if node binding omitted in minimal test fixtures: check all meshes against skin 0
                skinned_mesh_to_joint_count = {i: len(skins[0].get("joints", [])) for i in range(len(meshes))}

            for m_idx, joint_count in skinned_mesh_to_joint_count.items():
                if m_idx >= len(meshes):
                    continue
                mesh = meshes[m_idx]
                mesh_name = mesh.get("name", f"mesh_{m_idx}")
                for p_idx, prim in enumerate(mesh.get("primitives", [])):
                    attrs = prim.get("attributes", {})
                    j0_idx = attrs.get("JOINTS_0")
                    w0_idx = attrs.get("WEIGHTS_0")
                    w1_idx = attrs.get("WEIGHTS_1")
                    if j0_idx is None or w0_idx is None:
                        res.add_error(
                            f"Skinned mesh '{mesh_name}' primitive {p_idx} is missing JOINTS_0 or WEIGHTS_0 attributes."
                        )
                        continue
                    if not bin_data:
                        continue
                    weights0 = _read_glb_accessor(json_data, bin_data, w0_idx)
                    joints0 = _read_glb_accessor(json_data, bin_data, j0_idx)
                    weights1 = _read_glb_accessor(json_data, bin_data, w1_idx) if w1_idx is not None else None
                    if weights0:
                        # Normalize integer-encoded glTF weights (UNSIGNED_BYTE / UNSIGNED_SHORT)
                        w0_comp = accessors[w0_idx].get("componentType")
                        w0_scale = 255.0 if w0_comp == 5121 else (65535.0 if w0_comp == 5123 else 1.0)
                        w1_scale = 1.0
                        if weights1 is not None and w1_idx is not None:
                            w1_comp = accessors[w1_idx].get("componentType")
                            w1_scale = 255.0 if w1_comp == 5121 else (65535.0 if w1_comp == 5123 else 1.0)
                        combined_weights: List[List[float]] = []
                        for vi, row in enumerate(weights0):
                            w_list = [float(x) / w0_scale for x in row]
                            if weights1 is not None and vi < len(weights1):
                                w_list.extend(float(x) / w1_scale for x in weights1[vi])
                            combined_weights.append(w_list)
                        wstats = _validate_vertex_weights(combined_weights, max_influences=max_influences)
                        res.set_metric("unskinned_vertices", wstats["unskinned_vertices"])
                        res.set_metric("over_influence_limit_vertices", wstats["over_influence_limit_vertices"])
                        res.set_metric("unnormalized_vertices", wstats["unnormalized_vertices"])
                        res.set_metric("max_influences_per_vertex", wstats["max_influences_per_vertex"])
                        if wstats["unskinned_vertices"] > 0:
                            res.add_error(
                                f"Skinned mesh '{mesh_name}' primitive {p_idx} has {wstats['unskinned_vertices']} "
                                f"unskinned (zero-weight) vertices."
                            )
                        if wstats["over_influence_limit_vertices"] > 0:
                            res.add_error(
                                f"Skinned mesh '{mesh_name}' primitive {p_idx} has {wstats['over_influence_limit_vertices']} "
                                f"vertices exceeding {max_influences} bone influences."
                            )
                        if wstats["unnormalized_vertices"] > 0:
                            res.add_error(
                                f"Skinned mesh '{mesh_name}' primitive {p_idx} has {wstats['unnormalized_vertices']} "
                                f"vertices with unnormalized weights (sum != 1.0)."
                            )
                    if joints0 and weights0 and joint_count > 0:
                        oob_joints = 0
                        for j_row, w_row in zip(joints0, weights0):
                            for j_val, w_val in zip(j_row, w_row):
                                if w_val > 1e-4 and (int(j_val) < 0 or int(j_val) >= joint_count):
                                    oob_joints += 1
                        if oob_joints > 0:
                            res.add_error(
                                f"Skinned mesh '{mesh_name}' primitive {p_idx} has {oob_joints} "
                                f"out-of-bounds joint indices (>= {joint_count})."
                            )

    if foliage:
        has_wind_vc = False
        has_uvs = False
        for mesh in meshes:
            for prim in mesh.get("primitives", []):
                attrs = prim.get("attributes", {})
                if any(k.startswith("COLOR_") or k.upper() in ("_VC_WIND", "VC_WIND") for k in attrs):
                    has_wind_vc = True
                if any(k.startswith("TEXCOORD_") for k in attrs):
                    has_uvs = True
        res.set_metric("has_wind_vertex_colors", has_wind_vc)
        res.set_metric("has_uv_coordinates", has_uvs)
        if not has_wind_vc:
            res.add_warning(
                "Foliage GLB lacks vertex color attributes (COLOR_0 / VC_Wind) for hierarchical wind shaders."
            )
        if not has_uvs:
            res.add_error("Foliage GLB lacks TEXCOORD_0 UV coordinates required for leaf alpha cards.")

    return res


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic 3D DCC and glTF Asset Validator for SeikoClaw"
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=None,
        help="Path to .glb/.gltf file to validate (or omit if running inside live Blender scene)"
    )
    parser.add_argument(
        "--max-tris",
        type=int,
        default=None,
        help="Maximum allowable triangle budget"
    )
    parser.add_argument(
        "--allow-scale",
        action="store_true",
        help="Allow unapplied scale (default: False)"
    )
    parser.add_argument(
        "--allow-rotation",
        action="store_true",
        help="Allow non-zero rotation (default: False)"
    )
    parser.add_argument(
        "--no-ngons",
        action="store_true",
        help="Fail if n-gons (> 4 vertices) are present"
    )
    parser.add_argument(
        "--skip-winding",
        action="store_true",
        help="Skip closed-mesh face winding / signed-volume check"
    )
    parser.add_argument(
        "--skip-chirality",
        action="store_true",
        help="Skip left/right pair chirality mirror check"
    )
    parser.add_argument(
        "--orientation-meta",
        default=None,
        help="Optional path to assets/metadata/<asset>.json to validate forward_axis and verified_by"
    )
    parser.add_argument(
        "--rigged",
        action="store_true",
        help="Enforce rigging & deformation checks (quad ratio, 0 n-gons, skins/weights <=4 influences, 0 unskinned verts)"
    )
    parser.add_argument(
        "--min-quad-ratio",
        type=float,
        default=0.85,
        help="Minimum quad face ratio for rigged meshes in live Blender validation (default: 0.85)"
    )
    parser.add_argument(
        "--max-influences",
        type=int,
        default=4,
        help="Maximum bone influences per vertex for rigged meshes (default: 4)"
    )
    parser.add_argument(
        "--check-pbr-variation",
        action="store_true",
        help="Warn if non-glass/non-emissive PBR materials lack roughness/normal/AO variation maps (anti-plastic check)"
    )
    parser.add_argument(
        "--foliage",
        action="store_true",
        help="Foliage-aware validation: allows open alpha-card leaf meshes while checking VC_Wind vertex colors, UVs, and grounding"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Force JSON output to stdout"
    )

    args = parser.parse_args()

    # Mode 1: File validation (.glb / .gltf)
    if args.target:
        if args.target.lower().endswith(".glb") or args.target.lower().endswith(".gltf"):
            report = validate_glb_file(
                args.target,
                max_tris=args.max_tris,
                check_winding=not args.skip_winding,
                check_chirality=not args.skip_chirality,
                orientation_meta=args.orientation_meta,
                rigged=args.rigged,
                max_influences=args.max_influences,
                check_pbr_variation=args.check_pbr_variation,
                foliage=args.foliage,
            )
            print(report.to_json())
            return 0 if report.passed else 1
        else:
            print(json.dumps({"status": "FAIL", "error": f"Unsupported target format: {args.target}"}))
            return 1

    # Mode 2: Live Scene validation (Inside Blender)
    if HAS_BPY:
        scene_report = validate_active_scene(
            max_tris=args.max_tris,
            allow_unapplied_scale=args.allow_scale,
            allow_unapplied_rotation=args.allow_rotation,
            no_ngons=args.no_ngons,
            check_winding=not args.skip_winding,
            check_chirality=not args.skip_chirality,
            rigged=args.rigged,
            min_quad_ratio=args.min_quad_ratio,
            max_influences=args.max_influences,
            check_pbr_variation=args.check_pbr_variation,
            foliage=args.foliage,
        )
        print(json.dumps(scene_report, indent=2))
        return 0 if scene_report["passed"] else 1

    # Neither file nor bpy available
    parser.print_help()
    print("\n[ERROR] No file specified and bpy is not available outside Blender.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
