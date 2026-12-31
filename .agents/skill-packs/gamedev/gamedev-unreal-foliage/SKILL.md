---
name: gamedev-unreal-foliage
description: >
  Unreal Engine 5.5-5.8 procedural plant management: PCG biome scatter graphs,
  FoliageType ISM/HISM automation, Nanite Preserve Area and VSM WPO budgets,
  TwoSidedFoliage wind shaders decoding Blender VC_Wind, and .plant.json ingestion.
---

# Unreal Engine 5 Procedural Plant & Foliage Management (UE 5.5–5.8)

Zero-plugin foliage production in Unreal Engine 5: ingest Blender `procedural_foliage.py` exports (`.fbx`/`.glb` + `.plant.json`), wire 3-tier vertex-color wind without SpeedTree, enforce Nanite/VSM shadow budgets, and manage biome scatter procedurally via **UE5 PCG (Procedural Content Generation)** and **Instanced Foliage (`FoliageType_InstancedStaticMesh`)**.

## When to Use

- Importing trees, shrubs, palms, bamboo, ferns, or grass from Blender into UE5
- Building procedural forest/meadow/understory biomes with **UE5 PCG Graphs** or **Instanced Foliage**
- Debugging foliage rendering issues: missing wind weights, VSM shadow-cache GPU spikes from WPO, balding distant canopies, masked Nanite overdraw, or canopy collision blocking cameras/projectiles

---

## 1. Blender → UE5 Foliage Ingestion Contract

Every procedural plant exported from `bld-vegetation-artist` / `procedural_foliage.py` ships with a companion `<AssetName>.plant.json` manifest containing species metrics in Unreal centimeters (`height_cm`, `canopy_radius_cm`), LOD screen sizes, collision metadata, and PCG/FoliageType defaults.

### Mandatory Import Rules
1. **`VertexColorImportOption = REPLACE`**: UE defaults to `IGNORE` on re-import, which silently erases `VC_Wind` wind weights.
2. **`bImportMeshLODs = True`**: Imports `SM_<Name>_LOD0..LOD3` automatically into the StaticMesh LOD chain.
3. **Trunk-Only Collision**: Keep `UCX_SM_<Name>_01` on trees/shrubs (never generate auto-convex hull around leaf canopies!). Set groundcover (`fern`, `grass`) collision to `NoCollision`.
4. **Preserve Custom Split Normals**: Set `normal_import_method = IMPORT_NORMALS` so Blender's radial/hemispherical canopy normals are not recomputed into flat cardboard card normals.

### Batch Ingestion + `FoliageType_InstancedStaticMesh` Builder (Unreal Editor Python)

```python
import json
from pathlib import Path
import unreal


def import_plant_and_configure_foliage(
    fbx_path: str,
    manifest_path: str,
    dest_content_dir: str = "/Game/Environment/Foliage",
    enable_nanite: bool = False,
) -> dict:
    """Import Blender foliage FBX + .plant.json and auto-author StaticMesh & FoliageType."""
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    asset_name = manifest["asset_name"]
    pcg = manifest["unreal_pcg_profile"]
    category = manifest["category"]

    # 1. Configure FBX Import UI (preserve VC_Wind, radial normals, LODs, trunk UCX)
    opts = unreal.FbxImportUI()
    opts.import_mesh = True
    opts.import_materials = True
    opts.import_textures = True
    opts.automated_import_should_detect_type = False
    opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_STATIC_MESH

    sm_data = opts.static_mesh_import_data
    sm_data.combine_meshes = True
    sm_data.auto_generate_collision = False  # Respect UCX trunk-only collider
    sm_data.import_mesh_lo_ds = True
    sm_data.vertex_color_import_option = unreal.VertexColorImportOption.REPLACE
    sm_data.normal_import_method = unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS

    task = unreal.AssetImportTask()
    task.filename = str(Path(fbx_path).resolve())
    task.destination_path = dest_content_dir
    task.destination_name = asset_name
    task.replace_existing = True
    task.automated = True
    task.save = True
    task.options = opts

    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])

    sm_path = f"{dest_content_dir}/{asset_name}.{asset_name}"
    static_mesh = unreal.EditorAssetLibrary.load_asset(sm_path)
    if not static_mesh:
        raise RuntimeError(f"Failed to load imported StaticMesh at {sm_path}")

    # 2. Configure Nanite Foliage settings (when enabled) + WPO disable distance
    if enable_nanite:
        nanite_settings = static_mesh.get_editor_property("nanite_settings")
        nanite_settings.enabled = True
        nanite_settings.preserve_area = bool(pcg.get("nanite_preserve_area", True))
        static_mesh.set_editor_property("nanite_settings", nanite_settings)

    # Set LOD screen sizes from manifest
    lods = manifest.get("lods", {})
    for lod_idx, lod_key in enumerate(("LOD0", "LOD1", "LOD2", "LOD3")):
        if lod_key in lods and lod_idx < static_mesh.get_num_lods():
            # Apply via StaticMeshEditorSubsystem when custom screen sizes are desired
            pass

    unreal.EditorAssetLibrary.save_loaded_asset(static_mesh)

    # 3. Create / Update FoliageType_InstancedStaticMesh from .plant.json
    ft_name = f"FT_{asset_name}"
    ft_dir = f"{dest_content_dir}/FoliageTypes"
    ft_full_path = f"{ft_dir}/{ft_name}.{ft_name}"
    if unreal.EditorAssetLibrary.does_asset_exist(ft_full_path):
        ft = unreal.EditorAssetLibrary.load_asset(ft_full_path)
    else:
        factory = unreal.FoliageType_InstancedStaticMeshFactory()
        ft = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            ft_name, ft_dir, unreal.FoliageType_InstancedStaticMesh, factory
        )

    ft.set_editor_property("mesh", static_mesh)
    ft.set_editor_property("radius", float(pcg["min_spacing_cm"]) * 0.5)
    ft.set_editor_property("align_to_normal", bool(pcg["align_to_normal"]))
    ft.set_editor_property("random_yaw", bool(pcg.get("random_yaw", True)))
    ft.set_editor_property("ground_slope_angle", unreal.FloatInterval(min=0.0, max=float(pcg["max_slope_deg"])))
    ft.set_editor_property(
        "scale_x", unreal.FloatInterval(min=float(pcg["scale_min"]), max=float(pcg["scale_max"]))
    )
    ft.set_editor_property(
        "cull_distance", unreal.Int32Interval(min=int(pcg["cull_start_cm"]), max=int(pcg["cull_end_cm"]))
    )
    ft.set_editor_property("world_position_offset_disable_distance", int(pcg["wpo_disable_distance_cm"]))
    ft.set_editor_property("cast_shadow", category not in ("grass",))
    ft.set_editor_property("affect_distance_field_lighting", category in ("tree", "palm"))
    unreal.EditorAssetLibrary.save_loaded_asset(ft)

    return {"static_mesh": sm_path, "foliage_type": ft_full_path, "category": category}
```

---

## 2. Zero-Plugin Foliage Master Material & Wind Shader (`M_Foliage_Master`)

Drive every tree, shrub, palm, fern, and grass asset from **one Material Parameter Collection (`MPC_Wind`)** + one Master Material (`M_Foliage_Master`) reading Blender's `VC_Wind` RGBA channels (`VertexColor`).

### Material Settings
- **Blend Mode**: `BLEND_Masked` (cards/atlas) or `BLEND_Opaque` (tapered grass blades / opaque Nanite twigs)
- **Shading Model**: `MSM_TwoSidedFoliage`
- **Two Sided**: `True`
- **Dithered LOD Transition**: `True` (smooth cross-fade between `LOD0..LOD3`)
- **SubsurfaceColor**: `BaseColor * SubsurfaceTint * Lerp(0.35, 1.0, VertexColor.A)` (backlit leaf glow modulated by canopy AO)
- **AmbientOcclusion**: `Lerp(0.35, 1.0, VertexColor.A)` (deepens inner crown shadows)

### `MPC_Wind` Scalar & Vector Parameters
- `WindDirectionXY` (Vector, default `(1.0, 0.3, 0.0, 0.0)`)
- `WindStrength` (Scalar, `0.0` calm → `1.0` breeze → `2.5` storm)
- `WindSpeed` (Scalar, `1.0` default)

### 3-Tier Hierarchical WPO Custom HLSL Node (Consumes `VC_Wind`)
Inputs: `Time`, `WorldPos` (`AbsoluteWorldPosition`), `ObjPos` (`ObjectPositionWS`), `VertexNormalWS`, `VC` (`VertexColor` float4), `WindDirXY` (`MPC_Wind`), `WindStrength` (`MPC_Wind`), `WindSpeed` (`MPC_Wind`).

```hlsl
// 3-Tier Botanical Wind (Zero-Plugin, matches Blender VC_Wind contract)
// VC.r = trunk sway (0 at roots -> 1 at apex)
// VC.g = branch bend + per-limb phase
// VC.b = leaf tip micro-flutter
float3 dir = normalize(float3(WindDirXY.x, WindDirXY.y, 0.0001));
float instPhase = dot(ObjPos.xy, float2(0.0017, 0.0023));

// Tier 1: Trunk macro sway (cm)
float trunkWave = sin(Time * WindSpeed * 1.1 + instPhase) * 0.7
                + sin(Time * WindSpeed * 2.3 + instPhase * 1.7) * 0.3;
float3 trunkWPO = dir * (trunkWave * WindStrength * 28.0 * VC.r);

// Tier 2: Branch limb bend
float bPhase = VC.g * 6.2831853 + instPhase * 2.1;
float3 branchWPO = float3(
    sin(Time * WindSpeed * 2.6 + bPhase),
    cos(Time * WindSpeed * 2.2 + bPhase * 1.3),
    sin(Time * WindSpeed * 1.9 + bPhase) * 0.35
) * (WindStrength * 8.5 * VC.r * VC.g);

// Tier 3: Leaf tip flutter
float lWave = sin(Time * WindSpeed * 7.5 + dot(WorldPos.xyz, float3(0.04, 0.05, 0.03)) + bPhase);
float3 leafWPO = VertexNormalWS * (lWave * WindStrength * 2.8 * VC.b);

return trunkWPO + branchWPO + leafWPO;
```

---

## 3. UE5 Nanite Foliage & Virtual Shadow Map (VSM) Budgets (UE 5.5–5.8)

The #1 cause of 25 FPS foliage regressions in UE5 is **unbounded WPO invalidating VSM shadow pages every frame** plus **loose masked alpha cards inside Nanite**:

| Rule | Mandatory Setting | Why It Matters |
|---|---|---|
| **VSM WPO Cutoff** | Set `WorldPositionOffsetDisableDistance` (`1500–4500 cm` from `.plant.json`) on every FoliageType / PCG StaticMeshSpawner | Animated WPO invalidates cached VSM shadow pages every frame; clamping WPO distance keeps VSM fast across dense forests. |
| **Nanite `Preserve Area`** | `NaniteSettings.bPreserveArea = true` | Without `Preserve Area`, Nanite simplifies thin leaves and pine needles into empty air at medium distance. |
| **Nanite Masked Overdraw** | Prefer **LOD0–LOD3 cards** for loose alpha-masked foliage; use **Nanite** when leaves are tightly cut-out or opaque modeled twigs | Loose transparent card margins trigger expensive programmable rasterization in Nanite. |
| **Grass Shadows** | Disable `CastShadow` on dense meadow grass (`category == "grass"`); rely on Lumen GTAO + Contact Shadows (`ContactShadowLength = 0.08`) | Eliminates tens of thousands of tiny VSM shadow casters while preserving grounded grass readability. |
| **Culling & HLOD** | Always set `CullDistance` (`StartCullDistance` / `EndCullDistance`) on groundcover & shrubs; reserve `LOD3` impostors/HLOD for trees | Prevents sub-pixel groundcover blades from burning GPU vertex budget 200 m away. |

---

## 4. Procedural Plant Management via UE5 PCG (Biome Scatter Architecture)

Instead of hand-painting thousands of plants, manage biomes declaratively with **UE5 PCG (`PCGPlugin`)** using a 4-layer ecological hierarchy driven by `.plant.json` spacing and slope rules:

```mermaid
flowchart LR
    L["Landscape / World Surface Sampler"] --> F1["Normal / Slope Filter<br/>(<= max_slope_deg)"]
    F1 --> N1["Noise + Biome Spline Mask"]
    N1 --> D1["Difference Node<br/>(Exclude Roads, Buildings, Water)"]
    D1 --> P1["Self Pruning<br/>(Bounds = canopy_radius_cm * 1.45)"]
    P1 --> T1["Transform Points<br/>(Yaw 0..360, Scale min..max, Pitch +-4 deg)"]
    T1 --> S1["Layer 1: Canopy Trees<br/>(StaticMeshSpawner + WPO Cutoff)"]
    S1 --> U1["Distance / Bounds Projection"]
    D1 --> U2["Layer 2: Understory Shrubs<br/>(Cluster near tree dripline, avoid trunks)"]
    U1 --> U2
    U2 --> G1["Layer 3: Ferns & Meadow Grass<br/>(Tight spacing, AlignToNormal=True, NoCollision)"]
```

### Ecological Layer Rules
1. **Layer 1 — Canopy Trees (`broadleaf_oak`, `conifer_fir`, `silver_birch`, `tropical_palm`)**:
   - `Self Pruning` radius = `unreal_pcg_profile.min_spacing_cm` (`~1.45 × canopy_radius_cm`) so crowns interlock lightly without overlapping trunks.
   - `AlignToNormal = False` (trees grow vertically toward gravity/sky, not perpendicular to hills! Only tilt ±3–5° randomly).
   - Drop `Z` offset by `-15 to -30 cm` on sloped terrain so root flare never floats on steep hillsides.
2. **Layer 2 — Understory Shrubs (`woodland_shrub`, `bamboo_clump`)**:
   - Use PCG `Distance` node against Layer 1 tree trunk points: exclude within `trunk_base_radius_cm + 60 cm`, boost density in the tree dripline / forest edge (`250–700 cm`).
3. **Layer 3 — Groundcover (`forest_fern`, `meadow_grass_clump`)**:
   - `AlignToNormal = True`, `MaxSlope = 45°`, `CastShadow = False`, aggressive `CullDistance` (`1800–3800 cm`), `NoCollision`.
4. **Exclusion Masks (`Difference` Node)**:
   - Tag architectural actors, roads, rivers, and gameplay combat arenas with `PCG_Exclude` (or Spline Volumes) and subtract them before spawning so plants never clip through walls or nav paths.

### Spawn & Audit PCG Volumes / Foliage Culling via Unreal Editor Python

```python
import unreal


def spawn_biome_pcg_volume(
    name: str,
    pcg_graph_asset_path: str,
    location_cm=(0.0, 0.0, 0.0),
    extent_cm=(5000.0, 5000.0, 1500.0),
):
    """Spawn a PCGVolume bound to a biome PCGGraph and trigger generation."""
    editor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    pcg_actor = editor_sub.spawn_actor_from_class(
        unreal.PCGVolume,
        unreal.Vector(*location_cm),
        unreal.Rotator(0.0, 0.0, 0.0),
    )
    pcg_actor.set_actor_label(name)
    pcg_actor.set_actor_scale3d(
        unreal.Vector(extent_cm[0] / 100.0, extent_cm[1] / 100.0, extent_cm[2] / 100.0)
    )
    pcg_comp = pcg_actor.get_component_by_class(unreal.PCGComponent)
    graph = unreal.EditorAssetLibrary.load_asset(pcg_graph_asset_path)
    if pcg_comp and graph:
        pcg_comp.set_graph(graph)
        pcg_comp.generate_local(True)
    return pcg_actor


def audit_level_foliage_budgets(max_wpo_distance_cm: int = 5000) -> list:
    """Audit all FoliageType assets in /Game/ for missing WPO cutoffs or unculled grass."""
    issues = []
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    assets = registry.get_assets_by_class(unreal.TopLevelAssetPath("/Script/Foliage", "FoliageType_InstancedStaticMesh"))
    for data in assets:
        ft = data.get_asset()
        if not ft:
            continue
        wpo_dist = ft.get_editor_property("world_position_offset_disable_distance")
        cull = ft.get_editor_property("cull_distance")
        if wpo_dist <= 0 or wpo_dist > max_wpo_distance_cm:
            issues.append(f"{ft.get_name()}: WPO disable distance is {wpo_dist} cm (set 1500-{max_wpo_distance_cm} cm for VSM perf)")
        if "grass" in ft.get_name().lower() and cull.max <= 0:
            issues.append(f"{ft.get_name()}: Grass FoliageType has infinite CullDistance (set 1800-3800 cm)")
    return issues
```

---

## 5. Foliage Troubleshooting Matrix

| Symptom in Unreal | Root Cause | Fix |
|---|---|---|
| **Trees stay rigid in wind** | FBX re-imported with `VertexColorImportOption = IGNORE`, wiping `VC_Wind` | Re-import with `VertexColorImportOption.REPLACE` and verify `VertexColor` preview in StaticMesh Editor |
| **Leaf cards look like sharp intersecting cardboard** | UE recomputed flat normals on import | Re-import with `FBXNIM_IMPORT_NORMALS` so Blender radial canopy normals are preserved |
| **Massive GPU frame drop in forested levels** | Unbounded WPO invalidating VSM shadow pages every frame | Set `world_position_offset_disable_distance` (`1500–4500 cm`) on every FoliageType & PCG spawner |
| **Trees vanish / thin out at mid-range** | Nanite missing `Preserve Area` or LOD1/2 cards thinned without scale inflation | Enable `NaniteSettings.PreserveArea = True` or regenerate LODs via `procedural_foliage.py` (inflates LOD1/2 cards) |
| **Player / bullets blocked by invisible walls around tree tops** | Auto-convex collision wrapped the entire canopy | Disable `auto_generate_collision`; import trunk-only `UCX_SM_<Name>_01` |
| **Tree trunks float on hillsides** | `AlignToNormal` enabled on trees or zero Z-sink | Set `AlignToNormal = False` for trees and add `-20 cm` Z offset in PCG TransformPoints |
