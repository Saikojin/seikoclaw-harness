#!/usr/bin/env python3
"""
procedural_foliage.py - Zero-Dependency Parametric Plant & Tree Generator for Blender + Unreal

Clean-room implementation of the Weber & Penn (1995) SIGGRAPH parametric tree synthesis model
and 3D turtle branching kinematics, upgraded for modern game-engine production (Blender 4.2+/5.x
and Unreal Engine 5.5-5.8):

- 10 botanical species presets (deciduous trees, conifers, birch, weeping willow, palm, bamboo,
  stylized hero tree, woodland shrub, forest fern, meadow grass clump).
- Game-ready crossed/cupped leaf-card clusters (avoiding 50k+ single-leaf polygon bloat),
  with optional grass/frond blades or stylized low-poly canopy clusters.
- 4-channel hierarchical wind vertex colors (`VC_Wind` RGBA):
    R = Trunk sway weight (0 at ground roots -> 1 at crown top)
    G = Branch bend weight & per-limb phase offset
    B = Leaf micro-flutter weight (0 at card stem base -> 1 at outer leaf tips)
    A = Canopy Ambient Occlusion (0.25 inner crown -> 1.0 sunlit outer shell)
- Radial / hemispherical custom split normals on foliage cards for cohesive canopy shading.
- Automatic LOD0..LOD3 chain (including card inflation on distant LODs + cross-plane billboard
  impostor) and trunk-only convex collision proxy (`UCX_SM_<Name>_01`).
- Emits `<name>.plant.json` cross-engine manifest consumed by Unreal PCG / FoliageType Python scripts.

Works in two modes:
1. Pure Python (outside Blender): deterministic skeleton synthesis, LOD/budget planning,
   wind & normal verification, and `.plant.json` manifest generation.
2. Live Blender (`bpy` / `bmesh`): constructs multi-LOD meshes, PBR bark & translucent foliage
   materials, `VC_Wind` color attributes, custom radial normals, `UCX_` collision, and FBX/GLB export.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import bmesh
    import bpy
    import mathutils

    HAS_BPY = True
except ImportError:
    HAS_BPY = False


# ---------------------------------------------------------------------------
# Pure-Python 3D Vector & Turtle Math (Zero External Dependencies)
# ---------------------------------------------------------------------------

Vec3 = Tuple[float, float, float]
RGBA = Tuple[float, float, float, float]

GOLDEN_ANGLE_DEG = 137.50776405003785

WIND_VERTEX_COLOR_CONTRACT: Dict[str, str] = {
    "attribute_name": "VC_Wind",
    "R": "Trunk macro sway weight: clamp((z / tree_height)^1.5, 0..1), 0 at roots",
    "G": "Branch secondary bend + per-limb phase offset (0 on trunk, 0.2..1.0 on branches/leaves)",
    "B": "Leaf micro-flutter weight (0 on wood and card stem base -> 1.0 at outer leaf tips)",
    "A": "Canopy Ambient Occlusion (0.25 deep interior -> 1.0 sunlit outer crown)",
}


def v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def v_len(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def v_norm(a: Vec3, fallback: Vec3 = (0.0, 0.0, 1.0)) -> Vec3:
    length = v_len(a)
    if length < 1e-8:
        return fallback
    inv = 1.0 / length
    return (a[0] * inv, a[1] * inv, a[2] * inv)


def v_lerp(a: Vec3, b: Vec3, t: float) -> Vec3:
    inv = 1.0 - t
    return (a[0] * inv + b[0] * t, a[1] * inv + b[1] * t, a[2] * inv + b[2] * t)


def clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, val))


def rotate_around_axis(vec: Vec3, axis: Vec3, angle_rad: float) -> Vec3:
    """Rodrigues' rotation formula for rotating `vec` around unit `axis` by `angle_rad`."""
    k = v_norm(axis)
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    k_dot_v = v_dot(k, vec)
    k_cross_v = v_cross(k, vec)
    return (
        vec[0] * c + k_cross_v[0] * s + k[0] * k_dot_v * (1.0 - c),
        vec[1] * c + k_cross_v[1] * s + k[1] * k_dot_v * (1.0 - c),
        vec[2] * c + k_cross_v[2] * s + k[2] * k_dot_v * (1.0 - c),
    )


class Turtle3D:
    """Orthonormal 3D turtle frame for parametric botanical stem growth."""

    __slots__ = ("pos", "heading", "right")

    def __init__(
        self,
        pos: Vec3 = (0.0, 0.0, 0.0),
        heading: Vec3 = (0.0, 0.0, 1.0),
        right: Vec3 = (1.0, 0.0, 0.0),
    ) -> None:
        self.pos: Vec3 = pos
        self.heading: Vec3 = v_norm(heading, (0.0, 0.0, 1.0))
        # Re-orthogonalize right against heading
        proj = v_dot(right, self.heading)
        ortho = v_sub(right, v_scale(self.heading, proj))
        if v_len(ortho) < 1e-6:
            ref = (0.0, 1.0, 0.0) if abs(self.heading[0]) > 0.9 else (1.0, 0.0, 0.0)
            ortho = v_cross(ref, self.heading)
        self.right: Vec3 = v_norm(ortho, (1.0, 0.0, 0.0))

    @property
    def up(self) -> Vec3:
        return v_norm(v_cross(self.heading, self.right), (0.0, 1.0, 0.0))

    def clone(self) -> "Turtle3D":
        return Turtle3D(self.pos, self.heading, self.right)

    def pitch_down(self, angle_deg: float) -> None:
        """Pitch heading away from +up (downward around `right` axis)."""
        rad = math.radians(angle_deg)
        self.heading = v_norm(rotate_around_axis(self.heading, self.right, -rad))

    def yaw(self, angle_deg: float) -> None:
        """Turn around local `up` axis."""
        axis = self.up
        rad = math.radians(angle_deg)
        self.heading = v_norm(rotate_around_axis(self.heading, axis, rad))
        self.right = v_norm(rotate_around_axis(self.right, axis, rad))

    def roll(self, angle_deg: float) -> None:
        """Roll local frame around current `heading` axis."""
        rad = math.radians(angle_deg)
        self.right = v_norm(rotate_around_axis(self.right, self.heading, rad))

    def move(self, distance: float) -> Vec3:
        self.pos = v_add(self.pos, v_scale(self.heading, distance))
        return self.pos

    def apply_tropism(self, tropism_vec: Vec3, scale_deg: float = 12.0) -> None:
        """Bend heading smoothly toward `tropism_vec` (phototropism / gravitropism)."""
        axis = v_cross(self.heading, tropism_vec)
        mag = v_len(axis)
        if mag < 1e-6:
            return
        angle_rad = math.radians(min(35.0, scale_deg * mag))
        self.heading = v_norm(rotate_around_axis(self.heading, axis, angle_rad))
        self.right = v_norm(rotate_around_axis(self.right, axis, angle_rad))


# ---------------------------------------------------------------------------
# Weber & Penn (1995) Crown Shape Envelopes & Species Parameter Model
# ---------------------------------------------------------------------------

CROWN_SHAPES: Dict[int, str] = {
    0: "conical",
    1: "spherical",
    2: "hemispherical",
    3: "cylindrical",
    4: "tapered_cylindrical",
    5: "flame",
    6: "inverse_conical",
    7: "tend_flame",
}


def shape_ratio(shape_id: int, ratio: float) -> float:
    """
    Weber & Penn (1995) normalized branch length multiplier along the trunk crown.
    `ratio` is 0.0 at crown top and 1.0 at the base of the crown (`base_size`),
    or inverted depending on caller convention; here `ratio` in [0, 1] measures
    normalized distance downward from apex (0 = tip, 1 = base of crown).
    """
    r = clamp(ratio, 0.0, 1.0)
    if shape_id == 0:  # Conical (firs, spruces)
        return 0.2 + 0.8 * r
    if shape_id == 1:  # Spherical (classic deciduous)
        return 0.2 + 0.8 * math.sin(math.pi * r)
    if shape_id == 2:  # Hemispherical (spreading oaks, shrubs)
        return 0.2 + 0.8 * math.sin(0.5 * math.pi * r)
    if shape_id == 3:  # Cylindrical (palms, bamboo)
        return 1.0
    if shape_id == 4:  # Tapered cylindrical (pines, larches)
        return 0.5 + 0.5 * r
    if shape_id == 5:  # Flame (cypress, poplar)
        return (r / 0.7) if r <= 0.7 else ((1.0 - r) / 0.3)
    if shape_id == 6:  # Inverse conical (acacia / umbrella)
        return 1.0 - 0.8 * r
    if shape_id == 7:  # Tend flame (birch, aspen)
        return (0.5 + 0.5 * (r / 0.7)) if r <= 0.7 else (0.5 + 0.5 * ((1.0 - r) / 0.3))
    return 0.5


@dataclass
class PlantSpeciesSpec:
    """Parametric botanical specification grounded in Weber & Penn + game foliage budgets."""

    id: str
    display_name: str
    category: str  # "tree" | "shrub" | "palm" | "bamboo" | "fern" | "grass"
    shape: int  # 0..7 Weber & Penn crown silhouette
    height_m: float
    height_variation: float
    levels: int  # 1..3 branching recursion levels
    trunk_ratio: float  # trunk radius / height
    ratio_power: float  # child radius falloff exponent
    root_flare: float  # exponential trunk base flare multiplier
    base_size: float  # fraction of trunk bare below crown (0.0..0.95)
    stem_count: int = 1  # >1 for multi-stem clumps (bamboo, shrubs, birch clumps)
    # Per-level arrays (index 0 = trunk, 1 = primary boughs, 2 = secondary twigs)
    branch_counts: Tuple[int, int, int] = (1, 14, 6)
    branch_mode: str = "alternate"  # "alternate" | "whorled" | "fan" | "rosette"
    length_ratio: Tuple[float, float, float] = (1.0, 0.45, 0.55)
    down_angle: Tuple[float, float, float] = (0.0, 52.0, 42.0)
    down_angle_var: Tuple[float, float, float] = (0.0, 12.0, 10.0)
    rotate_angle: Tuple[float, float, float] = (0.0, GOLDEN_ANGLE_DEG, GOLDEN_ANGLE_DEG)
    curve_deg: Tuple[float, float, float] = (6.0, -20.0, -15.0)
    curve_back_deg: Tuple[float, float, float] = (0.0, 18.0, 0.0)
    curve_res: Tuple[int, int, int] = (6, 5, 3)
    taper: Tuple[float, float, float] = (0.85, 0.9, 0.95)
    tropism: Vec3 = (0.0, 0.0, 0.25)
    # Foliage / card configuration
    leaf_mode: str = "crossed_cards"  # "crossed_cards" | "cards" | "blades" | "stylized_clusters"
    cards_per_twig: int = 4
    card_size_m: float = 0.75
    card_aspect: float = 1.0  # width / length
    card_cup_depth: float = 0.12
    normal_radial_blend: float = 0.78
    bark_color: Tuple[float, float, float] = (0.18, 0.13, 0.09)
    leaf_color: Tuple[float, float, float] = (0.16, 0.34, 0.11)
    leaf_tip_color: Tuple[float, float, float] = (0.30, 0.48, 0.14)
    # Unreal Engine PCG / FoliageType defaults
    ue_cull_start_cm: int = 8000
    ue_cull_end_cm: int = 14000
    ue_wpo_disable_cm: int = 3500
    ue_max_slope_deg: float = 35.0
    ue_align_to_normal: bool = False
    ue_scale_range: Tuple[float, float] = (0.82, 1.22)
    ue_lod0_tri_budget: int = 12000


SPECIES_PRESETS: Dict[str, PlantSpeciesSpec] = {
    "broadleaf_oak": PlantSpeciesSpec(
        id="broadleaf_oak",
        display_name="Broadleaf Oak",
        category="tree",
        shape=2,  # hemispherical
        height_m=9.5,
        height_variation=1.5,
        levels=3,
        trunk_ratio=0.042,
        ratio_power=1.22,
        root_flare=0.75,
        base_size=0.28,
        branch_counts=(1, 14, 7),
        branch_mode="alternate",
        length_ratio=(1.0, 0.52, 0.52),
        down_angle=(0.0, 48.0, 40.0),
        down_angle_var=(0.0, 14.0, 12.0),
        rotate_angle=(0.0, 137.5, 137.5),
        curve_deg=(8.0, 26.0, -10.0),
        curve_back_deg=(0.0, -34.0, 14.0),
        curve_res=(6, 5, 3),
        taper=(0.82, 0.88, 0.95),
        tropism=(0.0, 0.0, 0.35),
        leaf_mode="crossed_cards",
        cards_per_twig=4,
        card_size_m=1.15,
        card_aspect=1.05,
        bark_color=(0.17, 0.13, 0.10),
        leaf_color=(0.13, 0.30, 0.09),
        leaf_tip_color=(0.26, 0.44, 0.13),
        ue_cull_start_cm=10000,
        ue_cull_end_cm=18000,
        ue_wpo_disable_cm=4000,
        ue_lod0_tri_budget=14000,
    ),
    "conifer_fir": PlantSpeciesSpec(
        id="conifer_fir",
        display_name="Conifer Douglas Fir",
        category="tree",
        shape=0,  # conical
        height_m=14.0,
        height_variation=2.5,
        levels=3,
        trunk_ratio=0.026,
        ratio_power=1.25,
        root_flare=0.55,
        base_size=0.18,
        branch_counts=(1, 28, 5),
        branch_mode="whorled",
        length_ratio=(1.0, 0.24, 0.45),
        down_angle=(0.0, 88.0, 44.0),
        down_angle_var=(0.0, 12.0, 10.0),
        rotate_angle=(0.0, 72.0, 137.5),
        curve_deg=(2.0, 20.0, -8.0),
        curve_back_deg=(0.0, -30.0, 0.0),
        curve_res=(6, 4, 2),
        taper=(0.95, 0.92, 0.95),
        tropism=(0.0, 0.0, 0.15),
        leaf_mode="crossed_cards",
        cards_per_twig=3,
        card_size_m=0.85,
        card_aspect=0.75,
        bark_color=(0.16, 0.11, 0.08),
        leaf_color=(0.07, 0.20, 0.09),
        leaf_tip_color=(0.14, 0.30, 0.13),
        ue_cull_start_cm=12000,
        ue_cull_end_cm=22000,
        ue_wpo_disable_cm=4500,
        ue_lod0_tri_budget=14000,
    ),
    "silver_birch": PlantSpeciesSpec(
        id="silver_birch",
        display_name="Silver Birch",
        category="tree",
        shape=7,  # tend flame
        height_m=10.5,
        height_variation=1.8,
        levels=3,
        trunk_ratio=0.022,
        ratio_power=1.3,
        root_flare=0.35,
        base_size=0.30,
        stem_count=2,
        branch_counts=(2, 16, 5),
        branch_mode="alternate",
        length_ratio=(1.0, 0.32, 0.48),
        down_angle=(0.0, 44.0, 52.0),
        down_angle_var=(0.0, 10.0, 12.0),
        rotate_angle=(0.0, 137.5, 137.5),
        curve_deg=(10.0, -18.0, 26.0),
        curve_back_deg=(-8.0, 16.0, 0.0),
        curve_res=(7, 4, 3),
        taper=(0.90, 0.90, 0.95),
        tropism=(0.0, 0.0, -0.15),
        leaf_mode="crossed_cards",
        cards_per_twig=4,
        card_size_m=0.80,
        card_aspect=0.95,
        bark_color=(0.76, 0.74, 0.70),
        leaf_color=(0.24, 0.42, 0.12),
        leaf_tip_color=(0.45, 0.56, 0.16),
        ue_cull_start_cm=9000,
        ue_cull_end_cm=16000,
        ue_wpo_disable_cm=3500,
        ue_lod0_tri_budget=12000,
    ),
    "weeping_willow": PlantSpeciesSpec(
        id="weeping_willow",
        display_name="Weeping Willow",
        category="tree",
        shape=1,  # spherical
        height_m=10.0,
        height_variation=1.5,
        levels=3,
        trunk_ratio=0.048,
        ratio_power=1.25,
        root_flare=0.80,
        base_size=0.25,
        branch_counts=(1, 14, 9),
        branch_mode="alternate",
        length_ratio=(1.0, 0.55, 0.68),
        down_angle=(0.0, 42.0, 72.0),
        down_angle_var=(0.0, 12.0, 16.0),
        rotate_angle=(0.0, 137.5, 137.5),
        curve_deg=(12.0, 35.0, 55.0),
        curve_back_deg=(0.0, 30.0, 15.0),
        curve_res=(6, 5, 4),
        taper=(0.82, 0.88, 0.96),
        tropism=(0.0, 0.0, -0.85),
        leaf_mode="cards",
        cards_per_twig=5,
        card_size_m=0.95,
        card_aspect=0.38,
        bark_color=(0.19, 0.15, 0.11),
        leaf_color=(0.20, 0.38, 0.14),
        leaf_tip_color=(0.35, 0.52, 0.18),
        ue_cull_start_cm=10000,
        ue_cull_end_cm=17000,
        ue_wpo_disable_cm=4000,
        ue_lod0_tri_budget=14000,
    ),
    "tropical_palm": PlantSpeciesSpec(
        id="tropical_palm",
        display_name="Tropical Coconut Palm",
        category="palm",
        shape=3,  # cylindrical
        height_m=11.0,
        height_variation=2.0,
        levels=2,
        trunk_ratio=0.024,
        ratio_power=1.6,
        root_flare=0.45,
        base_size=0.92,
        branch_counts=(1, 14, 0),
        branch_mode="fan",
        length_ratio=(1.0, 0.34, 0.0),
        down_angle=(0.0, 52.0, 0.0),
        down_angle_var=(0.0, 28.0, 0.0),
        rotate_angle=(0.0, 137.5, 0.0),
        curve_deg=(24.0, 62.0, 0.0),
        curve_back_deg=(-12.0, 18.0, 0.0),
        curve_res=(9, 6, 1),
        taper=(0.60, 0.95, 1.0),
        tropism=(0.0, 0.0, -0.45),
        leaf_mode="blades",
        cards_per_twig=8,
        card_size_m=0.85,
        card_aspect=0.22,
        bark_color=(0.30, 0.24, 0.17),
        leaf_color=(0.14, 0.36, 0.10),
        leaf_tip_color=(0.28, 0.49, 0.14),
        ue_cull_start_cm=11000,
        ue_cull_end_cm=20000,
        ue_wpo_disable_cm=4000,
        ue_lod0_tri_budget=8500,
    ),
    "bamboo_clump": PlantSpeciesSpec(
        id="bamboo_clump",
        display_name="Bamboo Culm Clump",
        category="bamboo",
        shape=3,
        height_m=7.5,
        height_variation=1.4,
        levels=2,
        trunk_ratio=0.011,
        ratio_power=1.4,
        root_flare=0.10,
        base_size=0.35,
        stem_count=7,
        branch_counts=(7, 10, 0),
        branch_mode="alternate",
        length_ratio=(1.0, 0.16, 0.0),
        down_angle=(0.0, 40.0, 0.0),
        down_angle_var=(0.0, 10.0, 0.0),
        rotate_angle=(0.0, 137.5, 0.0),
        curve_deg=(12.0, 18.0, 0.0),
        curve_back_deg=(6.0, 0.0, 0.0),
        curve_res=(8, 3, 1),
        taper=(0.70, 0.92, 1.0),
        tropism=(0.0, 0.0, -0.20),
        leaf_mode="cards",
        cards_per_twig=4,
        card_size_m=0.65,
        card_aspect=0.45,
        bark_color=(0.32, 0.44, 0.18),
        leaf_color=(0.18, 0.40, 0.12),
        leaf_tip_color=(0.32, 0.52, 0.16),
        ue_cull_start_cm=7000,
        ue_cull_end_cm=13000,
        ue_wpo_disable_cm=3000,
        ue_lod0_tri_budget=8000,
    ),
    "stylized_hero_tree": PlantSpeciesSpec(
        id="stylized_hero_tree",
        display_name="Stylized Hero Tree",
        category="tree",
        shape=1,  # spherical
        height_m=7.5,
        height_variation=1.0,
        levels=3,
        trunk_ratio=0.055,
        ratio_power=1.18,
        root_flare=0.95,
        base_size=0.32,
        branch_counts=(1, 9, 4),
        branch_mode="alternate",
        length_ratio=(1.0, 0.50, 0.48),
        down_angle=(0.0, 46.0, 38.0),
        down_angle_var=(0.0, 10.0, 10.0),
        rotate_angle=(0.0, 137.5, 137.5),
        curve_deg=(14.0, 22.0, -14.0),
        curve_back_deg=(-6.0, -28.0, 0.0),
        curve_res=(5, 4, 2),
        taper=(0.78, 0.85, 0.92),
        tropism=(0.0, 0.0, 0.40),
        leaf_mode="stylized_clusters",
        cards_per_twig=3,
        card_size_m=1.45,
        card_aspect=1.1,
        bark_color=(0.24, 0.16, 0.11),
        leaf_color=(0.15, 0.46, 0.18),
        leaf_tip_color=(0.38, 0.68, 0.20),
        ue_cull_start_cm=9000,
        ue_cull_end_cm=16000,
        ue_wpo_disable_cm=3500,
        ue_lod0_tri_budget=5500,
    ),
    "woodland_shrub": PlantSpeciesSpec(
        id="woodland_shrub",
        display_name="Woodland Shrub",
        category="shrub",
        shape=2,  # hemispherical
        height_m=1.6,
        height_variation=0.35,
        levels=2,
        trunk_ratio=0.035,
        ratio_power=1.2,
        root_flare=0.25,
        base_size=0.06,
        stem_count=5,
        branch_counts=(5, 8, 0),
        branch_mode="alternate",
        length_ratio=(1.0, 0.58, 0.0),
        down_angle=(0.0, 48.0, 0.0),
        down_angle_var=(0.0, 18.0, 0.0),
        rotate_angle=(0.0, 137.5, 0.0),
        curve_deg=(28.0, 22.0, 0.0),
        curve_back_deg=(-12.0, -10.0, 0.0),
        curve_res=(4, 3, 1),
        taper=(0.85, 0.90, 1.0),
        tropism=(0.0, 0.0, 0.20),
        leaf_mode="crossed_cards",
        cards_per_twig=4,
        card_size_m=0.52,
        card_aspect=1.05,
        bark_color=(0.20, 0.14, 0.09),
        leaf_color=(0.14, 0.32, 0.10),
        leaf_tip_color=(0.26, 0.45, 0.15),
        ue_cull_start_cm=4500,
        ue_cull_end_cm=8500,
        ue_wpo_disable_cm=2500,
        ue_max_slope_deg=42.0,
        ue_align_to_normal=True,
        ue_scale_range=(0.75, 1.35),
        ue_lod0_tri_budget=3000,
    ),
    "forest_fern": PlantSpeciesSpec(
        id="forest_fern",
        display_name="Forest Sword Fern",
        category="fern",
        shape=2,
        height_m=0.85,
        height_variation=0.18,
        levels=1,
        trunk_ratio=0.015,
        ratio_power=1.2,
        root_flare=0.0,
        base_size=0.0,
        stem_count=11,
        branch_counts=(11, 0, 0),
        branch_mode="rosette",
        length_ratio=(1.0, 0.0, 0.0),
        down_angle=(38.0, 0.0, 0.0),
        down_angle_var=(16.0, 0.0, 0.0),
        rotate_angle=(GOLDEN_ANGLE_DEG, 0.0, 0.0),
        curve_deg=(65.0, 0.0, 0.0),
        curve_back_deg=(20.0, 0.0, 0.0),
        curve_res=(5, 1, 1),
        taper=(0.95, 1.0, 1.0),
        tropism=(0.0, 0.0, -0.35),
        leaf_mode="blades",
        cards_per_twig=1,
        card_size_m=0.28,
        card_aspect=0.35,
        bark_color=(0.12, 0.28, 0.09),
        leaf_color=(0.14, 0.36, 0.11),
        leaf_tip_color=(0.28, 0.50, 0.16),
        ue_cull_start_cm=2500,
        ue_cull_end_cm=5000,
        ue_wpo_disable_cm=1800,
        ue_max_slope_deg=45.0,
        ue_align_to_normal=True,
        ue_scale_range=(0.70, 1.35),
        ue_lod0_tri_budget=1200,
    ),
    "meadow_grass_clump": PlantSpeciesSpec(
        id="meadow_grass_clump",
        display_name="Meadow Grass Clump",
        category="grass",
        shape=2,
        height_m=0.55,
        height_variation=0.14,
        levels=1,
        trunk_ratio=0.012,
        ratio_power=1.0,
        root_flare=0.0,
        base_size=0.0,
        stem_count=18,
        branch_counts=(18, 0, 0),
        branch_mode="rosette",
        length_ratio=(1.0, 0.0, 0.0),
        down_angle=(18.0, 0.0, 0.0),
        down_angle_var=(14.0, 0.0, 0.0),
        rotate_angle=(GOLDEN_ANGLE_DEG, 0.0, 0.0),
        curve_deg=(48.0, 0.0, 0.0),
        curve_back_deg=(15.0, 0.0, 0.0),
        curve_res=(4, 1, 1),
        taper=(1.0, 1.0, 1.0),
        tropism=(0.0, 0.0, -0.25),
        leaf_mode="blades",
        cards_per_twig=1,
        card_size_m=0.07,
        card_aspect=0.14,
        bark_color=(0.18, 0.34, 0.10),
        leaf_color=(0.16, 0.36, 0.09),
        leaf_tip_color=(0.44, 0.54, 0.16),
        ue_cull_start_cm=1800,
        ue_cull_end_cm=3800,
        ue_wpo_disable_cm=1500,
        ue_max_slope_deg=48.0,
        ue_align_to_normal=True,
        ue_scale_range=(0.65, 1.40),
        ue_lod0_tri_budget=600,
    ),
}


def list_species() -> List[str]:
    return sorted(SPECIES_PRESETS.keys())


def get_species_spec(species_id: str) -> PlantSpeciesSpec:
    if species_id not in SPECIES_PRESETS:
        raise ValueError(
            f"Unknown species '{species_id}'. Available presets: {', '.join(list_species())}"
        )
    return SPECIES_PRESETS[species_id]


# ---------------------------------------------------------------------------
# Pure-Python Skeleton & Foliage Anchor Synthesis
# ---------------------------------------------------------------------------

@dataclass
class BranchPolyline:
    branch_id: int
    depth: int
    parent_id: Optional[int]
    phase: float  # per-limb randomized wind phase [0..1]
    points: List[Vec3] = field(default_factory=list)
    radii: List[float] = field(default_factory=list)
    headings: List[Vec3] = field(default_factory=list)
    rights: List[Vec3] = field(default_factory=list)


@dataclass
class LeafAnchor:
    position: Vec3
    heading: Vec3
    right: Vec3
    scale: float
    depth: int
    branch_phase: float
    stem_t: float  # normalized distance along parent twig [0..1]


@dataclass
class PlantSkeleton:
    species: PlantSpeciesSpec
    seed: int
    target_height_m: float
    branches: List[BranchPolyline]
    leaf_anchors: List[LeafAnchor]
    crown_center: Vec3
    crown_radius_m: float
    actual_height_m: float
    trunk_base_radius_m: float


def compute_wind_vertex_color(
    pos: Vec3,
    tree_height: float,
    crown_center: Vec3,
    crown_radius: float,
    depth: int,
    branch_phase: float,
    leaf_flutter: float,
) -> RGBA:
    """
    Compute canonical 4-channel `VC_Wind` RGBA vertex color shared between Blender and Unreal:
    - R: Trunk macro sway weight (0 at roots -> 1 at crown apex)
    - G: Branch bend weight & limb phase offset
    - B: Leaf micro-flutter weight (0 on wood/stem base -> 1 at card tips)
    - A: Canopy Ambient Occlusion (0.25 inner crown -> 1.0 sunlit outer shell)
    """
    h = max(tree_height, 0.1)
    r_sway = clamp((max(0.0, pos[2]) / h) ** 1.5, 0.0, 1.0)
    if depth == 0 and leaf_flutter <= 0.0:
        g_branch = clamp(r_sway * 0.2, 0.0, 1.0)
    else:
        depth_weight = clamp(depth / 2.0, 0.25, 1.0)
        g_branch = clamp(depth_weight * 0.6 + branch_phase * 0.4, 0.0, 1.0)
    b_flutter = clamp(leaf_flutter, 0.0, 1.0)
    dist_from_crown = v_len(v_sub(pos, crown_center))
    ao_ratio = dist_from_crown / max(crown_radius, 0.25)
    a_ao = clamp(0.25 + 0.75 * ao_ratio, 0.25, 1.0)
    return (round(r_sway, 4), round(g_branch, 4), round(b_flutter, 4), round(a_ao, 4))


def compute_radial_canopy_normal(
    pos: Vec3,
    geo_normal: Vec3,
    crown_center: Vec3,
    blend: float = 0.78,
) -> Vec3:
    """
    Blend outward hemispherical canopy vector with geometric card normal so alpha cards
    shade as a unified soft volumetric crown instead of harsh intersecting cardboard planes.
    """
    outward = v_sub(pos, crown_center)
    # Slight upward lift prevents dark undersides on low canopy cards
    outward = (outward[0], outward[1], max(outward[2] + 0.15, -0.35))
    radial = v_norm(outward, (0.0, 0.0, 1.0))
    geo = v_norm(geo_normal, (0.0, 0.0, 1.0))
    if v_dot(geo, radial) < 0.0:
        geo = v_scale(geo, -1.0)
    return v_norm(v_lerp(geo, radial, clamp(blend, 0.0, 1.0)), (0.0, 0.0, 1.0))


def _grow_stem(
    rng: random.Random,
    spec: PlantSpeciesSpec,
    turtle: Turtle3D,
    depth: int,
    length: float,
    base_radius: float,
    parent_id: Optional[int],
    phase: float,
    branches_out: List[BranchPolyline],
    leaves_out: List[LeafAnchor],
) -> None:
    """Recursively grow a stem, child branches, and terminal foliage anchors."""
    d_idx = min(depth, 2)
    segs = max(2, spec.curve_res[d_idx])
    seg_len = length / segs
    taper = spec.taper[d_idx]

    branch_id = len(branches_out)
    poly = BranchPolyline(branch_id=branch_id, depth=depth, parent_id=parent_id, phase=phase)
    branches_out.append(poly)

    # Record root point with optional trunk flare
    flare_mult = (1.0 + spec.root_flare) if depth == 0 else 1.0
    poly.points.append(turtle.pos)
    poly.radii.append(max(0.004, base_radius * flare_mult))
    poly.headings.append(turtle.heading)
    poly.rights.append(turtle.right)

    curve_total = spec.curve_deg[d_idx]
    curve_back = spec.curve_back_deg[d_idx]

    for seg in range(1, segs + 1):
        t = seg / segs
        # Curvature with S-curve reversal on second half when curve_back != 0
        if abs(curve_back) > 1e-4:
            step_curve = (curve_total / (segs * 0.5)) if seg <= segs * 0.5 else (curve_back / (segs * 0.5))
        else:
            step_curve = curve_total / segs

        jitter_pitch = rng.uniform(-4.5, 4.5)
        jitter_yaw = rng.uniform(-6.0, 6.0)
        turtle.pitch_down(step_curve + jitter_pitch)
        turtle.yaw(jitter_yaw)
        if depth > 0 or spec.category in ("fern", "grass"):
            turtle.apply_tropism(spec.tropism, scale_deg=14.0 if depth >= 2 else 8.0)

        turtle.move(seg_len)

        # Radius tapering + smooth exponential flare decay near trunk base
        rad = base_radius * max(0.08, 1.0 - taper * t)
        if depth == 0 and spec.root_flare > 0.0 and t < 0.25:
            flare_t = (0.25 - t) / 0.25
            rad *= 1.0 + spec.root_flare * (flare_t ** 2)
        rad = max(0.003, rad)

        poly.points.append(turtle.pos)
        poly.radii.append(rad)
        poly.headings.append(turtle.heading)
        poly.rights.append(turtle.right)

    # Spawn child branches or terminal leaves
    is_leaf_level = (depth == spec.levels - 1) and (spec.category not in ("fern", "grass"))
    if depth < spec.levels - 1:
        next_d = depth + 1
        next_idx = min(next_d, 2)
        child_count = spec.branch_counts[next_idx]
        if child_count <= 0:
            return

        base_frac = spec.base_size if depth == 0 else 0.12
        rot_angle = rng.uniform(0.0, 360.0)

        for i in range(child_count):
            if spec.branch_mode == "fan":
                stem_t = rng.uniform(max(0.85, base_frac), 1.0)
                rot_angle = (i * (360.0 / max(1, child_count))) + rng.uniform(-8.0, 8.0)
            elif spec.branch_mode == "whorled" and depth == 0:
                whorls = max(3, child_count // 4)
                whorl_idx = i // 4
                in_whorl = i % 4
                stem_t = base_frac + (1.0 - base_frac) * (whorl_idx / max(1, whorls - 1))
                stem_t = clamp(stem_t + rng.uniform(-0.02, 0.02), base_frac, 0.98)
                rot_angle = (whorl_idx * 45.0) + (in_whorl * 90.0) + rng.uniform(-12.0, 12.0)
            else:
                frac = (i + 0.5) / child_count
                stem_t = base_frac + (1.0 - base_frac) * frac
                rot_angle = (rot_angle + spec.rotate_angle[next_idx] + rng.uniform(-14.0, 14.0)) % 360.0

            # Interpolate parent polyline at stem_t
            seg_f = stem_t * (len(poly.points) - 1)
            idx0 = min(len(poly.points) - 2, int(seg_f))
            local_t = seg_f - idx0
            attach_pos = v_lerp(poly.points[idx0], poly.points[idx0 + 1], local_t)
            attach_head = v_norm(v_lerp(poly.headings[idx0], poly.headings[idx0 + 1], local_t))
            attach_right = v_norm(v_lerp(poly.rights[idx0], poly.rights[idx0 + 1], local_t))
            parent_rad_here = poly.radii[idx0] * (1.0 - local_t) + poly.radii[idx0 + 1] * local_t

            # Child length modulated by Weber & Penn crown envelope at depth 1
            if next_d == 1:
                crown_ratio = clamp((1.0 - stem_t) / max(0.05, 1.0 - base_frac), 0.0, 1.0)
                # ratio = 1 at base of crown, 0 at apex
                env = shape_ratio(spec.shape, crown_ratio)
                child_len = length * spec.length_ratio[next_idx] * env * rng.uniform(0.85, 1.15)
            else:
                child_len = length * spec.length_ratio[next_idx] * (1.0 - 0.55 * stem_t) * rng.uniform(0.85, 1.15)

            if child_len < 0.05:
                continue

            child_rad = base_radius * ((child_len / max(length, 0.05)) ** spec.ratio_power)
            child_rad = clamp(child_rad, 0.004, parent_rad_here * 0.92)

            child_turtle = Turtle3D(attach_pos, attach_head, attach_right)
            child_turtle.roll(rot_angle)
            d_ang = spec.down_angle[next_idx] + rng.uniform(-spec.down_angle_var[next_idx], spec.down_angle_var[next_idx])
            if spec.branch_mode == "whorled" and next_d == 1:
                # Lower conifer branches droop slightly more than upper apex shoots
                d_ang += (1.0 - stem_t) * 16.0 - 8.0
            child_turtle.pitch_down(d_ang)

            child_phase = rng.random() if next_d == 1 else phase
            _grow_stem(
                rng=rng,
                spec=spec,
                turtle=child_turtle,
                depth=next_d,
                length=child_len,
                base_radius=child_rad,
                parent_id=branch_id,
                phase=child_phase,
                branches_out=branches_out,
                leaves_out=leaves_out,
            )

    if is_leaf_level or (spec.category in ("fern", "grass") and depth == 0):
        # Populate foliage card/frond anchors along outer half of terminal stems
        count = max(1, spec.cards_per_twig)
        if spec.category in ("fern", "grass"):
            # One blade/frond strip is generated directly along the polyline itself
            leaves_out.append(
                LeafAnchor(
                    position=poly.points[0],
                    heading=poly.headings[0],
                    right=poly.rights[0],
                    scale=spec.card_size_m,
                    depth=depth,
                    branch_phase=phase,
                    stem_t=1.0,
                )
            )
            return

        rot_l = rng.uniform(0.0, 360.0)
        for j in range(count):
            t_leaf = 0.30 + 0.70 * ((j + 0.5) / count)
            seg_f = t_leaf * (len(poly.points) - 1)
            idx0 = min(len(poly.points) - 2, int(seg_f))
            local_t = seg_f - idx0
            l_pos = v_lerp(poly.points[idx0], poly.points[idx0 + 1], local_t)
            l_head = v_norm(v_lerp(poly.headings[idx0], poly.headings[idx0 + 1], local_t))
            l_right = v_norm(v_lerp(poly.rights[idx0], poly.rights[idx0 + 1], local_t))
            lt = Turtle3D(l_pos, l_head, l_right)
            rot_l = (rot_l + GOLDEN_ANGLE_DEG) % 360.0
            lt.roll(rot_l)
            lt.pitch_down(rng.uniform(18.0, 52.0))
            leaves_out.append(
                LeafAnchor(
                    position=l_pos,
                    heading=lt.heading,
                    right=lt.right,
                    scale=spec.card_size_m * rng.uniform(0.82, 1.22),
                    depth=depth,
                    branch_phase=phase,
                    stem_t=t_leaf,
                )
            )


def generate_plant_skeleton(
    species_id: str,
    seed: int = 42,
    scale_override: Optional[float] = None,
) -> PlantSkeleton:
    """Deterministically synthesize a botanical skeleton & foliage anchor set."""
    spec = get_species_spec(species_id)
    rng = random.Random(seed)
    target_h = spec.height_m + rng.uniform(-spec.height_variation, spec.height_variation)
    if scale_override is not None and scale_override > 0:
        target_h *= scale_override
    target_h = max(0.15, target_h)

    branches: List[BranchPolyline] = []
    leaves: List[LeafAnchor] = []
    stem_count = max(1, spec.stem_count)

    for s_idx in range(stem_count):
        if stem_count == 1:
            start_pos: Vec3 = (0.0, 0.0, 0.0)
            init_roll = rng.uniform(0.0, 360.0)
            init_tilt = rng.uniform(0.0, 3.5)
        elif spec.branch_mode == "rosette":
            angle_deg = s_idx * GOLDEN_ANGLE_DEG + rng.uniform(-10.0, 10.0)
            rad_offset = rng.uniform(0.0, spec.card_size_m * 0.45)
            rad_a = math.radians(angle_deg)
            start_pos = (rad_offset * math.cos(rad_a), rad_offset * math.sin(rad_a), 0.0)
            init_roll = angle_deg
            init_tilt = spec.down_angle[0] + rng.uniform(-spec.down_angle_var[0], spec.down_angle_var[0])
        else:
            # Multi-stem clump (bamboo, birch clump, shrub)
            angle_deg = (s_idx * (360.0 / stem_count)) + rng.uniform(-18.0, 18.0)
            rad_offset = rng.uniform(0.06, 0.28) * max(0.4, target_h / 6.0)
            rad_a = math.radians(angle_deg)
            start_pos = (rad_offset * math.cos(rad_a), rad_offset * math.sin(rad_a), 0.0)
            init_roll = angle_deg
            init_tilt = rng.uniform(4.0, 18.0) if spec.category != "shrub" else rng.uniform(18.0, 42.0)

        stem_h = target_h * rng.uniform(0.84, 1.08)
        trunk_r = max(0.008, stem_h * spec.trunk_ratio)

        t = Turtle3D(pos=start_pos, heading=(0.0, 0.0, 1.0), right=(1.0, 0.0, 0.0))
        t.roll(init_roll)
        t.pitch_down(init_tilt)

        _grow_stem(
            rng=rng,
            spec=spec,
            turtle=t,
            depth=0,
            length=stem_h,
            base_radius=trunk_r,
            parent_id=None,
            phase=rng.random(),
            branches_out=branches,
            leaves_out=leaves,
        )

    # Compute crown bounding metrics
    all_pts = [p for b in branches for p in b.points]
    leaf_pts = [a.position for a in leaves] if leaves else all_pts
    min_z = min((p[2] for p in all_pts), default=0.0)
    max_z = max((p[2] for p in all_pts + leaf_pts), default=target_h)
    actual_height = max(0.1, max_z - min_z)

    cx = sum(p[0] for p in leaf_pts) / max(1, len(leaf_pts))
    cy = sum(p[1] for p in leaf_pts) / max(1, len(leaf_pts))
    cz = sum(p[2] for p in leaf_pts) / max(1, len(leaf_pts))
    crown_center = (cx, cy, cz)
    crown_radius = max(
        (v_len(v_sub(p, crown_center)) for p in leaf_pts),
        default=actual_height * 0.35,
    )
    crown_radius = max(0.2, crown_radius + spec.card_size_m * 0.5)
    trunk_base_r = max((b.radii[0] for b in branches if b.depth == 0 and b.radii), default=0.1)

    return PlantSkeleton(
        species=spec,
        seed=seed,
        target_height_m=target_h,
        branches=branches,
        leaf_anchors=leaves,
        crown_center=crown_center,
        crown_radius_m=crown_radius,
        actual_height_m=actual_height,
        trunk_base_radius_m=trunk_base_r,
    )


# ---------------------------------------------------------------------------
# LOD Planning & Cross-Engine Plant Manifest (`*.plant.json`)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LODProfile:
    level: int
    suffix: str
    max_branch_depth: int
    wood_ring_sides: Tuple[int, int, int]
    leaf_keep_ratio: float
    leaf_scale_inflation: float  # Inflate remaining cards on distant LODs so canopy stays lush
    is_impostor: bool = False
    ue_screen_size: float = 1.0


LOD_CHAIN: Tuple[LODProfile, ...] = (
    LODProfile(0, "LOD0", max_branch_depth=2, wood_ring_sides=(8, 6, 4), leaf_keep_ratio=1.00, leaf_scale_inflation=1.00, ue_screen_size=1.00),
    LODProfile(1, "LOD1", max_branch_depth=1, wood_ring_sides=(6, 4, 3), leaf_keep_ratio=0.58, leaf_scale_inflation=1.18, ue_screen_size=0.45),
    LODProfile(2, "LOD2", max_branch_depth=1, wood_ring_sides=(5, 3, 3), leaf_keep_ratio=0.30, leaf_scale_inflation=1.42, ue_screen_size=0.18),
    LODProfile(3, "LOD3", max_branch_depth=-1, wood_ring_sides=(0, 0, 0), leaf_keep_ratio=0.0, leaf_scale_inflation=1.0, is_impostor=True, ue_screen_size=0.06),
)


def estimate_lod_triangles(skeleton: PlantSkeleton, profile: LODProfile) -> Dict[str, int]:
    """Deterministically estimate wood + foliage triangle counts for a given LOD."""
    if profile.is_impostor:
        return {"wood_tris": 0, "foliage_tris": 4, "total_tris": 4}

    spec = skeleton.species
    wood_tris = 0
    if spec.category not in ("fern", "grass"):
        for br in skeleton.branches:
            if br.depth > profile.max_branch_depth:
                continue
            sides = profile.wood_ring_sides[min(br.depth, 2)]
            segs = max(1, len(br.points) - 1)
            # 2 tris per quad ring segment + end cap
            wood_tris += segs * sides * 2 + max(0, sides - 2)

    if spec.category in ("fern", "grass"):
        kept_blades = max(1, int(round(len(skeleton.branches) * profile.leaf_keep_ratio)))
        segs = max(2, spec.curve_res[0])
        foliage_tris = kept_blades * (segs * 2 - 1)
    else:
        kept_anchors = max(1, int(round(len(skeleton.leaf_anchors) * profile.leaf_keep_ratio)))
        tris_per_anchor = 8 if spec.leaf_mode == "crossed_cards" else (12 if spec.leaf_mode == "stylized_clusters" else 4)
        foliage_tris = kept_anchors * tris_per_anchor

    return {
        "wood_tris": wood_tris,
        "foliage_tris": foliage_tris,
        "total_tris": wood_tris + foliage_tris,
    }


def build_plant_manifest(
    skeleton: PlantSkeleton,
    asset_name: str,
    lod_tri_counts: Optional[Dict[str, Dict[str, int]]] = None,
) -> Dict[str, Any]:
    """Generate cross-engine metadata manifest consumed by Blender BVVP and Unreal PCG/Foliage scripts."""
    spec = skeleton.species
    if lod_tri_counts is None:
        lod_tri_counts = {
            prof.suffix: estimate_lod_triangles(skeleton, prof) for prof in LOD_CHAIN
        }

    height_cm = round(skeleton.actual_height_m * 100.0, 1)
    canopy_r_cm = round(skeleton.crown_radius_m * 100.0, 1)
    trunk_r_cm = round(skeleton.trunk_base_radius_m * 100.0, 1)

    return {
        "schema_version": "1.0",
        "asset_name": asset_name,
        "species_id": spec.id,
        "display_name": spec.display_name,
        "category": spec.category,
        "crown_shape": CROWN_SHAPES.get(spec.shape, "custom"),
        "seed": skeleton.seed,
        "metrics_meters": {
            "height_m": round(skeleton.actual_height_m, 3),
            "canopy_radius_m": round(skeleton.crown_radius_m, 3),
            "trunk_base_radius_m": round(skeleton.trunk_base_radius_m, 4),
            "branch_count": len(skeleton.branches),
            "leaf_anchor_count": len(skeleton.leaf_anchors),
        },
        "metrics_unreal_cm": {
            "height_cm": height_cm,
            "canopy_radius_cm": canopy_r_cm,
            "trunk_base_radius_cm": trunk_r_cm,
        },
        "lods": {
            prof.suffix: {
                **lod_tri_counts.get(prof.suffix, {}),
                "ue_screen_size": prof.ue_screen_size,
                "is_impostor": prof.is_impostor,
            }
            for prof in LOD_CHAIN
        },
        "collision": {
            "type": "trunk_only_convex" if spec.category not in ("fern", "grass") else "none",
            "ucx_name": f"UCX_{asset_name}_01" if spec.category not in ("fern", "grass") else None,
            "canopy_has_collision": False,
        },
        "wind_vertex_color_contract": WIND_VERTEX_COLOR_CONTRACT,
        "unreal_pcg_profile": {
            "min_spacing_cm": round(max(45.0, canopy_r_cm * 1.45), 1),
            "scale_min": spec.ue_scale_range[0],
            "scale_max": spec.ue_scale_range[1],
            "max_slope_deg": spec.ue_max_slope_deg,
            "align_to_normal": spec.ue_align_to_normal,
            "random_yaw": True,
            "cull_start_cm": spec.ue_cull_start_cm,
            "cull_end_cm": spec.ue_cull_end_cm,
            "wpo_disable_distance_cm": spec.ue_wpo_disable_cm,
            "nanite_preserve_area": True,
            "shading_model": "MSM_TwoSidedFoliage",
            "vertex_color_import_option": "REPLACE",
        },
    }


# ---------------------------------------------------------------------------
# Live Blender (bpy / bmesh) Geometry, Materials, Wind & LOD Builder
# ---------------------------------------------------------------------------

def _create_bark_material(name: str, base_rgb: Tuple[float, float, float]) -> Any:
    """Create anti-plastic procedural weathered bark material (Blender 4.2+/5.x)."""
    mat = bpy.data.materials.new(name=name)
    if not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    principled = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")

    tex_coord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (4.0, 1.5, 4.0)  # vertical bark furrows
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 9.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.65

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (base_rgb[0] * 0.55, base_rgb[1] * 0.55, base_rgb[2] * 0.55, 1.0)
    ramp.color_ramp.elements[1].color = (min(1.0, base_rgb[0] * 1.25), min(1.0, base_rgb[1] * 1.25), min(1.0, base_rgb[2] * 1.25), 1.0)

    rough_map = nodes.new("ShaderNodeMapRange")
    rough_map.inputs["From Min"].default_value = 0.0
    rough_map.inputs["From Max"].default_value = 1.0
    rough_map.inputs["To Min"].default_value = 0.68
    rough_map.inputs["To Max"].default_value = 0.94

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.04

    links.new(tex_coord.outputs["UV"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], principled.inputs["Base Color"])
    links.new(noise.outputs["Fac"], rough_map.inputs["Value"])
    links.new(rough_map.outputs["Result"], principled.inputs["Roughness"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], principled.inputs["Normal"])
    return mat


def _create_foliage_material(
    name: str,
    base_rgb: Tuple[float, float, float],
    tip_rgb: Tuple[float, float, float],
) -> Any:
    """Create backlit two-sided foliage material reading `VC_Wind.A` for canopy AO."""
    mat = bpy.data.materials.new(name=name)
    if not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    principled = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")

    vc_node = nodes.new("ShaderNodeVertexColor")
    vc_node.layer_name = "VC_Wind"

    tex_coord = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 6.0
    noise.inputs["Detail"].default_value = 5.0

    # Blend base leaf color -> sunlit tip color using noise + crown AO
    mix_col = nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = (*base_rgb, 1.0)
    mix_col.inputs["B"].default_value = (*tip_rgb, 1.0)

    ao_mult = nodes.new("ShaderNodeMix")
    ao_mult.data_type = "RGBA"
    ao_mult.blend_type = "MULTIPLY"
    ao_mult.inputs["Factor"].default_value = 0.55

    rough_map = nodes.new("ShaderNodeMapRange")
    rough_map.inputs["To Min"].default_value = 0.38
    rough_map.inputs["To Max"].default_value = 0.68

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.01

    links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], mix_col.inputs["Factor"])
    links.new(mix_col.outputs["Result"], ao_mult.inputs["A"])
    links.new(vc_node.outputs["Alpha"], ao_mult.inputs["B"])
    links.new(ao_mult.outputs["Result"], principled.inputs["Base Color"])
    links.new(noise.outputs["Fac"], rough_map.inputs["Value"])
    links.new(rough_map.outputs["Result"], principled.inputs["Roughness"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], principled.inputs["Normal"])

    # Backlit translucency via Subsurface Weight (Blender 4.0+/5.x Principled BSDF)
    if "Subsurface Weight" in principled.inputs:
        principled.inputs["Subsurface Weight"].default_value = 0.25
    if "Subsurface Radius" in principled.inputs:
        principled.inputs["Subsurface Radius"].default_value = (0.75, 1.0, 0.20)
    if "Subsurface Scale" in principled.inputs:
        principled.inputs["Subsurface Scale"].default_value = 0.02

    return mat


def _build_wood_bmesh(
    bm: Any,
    uv_layer: Any,
    skeleton: PlantSkeleton,
    profile: LODProfile,
    vert_wind: List[RGBA],
    mat_index: int = 0,
) -> None:
    """Sweep tubular watertight wood geometry for all branches up to `profile.max_branch_depth`."""
    if skeleton.species.category in ("fern", "grass"):
        return

    for br in skeleton.branches:
        if br.depth > profile.max_branch_depth or len(br.points) < 2:
            continue
        sides = max(3, profile.wood_ring_sides[min(br.depth, 2)])
        rings: List[List[Any]] = []
        v_accum = 0.0

        for idx, (pt, rad, head, right) in enumerate(
            zip(br.points, br.radii, br.headings, br.rights)
        ):
            if idx > 0:
                v_accum += v_len(v_sub(pt, br.points[idx - 1]))
            up = v_norm(v_cross(head, right))
            ring: List[Any] = []
            for s in range(sides):
                ang = (2.0 * math.pi * s) / sides
                offset = v_add(v_scale(right, math.cos(ang) * rad), v_scale(up, math.sin(ang) * rad))
                v_pos = v_add(pt, offset)
                v = bm.verts.new(v_pos)
                ring.append(v)
                vert_wind.append(
                    compute_wind_vertex_color(
                        pos=v_pos,
                        tree_height=skeleton.actual_height_m,
                        crown_center=skeleton.crown_center,
                        crown_radius=skeleton.crown_radius_m,
                        depth=br.depth,
                        branch_phase=br.phase,
                        leaf_flutter=0.0,
                    )
                )
            rings.append(ring)

        # Bridge consecutive rings with clean outward-wound quads + UVs
        for r_i in range(len(rings) - 1):
            r0 = rings[r_i]
            r1 = rings[r_i + 1]
            v0_uv = r_i * 0.5
            v1_uv = (r_i + 1) * 0.5
            for s in range(sides):
                s_next = (s + 1) % sides
                u0 = s / sides
                u1 = (s + 1) / sides
                try:
                    face = bm.faces.new((r0[s], r0[s_next], r1[s_next], r1[s]))
                    face.material_index = mat_index
                    face.smooth = True
                    uvs = ((u0, v0_uv), (u1, v0_uv), (u1, v1_uv), (u0, v1_uv))
                    for loop, uv in zip(face.loops, uvs):
                        loop[uv_layer].uv = uv
                except ValueError:
                    pass

        # Cap tip & base so trunk/branches stay watertight
        for cap_verts, flip in ((rings[0], True), (rings[-1], False)):
            ordered = list(reversed(cap_verts)) if flip else cap_verts
            try:
                cap = bm.faces.new(ordered)
                cap.material_index = mat_index
                cap.smooth = False
                for loop in cap.loops:
                    loop[uv_layer].uv = (0.5, 0.5)
            except ValueError:
                pass


def _add_foliage_card_quad(
    bm: Any,
    uv_layer: Any,
    corners: Tuple[Vec3, Vec3, Vec3, Vec3],
    flutters: Tuple[float, float, float, float],
    skeleton: PlantSkeleton,
    depth: int,
    phase: float,
    vert_wind: List[RGBA],
    mat_index: int,
) -> None:
    verts = []
    for pos, fl in zip(corners, flutters):
        v = bm.verts.new(pos)
        verts.append(v)
        vert_wind.append(
            compute_wind_vertex_color(
                pos=pos,
                tree_height=skeleton.actual_height_m,
                crown_center=skeleton.crown_center,
                crown_radius=skeleton.crown_radius_m,
                depth=depth,
                branch_phase=phase,
                leaf_flutter=fl,
            )
        )
    try:
        face = bm.faces.new(verts)
        face.material_index = mat_index
        face.smooth = True
        uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        for loop, uv in zip(face.loops, uvs):
            loop[uv_layer].uv = uv
    except ValueError:
        pass


def _build_foliage_bmesh(
    bm: Any,
    uv_layer: Any,
    skeleton: PlantSkeleton,
    profile: LODProfile,
    vert_wind: List[RGBA],
    mat_index: int = 1,
) -> None:
    """Build cupped/crossed leaf cards, grass/fern blades, or LOD3 cross-plane impostor."""
    spec = skeleton.species
    rng = random.Random(skeleton.seed + 1009 * (profile.level + 1))

    if profile.is_impostor:
        # 2-plane crossed vertical billboard impostor sized to bounding box
        h = skeleton.actual_height_m
        r = max(skeleton.crown_radius_m, h * 0.35)
        planes = (
            ((-r, 0.0, 0.0), (r, 0.0, 0.0), (r, 0.0, h), (-r, 0.0, h)),
            ((0.0, -r, 0.0), (0.0, r, 0.0), (0.0, r, h), (0.0, -r, h)),
        )
        for quad in planes:
            _add_foliage_card_quad(
                bm, uv_layer, quad, (0.0, 0.0, 0.85, 0.85), skeleton, 1, 0.5, vert_wind, mat_index
            )
        return

    if spec.category in ("fern", "grass"):
        # Build tapered arched ribbon blades along each rosette stem polyline
        for br_idx, br in enumerate(skeleton.branches):
            if profile.leaf_keep_ratio < 1.0 and rng.random() > profile.leaf_keep_ratio:
                continue
            pts = br.points
            if len(pts) < 2:
                continue
            half_w_base = spec.card_size_m * 0.5 * profile.leaf_scale_inflation
            prev_pair = None
            n_pts = len(pts)
            for i, (pt, right) in enumerate(zip(pts, br.rights)):
                t = i / (n_pts - 1)
                w = half_w_base * (1.0 - 0.85 * (t ** 1.3))
                if i == n_pts - 1:
                    # Pointed blade tip triangle
                    tip_v = bm.verts.new(pt)
                    vert_wind.append(
                        compute_wind_vertex_color(
                            pt, skeleton.actual_height_m, skeleton.crown_center, skeleton.crown_radius_m, 1, br.phase, 1.0
                        )
                    )
                    if prev_pair is not None:
                        try:
                            f = bm.faces.new((prev_pair[0], prev_pair[1], tip_v))
                            f.material_index = mat_index
                            f.smooth = True
                            for loop, uv in zip(f.loops, ((0.0, (i - 1) / (n_pts - 1)), (1.0, (i - 1) / (n_pts - 1)), (0.5, 1.0))):
                                loop[uv_layer].uv = uv
                        except ValueError:
                            pass
                else:
                    left_p = v_sub(pt, v_scale(right, w))
                    right_p = v_add(pt, v_scale(right, w))
                    vl = bm.verts.new(left_p)
                    vr = bm.verts.new(right_p)
                    fl = clamp(t ** 1.2, 0.0, 1.0)
                    for pos in (left_p, right_p):
                        vert_wind.append(
                            compute_wind_vertex_color(
                                pos, skeleton.actual_height_m, skeleton.crown_center, skeleton.crown_radius_m, 1, br.phase, fl
                            )
                        )
                    if prev_pair is not None:
                        v0 = (i - 1) / (n_pts - 1)
                        v1 = t
                        try:
                            f = bm.faces.new((prev_pair[0], prev_pair[1], vr, vl))
                            f.material_index = mat_index
                            f.smooth = True
                            for loop, uv in zip(f.loops, ((0.0, v0), (1.0, v0), (1.0, v1), (0.0, v1))):
                                loop[uv_layer].uv = uv
                        except ValueError:
                            pass
                    prev_pair = (vl, vr)
        return

    # Trees, shrubs, palms, bamboo: build crossed/cupped foliage cards at anchors
    for anchor in skeleton.leaf_anchors:
        if profile.leaf_keep_ratio < 1.0 and rng.random() > profile.leaf_keep_ratio:
            continue

        length = anchor.scale * profile.leaf_scale_inflation
        half_w = 0.5 * length * spec.card_aspect
        planes_to_make = 2 if spec.leaf_mode == "crossed_cards" else (3 if spec.leaf_mode == "stylized_clusters" else 1)

        for p_idx in range(planes_to_make):
            roll_deg = (p_idx * (180.0 / planes_to_make)) + rng.uniform(-14.0, 14.0)
            t = Turtle3D(anchor.position, anchor.heading, anchor.right)
            t.roll(roll_deg)
            fwd = t.heading
            side = t.right
            up = t.up
            cup = v_scale(up, length * spec.card_cup_depth)

            # Base-centered quad (stem pivot at bottom center -> flutter 0 at base, 1 at outer tip)
            p0 = v_sub(anchor.position, v_scale(side, half_w))
            p1 = v_add(anchor.position, v_scale(side, half_w))
            tip_center = v_add(v_add(anchor.position, v_scale(fwd, length)), cup)
            p2 = v_add(tip_center, v_scale(side, half_w * 0.92))
            p3 = v_sub(tip_center, v_scale(side, half_w * 0.92))

            _add_foliage_card_quad(
                bm=bm,
                uv_layer=uv_layer,
                corners=(p0, p1, p2, p3),
                flutters=(0.15, 0.15, 1.0, 1.0),
                skeleton=skeleton,
                depth=anchor.depth,
                phase=anchor.branch_phase,
                vert_wind=vert_wind,
                mat_index=mat_index,
            )


def _apply_wind_and_radial_normals(
    mesh: Any,
    vert_wind: List[RGBA],
    skeleton: PlantSkeleton,
    foliage_mat_index: int = 1,
) -> None:
    """Write `VC_Wind` RGBA corner color attribute and transfer radial canopy normals to foliage faces."""
    # 1. Write `VC_Wind` color attribute (Blender 4.2+/5.x modern API)
    color_attr = mesh.color_attributes.new(name="VC_Wind", type="BYTE_COLOR", domain="CORNER")
    n_wind = len(vert_wind)
    for poly in mesh.polygons:
        for loop_idx in poly.loop_indices:
            v_idx = mesh.loops[loop_idx].vertex_index
            rgba = vert_wind[v_idx] if v_idx < n_wind else (0.0, 0.0, 0.0, 1.0)
            color_attr.data[loop_idx].color = rgba

    # 2. Compute smooth custom split normals: keep geometric normals on wood, radial canopy normals on leaves
    mesh.update()
    loop_normals: List[Tuple[float, float, float]] = [(0.0, 0.0, 1.0)] * len(mesh.loops)
    blend = skeleton.species.normal_radial_blend
    for poly in mesh.polygons:
        geo_n = (poly.normal.x, poly.normal.y, poly.normal.z)
        is_leaf_face = (poly.material_index == foliage_mat_index) or (
            skeleton.species.category in ("fern", "grass")
        )
        for loop_idx in poly.loop_indices:
            v = mesh.vertices[mesh.loops[loop_idx].vertex_index]
            if is_leaf_face:
                pos = (v.co.x, v.co.y, v.co.z)
                loop_normals[loop_idx] = compute_radial_canopy_normal(
                    pos, geo_n, skeleton.crown_center, blend=blend
                )
            else:
                v_n = (v.normal.x, v.normal.y, v.normal.z)
                loop_normals[loop_idx] = v_norm(v_n, geo_n)

    mesh.normals_split_custom_set(loop_normals)


def _build_trunk_collision_proxy(skeleton: PlantSkeleton, asset_name: str, collection: Any) -> Optional[Any]:
    """Create a trunk-only convex collision prism (`UCX_SM_<Name>_01`) — never wrapping leaf canopy."""
    if skeleton.species.category in ("fern", "grass"):
        return None
    col_height = min(skeleton.actual_height_m * 0.65, max(2.4, skeleton.actual_height_m * 0.38))
    r_bot = max(0.12, skeleton.trunk_base_radius_m * 1.15)
    r_top = max(0.08, r_bot * 0.72)

    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=8,
        radius1=r_bot,
        radius2=r_top,
        depth=col_height,
        matrix=mathutils.Matrix.Translation((0.0, 0.0, col_height * 0.5)),
    )
    mesh = bpy.data.meshes.new(f"UCX_{asset_name}_01_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(f"UCX_{asset_name}_01", mesh)
    obj.display_type = "WIRE"
    collection.objects.link(obj)
    return obj


def build_plant_in_blender(
    species_id: str,
    seed: int = 42,
    asset_name: Optional[str] = None,
    scale_override: Optional[float] = None,
    generate_lods: bool = True,
    generate_collision: bool = True,
    clear_scene: bool = False,
    export_glb: Optional[str] = None,
    export_fbx: Optional[str] = None,
    manifest_out: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Build a complete, game-ready procedural plant inside live Blender (`bpy` / `bmesh`).
    Returns the generated manifest dictionary (with exact live triangle counts per LOD).
    """
    if not HAS_BPY:
        raise RuntimeError("build_plant_in_blender requires Blender's bpy runtime.")

    if clear_scene:
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete(use_global=False)

    skeleton = generate_plant_skeleton(species_id=species_id, seed=seed, scale_override=scale_override)
    spec = skeleton.species
    base_name = asset_name or f"SM_Plant_{spec.id}_{seed}"

    # Create dedicated collection
    col = bpy.data.collections.new(base_name)
    bpy.context.scene.collection.children.link(col)

    mat_bark = _create_bark_material(f"M_{base_name}_Bark", spec.bark_color)
    mat_leaf = _create_foliage_material(f"M_{base_name}_Foliage", spec.leaf_color, spec.leaf_tip_color)

    profiles = LOD_CHAIN if generate_lods else (LOD_CHAIN[0],)
    created_objects: List[Any] = []
    actual_lod_counts: Dict[str, Dict[str, int]] = {}

    for prof in profiles:
        bm = bmesh.new()
        uv_layer = bm.loops.layers.uv.new("UVMap")
        vert_wind: List[RGBA] = []

        is_groundcover = spec.category in ("fern", "grass")
        if not prof.is_impostor and not is_groundcover:
            _build_wood_bmesh(bm, uv_layer, skeleton, prof, vert_wind, mat_index=0)
        wood_tris = sum(len(f.verts) - 2 for f in bm.faces)

        foliage_mat_idx = 0 if (is_groundcover or prof.is_impostor) else 1
        _build_foliage_bmesh(bm, uv_layer, skeleton, prof, vert_wind, mat_index=foliage_mat_idx)
        total_tris = sum(len(f.verts) - 2 for f in bm.faces)
        foliage_tris = max(0, total_tris - wood_tris)

        # Ground lowest vertex cleanly to Z=0
        if bm.verts:
            min_z = min(v.co.z for v in bm.verts)
            if abs(min_z) > 1e-6:
                for v in bm.verts:
                    v.co.z -= min_z

        obj_name = f"{base_name}_{prof.suffix}" if generate_lods else base_name
        mesh = bpy.data.meshes.new(f"{obj_name}_Mesh")
        bm.to_mesh(mesh)
        bm.free()

        if is_groundcover or prof.is_impostor:
            mesh.materials.append(mat_leaf)
        else:
            mesh.materials.append(mat_bark)
            mesh.materials.append(mat_leaf)

        _apply_wind_and_radial_normals(mesh, vert_wind, skeleton, foliage_mat_index=foliage_mat_idx)

        obj = bpy.data.objects.new(obj_name, mesh)
        col.objects.link(obj)
        if prof.level > 0:
            obj.hide_viewport = True
            obj.hide_render = True
        created_objects.append(obj)
        actual_lod_counts[prof.suffix] = {
            "wood_tris": wood_tris,
            "foliage_tris": foliage_tris,
            "total_tris": total_tris,
        }

    ucx_obj = _build_trunk_collision_proxy(skeleton, base_name, col) if generate_collision else None
    if ucx_obj:
        created_objects.append(ucx_obj)

    manifest = build_plant_manifest(skeleton, asset_name=base_name, lod_tri_counts=actual_lod_counts)

    # Optional exports
    if export_glb:
        Path(export_glb).parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.object.select_all(action="DESELECT")
        created_objects[0].select_set(True)
        bpy.context.view_layer.objects.active = created_objects[0]
        gltf_kwargs: Dict[str, Any] = {
            "filepath": str(Path(export_glb).resolve()),
            "export_format": "GLB",
            "use_selection": True,
            "export_apply": True,
            "export_materials": "EXPORT",
            "export_normals": True,
            "export_attributes": True,
            "export_yup": True,
        }
        # Ensure VC_Wind vertex colors export on both bark and foliage primitives in Blender 4.2+/5.x
        gltf_props = bpy.ops.export_scene.gltf.get_rna_type().properties
        if "export_vertex_color" in gltf_props:
            gltf_kwargs["export_vertex_color"] = "ACTIVE"
        if "export_all_vertex_colors" in gltf_props:
            gltf_kwargs["export_all_vertex_colors"] = True
        bpy.ops.export_scene.gltf(**gltf_kwargs)
        manifest["exported_glb"] = str(Path(export_glb).resolve())

    if export_fbx:
        Path(export_fbx).parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.object.select_all(action="DESELECT")
        for o in created_objects:
            o.hide_viewport = False
            o.select_set(True)
        bpy.ops.export_scene.fbx(
            filepath=str(Path(export_fbx).resolve()),
            use_selection=True,
            apply_scale_options="FBX_SCALE_ALL",
            axis_forward="-Z",
            axis_up="Y",
            mesh_smooth_type="FACE",
            colors_type="SRGB",
        )
        for o in created_objects[1:]:
            if "_LOD" in o.name:
                o.hide_viewport = True
        manifest["exported_fbx"] = str(Path(export_fbx).resolve())

    if manifest_out:
        Path(manifest_out).parent.mkdir(parents=True, exist_ok=True)
        Path(manifest_out).write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return manifest


# ---------------------------------------------------------------------------
# CLI Entry Point (Works Standalone or via `blender --background --python`)
# ---------------------------------------------------------------------------

def _parse_cli_args(argv: Sequence[str]) -> argparse.Namespace:
    # When launched via `blender --background --python procedural_foliage.py -- ...`
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    parser = argparse.ArgumentParser(description="Parametric Plant & Foliage Generator (Blender + Unreal)")
    parser.add_argument("--list-species", action="store_true", help="List available botanical species presets")
    parser.add_argument("--species", default="broadleaf_oak", help="Species preset ID (default: broadleaf_oak)")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed (default: 42)")
    parser.add_argument("--name", default=None, help="Output asset name (default: SM_Plant_<species>_<seed>)")
    parser.add_argument("--scale", type=float, default=None, help="Optional scale multiplier")
    parser.add_argument("--no-lods", action="store_true", help="Build LOD0 only")
    parser.add_argument("--no-collision", action="store_true", help="Skip UCX trunk collision proxy")
    parser.add_argument("--clear-scene", action="store_true", help="Clear scene before generating inside Blender")
    parser.add_argument("--export-glb", default=None, help="Export LOD0 to GLB (Blender runtime)")
    parser.add_argument("--export-fbx", default=None, help="Export LOD chain + UCX to FBX (Blender runtime)")
    parser.add_argument("--manifest-out", default=None, help="Write cross-engine .plant.json manifest")
    parser.add_argument("--dry-run", action="store_true", help="Pure-Python skeleton & manifest only (no bpy)")
    return parser.parse_args(list(argv))


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_cli_args(sys.argv[1:] if argv is None else argv)

    if args.list_species:
        summary = [
            {
                "id": sp.id,
                "display_name": sp.display_name,
                "category": sp.category,
                "crown_shape": CROWN_SHAPES.get(sp.shape, "custom"),
                "height_m": sp.height_m,
                "leaf_mode": sp.leaf_mode,
                "lod0_tri_budget": sp.ue_lod0_tri_budget,
            }
            for sp in (SPECIES_PRESETS[k] for k in list_species())
        ]
        print(json.dumps(summary, indent=2))
        return 0

    if HAS_BPY and not args.dry_run:
        manifest = build_plant_in_blender(
            species_id=args.species,
            seed=args.seed,
            asset_name=args.name,
            scale_override=args.scale,
            generate_lods=not args.no_lods,
            generate_collision=not args.no_collision,
            clear_scene=args.clear_scene,
            export_glb=args.export_glb,
            export_fbx=args.export_fbx,
            manifest_out=args.manifest_out,
        )
    else:
        skeleton = generate_plant_skeleton(
            species_id=args.species, seed=args.seed, scale_override=args.scale
        )
        asset_name = args.name or f"SM_Plant_{skeleton.species.id}_{args.seed}"
        manifest = build_plant_manifest(skeleton, asset_name=asset_name)
        if args.manifest_out:
            Path(args.manifest_out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.manifest_out).write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
