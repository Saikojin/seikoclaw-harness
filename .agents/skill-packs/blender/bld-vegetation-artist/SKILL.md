---
name: bld-vegetation-artist
description: Procedural trees, shrubs, palms, bamboo, ferns, and grass in Blender via Weber & Penn parametric branching, crossed leaf cards, radial canopy normals, VC_Wind vertex colors, LOD0-LOD3 impostors, and UE5-ready manifests.
license: MIT
metadata:
  author: https://github.com/arjun988
  version: "2.0.0"
  domain: blender
  role: specialist
  triggers: vegetation, foliage, tree, plant, grass, bush, shrub, palm, bamboo, fern, leaf cards, canopy, ivy, forest, procedural plant, tree-gen
  related-skills: environment-artist, geometry-nodes, materials, lod-pipeline, procedural-modeling, unreal-export
---

# Vegetation Artist (Procedural Plant & Foliage Pipeline)

Parametric botany without third-party addons. Crossed leaf-card volume. Radial canopy normals. 4-channel `VC_Wind` animation weights. Trunk-only `UCX_` collision. Full `LOD0`–`LOD3` chains.

## When to Use

- Hero trees, forest kits, shrubs, palms, bamboo, ferns, and meadow grass clumps
- Fixing "solid blob" AI-generated canopies or flat cardboard leaf shading
- Authoring wind-ready, LOD-chained foliage for Unreal Engine 5, Godot, or Unity directly via Blender MCP

## Zero-Addon Procedural Engine (`procedural_foliage.py`)

Use the built-in pure-Python **Weber & Penn (1995) parametric plant engine** bundled at `.agents/skills/blender-developer/scripts/procedural_foliage.py` directly inside `execute_blender_code` (no external Blender addons or SpeedTree required):

```python
import sys
sys.path.append("d:/DevWorkspace/SeikoClaw-Harness/.agents/skills/blender-developer/scripts")
import procedural_foliage as pf

manifest = pf.build_plant_in_blender(
    species_id="broadleaf_oak",       # see Species Matrix below
    seed=42,                          # deterministic variation seed
    asset_name="SM_Tree_Oak_01",
    generate_lods=True,               # builds LOD0, LOD1, LOD2, LOD3 (impostor)
    generate_collision=True,          # builds trunk-only UCX_SM_Tree_Oak_01_01
    export_fbx="assets/foliage/SM_Tree_Oak_01.fbx",
    export_glb="assets/foliage/SM_Tree_Oak_01.glb",
    manifest_out="assets/foliage/SM_Tree_Oak_01.plant.json",
)
```

### Built-In Botanical Species Matrix

| `species_id` | Category | Weber & Penn Crown Shape | Branch Mode | Leaf Mode | Default Height | LOD0 Budget |
|---|---|---|---|---|---:|---:|
| `broadleaf_oak` | tree | `2` (hemispherical) | alternate (137.5° golden angle) | `crossed_cards` | 9.5 m | 14,000 tris |
| `conifer_fir` | tree | `0` (conical) | whorled tiers | `crossed_cards` | 14.0 m | 14,000 tris |
| `silver_birch` | tree | `7` (tend_flame) | multi-stem alternate | `crossed_cards` | 10.5 m | 12,000 tris |
| `weeping_willow` | tree | `1` (spherical + `-Z` tropism) | alternate cascading | `cards` | 10.0 m | 14,000 tris |
| `tropical_palm` | palm | `3` (cylindrical) | apex `fan` | `blades` | 11.0 m | 8,500 tris |
| `bamboo_clump` | bamboo | `3` (cylindrical, 7 culms) | nodal alternate | `cards` | 7.5 m | 8,000 tris |
| `stylized_hero_tree` | tree | `1` (spherical) | alternate bold boughs | `stylized_clusters` | 7.5 m | 5,500 tris |
| `woodland_shrub` | shrub | `2` (hemispherical, 5 stems) | low alternate (`base_size=0.06`) | `crossed_cards` | 1.6 m | 3,000 tris |
| `forest_fern` | fern | `2` (rosette) | golden-angle `rosette` | `blades` | 0.85 m | 1,200 tris |
| `meadow_grass_clump` | grass | `2` (rosette, 18 blades) | golden-angle `rosette` | `blades` | 0.55 m | 600 tris |

To customize any species, clone a `PlantSpeciesSpec` and override `shape` (`0..7`), `base_size`, `down_angle`, `curve_deg`, `curve_back_deg`, `tropism`, `root_flare`, or `cards_per_twig` before calling `generate_plant_skeleton`.

## Architecture Decision Gate (Before Generating Geometry)

```
Standard real-time / LOD cards   → Crossed/cupped alpha-clipped leaf cards + radial normals + LOD0..LOD3
Stylized / indie / mobile        → Bold 3-plane cluster cards or painted frond cards (<=5.5k tris)
UE5 Nanite Hero Close-Up         → Opaque modeled leaf twigs (avoid high masked overdraw on Nanite!)
Groundcover (ferns / grass)      → Arched tapered blade ribbons (zero alpha overdraw on grass tips!)
Background / Distant Forest      → LOD2 inflated cards -> LOD3 2-plane cross billboard impostor
```

## Five Non-Negotiable Foliage Invariants

1. **No Solid-Blob Canopies & No 50k Individual Leaves**: Never use AI mesh blobs for foliage and never spawn 30,000 individual leaf polygons for game trees. Use **crossed/cupped leaf-card clusters** (`leaf_mode="crossed_cards"`) anchored along terminal twigs with golden-angle phyllotaxis (`137.5°`).
2. **Radial / Hemispherical Transfer Normals**: Flat quad normals make leaf cards look like sharp intersecting cardboard. Always blend leaf card split normals 75–85% outward from the canopy centroid (`mesh.normals_split_custom_set(...)`).
3. **4-Channel `VC_Wind` Vertex Color Contract**: Encode hierarchical motion directly into the Blender 4.2+/5.x corner color attribute `VC_Wind` so Unreal/Godot/Unity shaders animate plants with zero third-party wind plugins:
   - `R`: Trunk macro sway (`(z / height)^1.5`, `0` at roots → `1` at apex)
   - `G`: Branch secondary bend + per-limb phase offset (`0` on trunk, `0.2..1.0` on limbs)
   - `B`: Leaf micro-flutter (`0` on wood and card stem base → `1` at outer card tip)
   - `A`: Canopy Ambient Occlusion (`0.25` inner shadow core → `1.0` sunlit outer shell)
4. **Card-Inflated LODs + Trunk-Only Collision**: When thinning leaf cards on `LOD1` (~58%) and `LOD2` (~30%), **inflate remaining card scale** (`1.18×` / `1.42×`) so the canopy silhouette stays dense instead of balding. Generate `UCX_SM_<Name>_01` around the **lower trunk only** — never wrap collision around the foliage crown.
5. **Foliage-Aware Validation (`foliage=True`)**: Open leaf cards are intentionally non-manifold. Always validate foliage scenes with `validate_active_scene(foliage=True)` and `.glb` exports with `python scripts/validate_blender_asset.py <file.glb> --foliage --max-tris 15000` so watertightness is enforced on trunks/colliders while open cards are checked for `VC_Wind`, UVs, grounding (`Z = 0`), and poly budget.

## Workflow

```
1. Select species preset + seed (or tune Weber & Penn parameters)
2. Generate multi-LOD meshes + UCX trunk collider + .plant.json manifest via procedural_foliage.py
3. Swap procedural leaf shader with project leaf-cluster alpha atlas (preserving VC_Wind.A canopy AO)
4. Inspect 4-view silhouette via look(mode="angles", shading="rendered") — verify open airy negative space
5. Run BVVP with foliage=True: validate_active_scene(foliage=True, check_pbr_variation=True)
6. Export FBX/GLB + .plant.json -> hand off to gamedev-unreal-foliage for UE5 import, wind WPO & PCG scatter
```

## Constraints

### MUST DO
- Ground trunk base cleanly to `Z = 0` with root flare extending slightly down to avoid floating on slopes
- Bake `VC_Wind` corner color attribute and radial canopy normals before export
- Export `.plant.json` alongside `.fbx`/`.glb` so Unreal PCG/FoliageType scripts read exact spacing and cull distances
- Validate with `foliage=True` before shipping

### MUST NOT DO
- Ship solid-mesh broccoli/blob canopies or un-atlased individual-leaf meshes on game trees
- Put collision (`UCX_`) around the leaf canopy (blocks player cameras, AI, and projectiles)
- Use `check_manifold=True` without `foliage=True` on open leaf-card meshes

## Reference Guide

| Topic | Reference | Load When |
|---|---|---|
| Leaf Atlas & Radial Normals | `references/leaf-atlas.md` | Authoring card clusters, alpha masks, or Nanite vs masked materials |
| Tree LODs & Impostors | `references/tree-lod.md` | Tuning LOD0–LOD3 budgets, card inflation, or UE5 screen sizes |
| Wind Vertex Colors (`VC_Wind`) | `references/wind-vertex-colors.md` | Wiring Blender `VC_Wind` RGBA channels into UE5/Godot/Unity WPO shaders |
