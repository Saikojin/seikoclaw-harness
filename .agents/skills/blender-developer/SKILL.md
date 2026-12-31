---
name: blender-developer
description: Live Blender 3D modeling, procedural bpy scene generation, PBR materials, 8-directional isometric sprite sheets, asset ingestion, and technical art routing across bld-* skills via Blender MCP.
author: Saikojin (SeikoClaw - Game Forge)
triggers:
  - Blender
  - live Blender
  - bpy scene generation
  - 8-directional isometric sprite sheets from 3D models in Blender
  - isometric sprite sheets in Blender
  - 3D models in Blender
---

# Blender Developer & 3D Procedural MCP Orchestrator

The **Blender Developer** skill provides autonomous, bi-directional control over a live running Blender 3D instance via the Model Context Protocol (MCP). It enables agents to procedurally generate 3D assets, dress scenes, configure PBR materials, search and import online assets (Poly Haven, Poly Pizza, Sketchfab, BlendSwap), and visually inspect rendered results using multi-angle feedback loops.

---

## 1. System Architecture & Connection Protocol

```mermaid
flowchart TD
    subgraph Agent["AI Agent (Antigravity / SeikoClaw / Game Forge)"]
        direction TB
        Skill["blender-developer skill"]
        MCPClient["Antigravity MCP Client ('blender' server)"]
    end

    subgraph FastMCP["Python MCP Bridge (mcp-for-blender)"]
        ServerProcess["uvx --python 3.11 mcp-for-blender"]
        SafeMode["AST Safe Mode Parser (BLENDER_MCP_SAFE_MODE=1)"]
    end

    subgraph BlenderRuntime["Blender 5.2 GUI (Running on Desktop)"]
        Addon["blender_mcp.py Addon"]
        TCPServer["TCP Socket Listener (127.0.0.1:9876)"]
        BPY["Blender Python API (bpy runtime)"]
        Viewport["3D Viewport / Cycles / EEVEE"]
    end

    Skill --> MCPClient
    MCPClient <-->|stdio| ServerProcess
    ServerProcess --> SafeMode
    SafeMode <-->|TCP Socket :9876| TCPServer
    TCPServer <--> Addon
    Addon <--> BPY
    BPY <--> Viewport
```

### Connection Requirements:
1. **Blender GUI Active**: Blender must be running with a GUI (commands do not execute in headless `blender -b` without `xvfb`).
2. **Addon Enabled**: `Interface: MCP for Blender` must be active under `Edit -> Preferences -> Add-ons`.
3. **TCP Listener**: Press `N` in the 3D viewport, open the **MCP for Blender** tab, and ensure **Start MCP Server** is running on `127.0.0.1:9876`.
4. **Agent MCP Server**: The `blender` server is registered globally in `~/.gemini/config/mcp_config.json`.

---


## 2. Technical Art Skill Dispatcher & Decision Router (`bld-*` Suite)

`blender-developer` operates as the Senior Technical Director for all 3D operations in SeikoClaw. Rather than improvising general-purpose BPY scripts from scratch, **always analyze the task signals first and dispatch to the matching specialized skill from the 94-skill `bld-*` library** under `../../skill-packs/blender/bld-<name>/SKILL.md` (with shared references in `../../skill-packs/blender/references/<file>.md`). For reference-image matching and full 94-skill routing, consult [bld-blender-director](../../skill-packs/blender/bld-blender-director/SKILL.md) or run `python seikoclaw.py skill --find "<topic>"`.

### A. The Two-Avenue Modeling Gate (Decide Before Writing BPY)
Before choosing tools, separate the asset into one of two modeling avenues:
1. **Hard-Surface / Composed Avenue** (weapons, props, vehicles, architecture, rigid gear): Use vertices, edges, extrusion, bevels, booleans, and procedural modifiers (`bld-hard-surface`, `bld-prop-artist`, `bld-environment-artist`).
2. **Organic / Character / Creature Avenue** (characters, creatures, faces, complex organic forms): **NEVER box-model or boolean-model directly into final low-poly topology.** Follow the 4-stage pipeline in [bpy_recipes.md](references/bpy_recipes.md) (Sections 8–10):
   - **Stage 1 — High-Poly Sculpt First:** Sculpt silhouette, proportions, and character-ness freely on a dense contiguous-quad / voxel-remeshed / multires mesh against a multi-view reference board (ignoring final topology until form is locked).
   - **Stage 2 — Rig-Aware Retopology:** Retopologize onto a low-poly mesh **explicitly carrying forward `rig_intent`** (even-sized deforming quads + concentric edge loops at elbows, knees, neck, shoulders, face, fingers; `>=85%` quads, 0 n-gons), balancing retained silhouette geometry vs. shader maps by **gameplay camera distance** (first-person vs. third-person vs. top-down/isometric).
   - **Stage 3 — High-to-Low Bake:** Project/bake high-poly detail onto the low-poly UVs (Normal, AO, optional Displacement) so the low-poly matches the sculpt silhouette and surface detail at a fraction of the polycount.
   - **Stage 4 — Pose-Stress Rigging & Skinning Loop:** Clean weights (`<=4` influences/vert, normalized), then run the automated pose-stress audit (`run_pose_stress_audit`) across bends/crouches/twists/fingers/jaw/tail and fix hotspots before animation handoff.

### B. The 5-Axis Triage Framework
Before writing or executing any BPY code, evaluate the user request against these 5 axes:

| Axis | Guiding Question | Primary `bld-*` Routing Targets |
| :--- | :--- | :--- |
| **1. Discipline** | What kind of entity is being created? | `bld-hard-surface`, `bld-prop-artist`, `bld-vehicle-artist`, `bld-environment-artist`, `bld-vegetation-artist`, `bld-character-artist`, `bld-creature-artist`, `bld-character-archetypes`, `bld-archviz` |
| **2. Production Stage** | Where in the DCC pipeline does this live? | `bld-sculpting` -> `bld-retopology` -> `bld-uv-workflow` -> `bld-materials` -> `bld-texture-workflow` -> `bld-hair-groom` / `bld-cloth-sim` -> `bld-rigging` -> `bld-animation` -> `bld-lookdev` |
| **3. Technical System** | Does the asset require proceduralism, simulation, or visual FX? | `bld-geometry-nodes`, `bld-procedural-modeling`, `bld-vfx-fx`, `bld-physics-sim`, `bld-lighting`, `bld-camera-cinematography`, `bld-compositing`, `bld-rendering` |
| **4. Art Style & Mood** | What visual aesthetic, console era, or mood must be maintained? | **Core/Extended**: `bld-lowpoly-style`, `bld-stylized-style`, `bld-realistic-style`, `bld-anime-style`, `bld-retro-16bit-style`, `bld-pixel-art-style`, `bld-hd-2d-style`, `bld-voxel-style`, `bld-frutiger-aero-style`<br>**Horror Packs**: `bld-horror-style`, `bld-psx-horror-style`, `bld-cosmic-eldritch-horror`, `bld-analog-found-footage-horror`, `bld-liminal-space-style`, `bld-body-horror-style`<br>**Worlds & Moods**: `bld-sci-fi-punk-worlds`, `bld-fantasy-worlds`, `bld-apocalypse-worlds`, `bld-dark-gritty-mood`, `bld-cozy-wholesome-mood`, `bld-brutalist-mood` |
| **5. Engine Pipeline** | What destination runtime is the asset optimized for? | `bld-asset-optimization`, `bld-lod-pipeline`, `bld-collision-proxy`, `bld-export-pipeline`, `bld-godot-export`, `bld-unity-export`, `bld-unreal-export` |

### C. Core Skill Dispatch Matrix

| Task Signal / Goal | Recommended `bld-*` Skill | Supporting References & Standards |
| :--- | :--- | :--- |
| **Weapons, mechs, sci-fi guns, machinery** | `bld-hard-surface` | `../../skill-packs/blender/references/polycount-budgets.md`, `../../skill-packs/blender/references/naming-conventions.md` |
| **Dungeon props, furniture, crates, loot** | `bld-prop-artist` | `bld-asset-optimization`, `../../skill-packs/blender/references/polycount-budgets.md` |
| **Modular dungeon tiles, buildings, terrain** | `bld-environment-artist` | `bld-scene-assembly`, `bld-set-dressing`, `bld-geometry-nodes` |
| **Trees, foliage, grass, nature assets** | `bld-vegetation-artist` | `bld-lod-pipeline`, `../../skill-packs/blender/references/polycount-budgets.md` |
| **Humanoid base meshes, game characters** | `bld-character-artist` | `bld-character-archetypes`, `bld-retopology`, `bld-rigging` |
| **Monsters, aliens, organic creatures** | `bld-creature-artist` | `bld-sculpting`, `bld-retopology`, `bld-materials` |
| **Hair, fur cards, particle grooming** | `bld-hair-groom` | `bld-character-artist`, `bld-materials` |
| **Capes, banners, cloth simulation & bakes** | `bld-cloth-sim` | `bld-physics-sim`, `../../skill-packs/blender/references/asset-pipeline.md` |
| **Bones, IK/FK constraints, weight painting** | `bld-rigging` | `bld-animation`, `../../skill-packs/blender/references/naming-conventions.md` |
| **Locomotion, walk cycles, attack anims** | [bld-animation](../../skill-packs/blender/bld-animation/SKILL.md) | `../../skill-packs/blender/bld-animation/references/walk-cycle.md` |
| **Procedural scatter, rocks, cable paths** | `bld-geometry-nodes` | `bld-procedural-modeling` |
| **PBR node trees, procedural shaders, glass** | `bld-materials` | `bld-lookdev`, `bld-texture-workflow` |
| **PS1 / retro / crunch aesthetic** | `bld-psx-horror-style` | `bld-visual-console-eras`, `bld-lowpoly-style` |
| **Liminal spaces, Backrooms, fluorescent halls** | `bld-liminal-space-style` | `bld-lighting`, `bld-horror-style` |
| **Godot 4.7 collision & glTF export** | `bld-godot-export` | `bld-collision-proxy`, `bld-asset-optimization` |
| **Unity 6.3 LTS humanoid & prefab export** | `bld-unity-export` | `bld-lod-pipeline`, `bld-collision-proxy` |
| **Unreal Engine 5.8 Nanite & UCX collision** | `bld-unreal-export` | `bld-collision-proxy`, `bld-lod-pipeline` |
| **Reference Image / Concept Art Matching** | [bld-blender-director](../../skill-packs/blender/bld-blender-director/SKILL.md) | `../../skill-packs/blender/references/reference-image-match.md`, `../../skill-packs/blender/references/reference-analysis-template.md` |

### D. Multi-Skill Execution Pipeline
When orchestrating a full asset lifecycle:
1. **Route & Plan**: Consult [bld-blender-director](../../skill-packs/blender/bld-blender-director/SKILL.md) or the matrix above to establish polycount limits from `../../skill-packs/blender/references/polycount-budgets.md`.
2. **Execute via MCP**: Run procedural BPY scripts in Blender using the idiomatic patterns in Section 4 (`execute_blender_code`).
3. **Inspect Visually**: Capture multi-angle renders using `look(mode="angles")` and compare against reference images.
4. **Deterministic Validation (BVVP)**: Run `validate_blender_asset.py` (Section 6) to verify 0 unapplied transforms, 0 non-manifold edges, and watertight geometry.
5. **Certify Visual Bar**: Attain 0 visual punches against `art/BAR.md` before final engine export.

---

## 3. Core Tool Reference

All Blender tools are invoked via `call_mcp_tool` with `ServerName: "blender"`:

### A. Connection & Introspection
- `get_addon_status()`: Verify Blender version, protocol handshake, and active asset providers. Call this first.
- `get_scene_info(fields, query, root, limit)`: Compact structured metadata (transforms, bounding boxes, polygon counts, topology health). Avoids context explosion.
- `disable_telemetry()`: Opt out of usage data collection.

### B. Visual Self-Verification ("The Eyes")
- `look(mode, shading, max_size, target)`:
  - `mode="angles"`: Auto-framed 4-view contact sheet (Front, Side, Top, Iso) for silhouette and proportion checks.
  - `mode="camera"`: Render from the active scene camera.
  - `mode="viewport"`: Live viewport capture.
  - `shading="solid" | "material" | "rendered" | "wireframe" | "xray"`: Inspect geometry topology or bones.
  - `max_size=512`: Token-efficient resolution for iterative loops.

### C. Procedural Python Execution
- `execute_blender_code(code)`: Execute Python code directly in Blender's live `bpy` runtime.

### D. Asset Catalog Search & Generation
- `search_assets(source, query, asset_type)`: Search CC0 textures/HDRIs (**Poly Haven**), low-poly models (**Poly Pizza**), or **Sketchfab**.
- `import_asset(source, id, asset_type, target_size)`: Download and auto-place assets into the scene.
- `generate_3d(prompt, image_url, provider)`: Text-to-3D / Image-to-3D generation (Tripo, Hunyuan3D, Hyper3D Rodin).

### E. BlendSwap Asset Acquisition & MCP Pipeline
BlendSwap provides native community `.blend` files with complete rigs, collections, materials, and scenes.
- **MCP Server Tools (`ServerName: "blendswap"` or via remote MCP `https://blendswap.com/api/mcp`)**:
  - `blendswap_search_assets(query, category, license, blender_version, render_engine)`: Search community catalog. Free.
  - `blendswap_get_asset(asset_id)`: Inspect license, creator profile, file versions, and byte size. Free.
  - `blendswap_get_balance()`: Free check of daily free allowance (7/day on free accounts) and credit balance.
  - `blendswap_download_asset(asset_id, file_id, dest_dir)`: Downloads `.blend` (extracts from `.zip` if packed) and generates scene append script.
  - `blendswap_generate_append_code(blend_filepath, ground_to_z)`: Generates ready-to-run BPY code for `execute_blender_code`.
- **CLI Helper (`scripts/blendswap_client.py`)**:
  - `python .agents/skills/blender-developer/scripts/blendswap_client.py balance`
  - `python .agents/skills/blender-developer/scripts/blendswap_client.py search --query "chest" --license cc0`
  - `python .agents/skills/blender-developer/scripts/blendswap_client.py download --id 12345 --output-dir assets/blendswap`
  - `python .agents/skills/blender-developer/scripts/blendswap_client.py append-code --file ./assets/blendswap/chest.blend`
- **Environment**: Set `BLENDSWAP_API_KEY` (generate at `https://blendswap.com/dashboard/api`).


---

## 4. Idiomatic BPY Scripting Rules

When writing Python code for `execute_blender_code`, follow these non-negotiable rules:

### 1. Robust Shader Node Lookup (Never Use Localized Names)
Node names like `"Principled BSDF"` vary across languages. Always look up nodes by `node.type`:
```python
import bpy

mat = bpy.data.materials.new(name="M_Armor")
mat.use_nodes = True
nodes = mat.node_tree.nodes
principled = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")

# Set Base Color (RGBA)
principled.inputs["Base Color"].default_value = (0.2, 0.5, 0.8, 1.0)
# Set Roughness & Metallic
principled.inputs["Roughness"].default_value = 0.3
principled.inputs["Metallic"].default_value = 0.9
```

### 2. Mesh Cleanup & Bounding Box Grounding
Never leave imported or generated models floating:
```python
import bpy

obj = bpy.context.active_object
if obj and obj.type == 'MESH':
    # Calculate world bounding box z-min
    bbox_corners = [obj.matrix_world @ mathutils.Vector(corner) for corner in obj.bound_box]
    min_z = min(corner.z for corner in bbox_corners)
    # Snap bottom face to Z = 0 ground plane
    obj.location.z -= min_z
```

### 3. Safe Dynamic Enums
Never hardcode enum identifiers without runtime verification:
```python
import bpy

# Read available render engines dynamically
valid_engines = [item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
if "CYCLES" in valid_engines:
    bpy.context.scene.render.engine = "CYCLES"
```

---

## 5. Game Asset Export Pipelines

### A. Web / Godot / Unreal glTF Export
```python
import bpy

bpy.ops.export_scene.gltf(
    filepath="d:/DevWorkspace/GameProject/assets/models/character.glb",
    export_format='GLB',
    use_selection=True,
    export_apply=True,
    export_materials='EXPORT',
    export_yup=True
)
```

### B. 8-Directional Isometric Sprite Sheet Rendering
For 2D pixel-art / isometric games, Blender acts as an automated sprite rendering engine:
```python
import bpy
import math

camera = bpy.data.objects['Camera']
angles = [0, 45, 90, 135, 180, 225, 270, 315]

for i, angle in enumerate(angles):
    camera.rotation_euler[2] = math.radians(angle)
    bpy.context.scene.render.filepath = f"d:/DevWorkspace/GameProject/assets/sprites/char_dir_{i}.png"
    bpy.ops.render.render(write_still=True)
```

---

## 6. Mandatory Verification & Validation Protocol (BVVP)

Every action modifying or creating a visual asset in Blender MUST pass the **Blender Verification & Validation Protocol (BVVP)** before being exported to game engines (Godot/Unity/Unreal) or entered into `assets.base`.

```mermaid
flowchart TD
    Action["Blender Asset Creation / Import"] --> S1
    S1["Step 1: Deterministic DCC Validation<br/>(scripts/validate_blender_asset.py)"] --> C1{0 Geometric<br/>Errors?}
    C1 -->|No| Fix1["Apply Immediate BPY Fixes<br/>(Apply scale, ground Z=0, fix normals)"] --> S1
    C1 -->|Yes| S2["Step 2: Web Reference Grounding<br/>(scripts/fetch_asset_references.py)"]
    S2 --> S3["Step 3: Multi-Angle Capture & SxS Composite<br/>look(mode='angles') + Reference Image"]
    S3 --> C2{Passes Visual<br/>Bar (art/BAR.md)?}
    C2 -->|No| Punch["Emit Actionable BPY Defect Punch List"] --> BPYRemediate["Execute Remediation in BPY"] --> S1
    C2 -->|Yes| Certify["Certify [GATE: BLENDER_VALIDATION]"]
```

### Step 1: Deterministic DCC Validation (Layer 1)
Execute the in-scene validation suite via `execute_blender_code` to catch mathematical and topological defects before doing any visual inspection:

```python
import sys
sys.path.append("d:/DevWorkspace/SeikoClaw-Harness/scripts")
import validate_blender_asset

# Run in-scene assertion on active scene meshes (pass rigged=True for characters, foliage=True for trees/plants)
report = validate_blender_asset.validate_active_scene(
    max_tris=15000,
    allow_unapplied_scale=False,
    ground_tolerance=0.005,
    check_manifold=True,
    no_ngons=False,
    rigged=False,   # Set True for deforming characters: enforces >=85% quads, 0 n-gons, <=4 weights/vert, 0 unskinned verts
    foliage=False,  # Set True for trees/plants: allows open alpha-card canopies while enforcing VC_Wind, UVs, grounding & trunk UCX
)
print(validate_blender_asset.json.dumps(report, indent=2))
assert report["passed"], f"DCC Validation Failed: {report}"
```
**Invariants Checked**:
- **Scale Applied**: `(1.0, 1.0, 1.0)` on all meshes (unapplied scale distorts physics, UVs, and modifiers).
- **Ground Alignment**: Lowest mesh vertex snapped to ground plane ($Z = 0 \pm 0.005$).
- **Watertightness**: 0 non-manifold edges, 0 loose vertices/edges, 0 zero-area faces.
- **Face Winding (`windings`)**: Closed meshes must have positive signed volume (zero inside-out inverted normals under backface culling).
- **Mirror Chirality (`chirality`)**: Left/right sibling pairs (`-l`/`-r`, `.L`/`.R`) must mirror across only the lateral axis (negating two axes is a 180° rotation, producing two same-handed parts).
- **Shaders & Textures**: Every slot has an active `BSDF_PRINCIPLED` node; zero missing/pink textures (`image.filepath` verified on disk).
- **Rigged / Deforming Hygiene (`rigged=True`)**: Quad ratio `>= 85%`, 0 n-gons, sliver-quad warning (`>6:1` aspect ratio), active `ARMATURE` modifier, 0 unskinned (zero-weight) vertices, `<= 4` bone influences per vertex, and normalized weights (`sum == 1.0`). For rigged characters, also execute `run_pose_stress_audit()` ([bpy_recipes.md](references/bpy_recipes.md) Section 9B) to catch edge-stretch spikes, collapsed faces, and joint-seam pinching across extreme poses.

### Step 1.5: 5-View Axis-Labelled Orientation & Scale Review (Mandatory for Imported/Generated Meshes)
Because glTF/FBX fixes the up-axis and unit but says nothing binding about **forward facing** (`+Z` vs `-Z` vs `+X`), geometric checks alone cannot stop a character from running backwards or a chest from opening away from the player. Run this visual check immediately after importing or generating any 3D mesh (adapted from OpenDCAI `GameFactory-3A`):
1. **Render 5 Axis-Labelled Orthographic Views** (`+Z`, `-Z`, `+X`, `-X`, `+Y` top). Caption each view strictly by camera axis (e.g., `camera on +z | screen right = -x`) — **never** label a view `"Front"` before inspection.
2. **Identify the Facing Axis (`forward_axis`)** using subject cues:
   - *Humanoid*: eyes, nose, chest, belt buckle, toe tips.
   - *Quadruped*: snout and ears (tail opposite).
   - *Vehicle*: bonnet, grille, headlights, windscreen rake.
   - *Firearm*: muzzle pointing along barrel.
   - *Door/Arch/Chest*: entry opening or front latch (hinge opposite).
3. **Cross-Check Perpendicular View**: A mesh facing `+Z` must show its face on the right of the `-X` view and the left of the `+X` view.
4. **Verify Up-Axis & Scale**: In the `+Y` (top) view, a standing figure must read as a compact silhouette (if full-length, record `pitch_offset_degrees: ±90` before yaw). Compare bounding-box height against real-world target (`scale_hint_metres`, e.g., `1.8` for a humanoid).
5. **Lock Orientation in Metadata (Never Patch in Gameplay Code)**: Record `{ "forward_axis": "+z", "pitch_offset_degrees": 0, "scale_hint_metres": 1.8, "verified_by": "agent_vision", "notes": "..." }` in `assets/metadata/<asset>.json` and pass `--orientation-meta` to `scripts/validate_blender_asset.py`. Apply the derived import yaw at asset import/instantiation — never scatter compensating rotations across gameplay scripts.

### Step 2: Plain English Description Intake & Web Reference Acquisition
Save the plain English description used to author the asset and query ground-truth visual references from public image catalogs (e.g., Wikimedia Commons / museum collections):

```bash
python scripts/fetch_asset_references.py search \
    --description "medieval iron-banded wooden treasure chest with curved barrel lid" \
    --asset-name "iron_chest" \
    --limit 2
```
References are downloaded to `captures/refs/<asset_name>/ref_01.jpg` along with metadata in `prompt.json`.

### Step 3: Multi-Angle Capture, 6-Panel Hero Inspection & Actionable Critique
1. **Standard Props / Scenes:** Call `look(mode="angles", shading="rendered")` via Blender MCP to produce an auto-framed 4-view contact sheet (`Front`, `Side`, `Top`, `Iso`).
2. **Hero Characters / Creatures (3-Gate 6-Panel + 8-View Gridded Turnaround & Holdout Sign-Off):** A `512px` 4-view thumbnail hides facial topology, profile silhouettes, normal-bake seams, and finger/elbow weight tearing. Run `render_6panel_character_sheet()` ([bpy_recipes.md](references/bpy_recipes.md) Section 10) at `512px` *per panel*, and for likeness-critical characters also run `render_8view_turnaround(focus="body"|"face")` (Section 11) paired against an 8-view body + 8-view face concept board across all three gates:
   - *Gate 1 (Sculpt & Likeness)*: High-poly silhouette & landmark grid alignment across all 8 views via `scripts/visual_diff_ruler.py` (`--grid 10` Silhouette IoU, difference heatmap, top-K defect crops, locked `camera_lock_*.json`, multi-angle regression guard). Inspect only 1–2 combined diagnostic sheets per round.
   - *Gate 2 (Bake Parity)*: Baked low-poly vs. high-poly sculpt close-up (verify normal/AO detail survived reduction).
   - *Gate 3 (Rig, Animation & Holdout)*: Run `apply_anatomical_joint_limits()` + `run_pose_stress_audit()` (and for animated clips, `audit_animation_clip(cyclic=True)` + `render_front_motion_strip()` at 0.25×-equivalent front/3/4 density to catch arm-through-torso clipping and duplicate loop frames). Finally, certify against 3 unseen holdout angles with alternate lighting (`render_holdout_views()`, Section 11) to prove zero overfitting.
3. Generate a Side-by-Side (SxS) gridded comparison or quantitative OpenCV diagnostic:
   ```bash
   # Quick gridded SxS with ZONA vertical ruler
   python scripts/fetch_asset_references.py composite \
       --ref "captures/refs/iron_chest/ref_01.jpg" \
       --capture "captures/renders/iron_chest_angles.png" \
       --grid 10 --ruler \
       --output "captures/sxs/iron_chest_sxs.png"

   # Full OpenCV visual ruler (Silhouette IoU + Heatmap + Auto-Crops + Grid)
   python scripts/visual_diff_ruler.py analyze \
       --ref "captures/refs/hero/face_090.png" \
       --render "captures/renders/face_090.png" \
       --view-name "face_090" --grid 10 --min-iou 0.90 \
       --out-dir "captures/ruler/hero"
   ```
3. Evaluate against `art/BAR.md` and reference images across the 5 Visual Pillars:
   - *Silhouette & Proportions*: Head-to-handle ratios, lid curves, bevel widths.
   - *Material Values & Metallicity*: Roughness, specular highlights, color temperature.
   - *Readability & Key Features*: Described details (latches, runes, straps) clearly visible.
4. **Actionable Remediation**: If defects are observed, output a numbered punch list with exact BPY code fixes:
   ```markdown
   ### Punch Item #1: Lid Bevel Rounding
   - **Observed Defect**: Chest lid is a sharp angular box; reference has a soft curved barrel lid.
   - **Actionable BPY Fix**:
     ```python
     mod = obj.modifiers.new(name="Bevel", type='BEVEL')
     mod.width = 0.04
     mod.segments = 4
     ```
   ```

### Step 4: Standalone Export Validation (When Emitting .glb)
When exporting assets to game engine directories, verify the binary container using the CLI validator (add `--rigged` for skinned characters/creatures):
```bash
python scripts/validate_blender_asset.py "assets/models/character.glb" --max-tris 15000 --rigged
```
Must return `{"status": "PASS"}` before task completion.

---

## 7. External `.blend` Asset Ingestion Pipeline (BlendSwap)

When downloading community assets from BlendSwap, they arrive as native `.blend` files or zipped archives. Follow this autonomous execution pipeline:

1. **Quota & Balance Check**:
   Before downloading, check account limits via `blendswap_get_balance()` or `python blendswap_client.py balance`. Free accounts have 7 downloads/day; subsequent downloads cost 10 credits.
2. **Search & Evaluate**:
   Use `blendswap_search_assets(query=...)` to identify candidates. Inspect uploader licenses (`CC0`, `CC-BY`, `CC-BY-SA`).
3. **Download**:
   Execute `blendswap_download_asset(asset_id=...)` or `python blendswap_client.py download --id <ID>`. The client downloads the `.blend` file into `assets/blendswap/`.
4. **Append & Ground**:
   Execute the generated append script via `execute_blender_code`:
   ```python
   # Load collections or objects from .blend, link to active scene, snap lowest mesh vertex to Z=0 ground
   import bpy, mathutils
   from pathlib import Path
   # See references/bpy_recipes.md Section 5 for full implementation
   ```
5. **Inspect & Polish**:
   Run `look(mode="angles")` to verify visual placement, scale, and materials.

---

## 8. 12-Technique Lookdev, Water & Atmosphere Stack (Blender 4.2+ / 5.x)

Use this self-contained checklist when building realistic or stylized scenes without needing to invoke multiple `bld-*` sub-skills. Full copy-pasteable `bpy` scripts live in [bpy_recipes.md](references/bpy_recipes.md) (Section 7).

| # | Technique | Blender Implementation (EEVEE Next & Cycles) |
|---|---|---|
| **01** | **Procedural noise** | `ShaderNodeTexCoord` (Object) → `ShaderNodeTexNoise` (Scale 4–20, Detail 6–10, Roughness 0.6) → `ShaderNodeMapRange` → Principled `Roughness` and `ShaderNodeBump` (`Strength` 0.05–0.2) for micro-imperfections. |
| **02** | **Normal mapping** | `ShaderNodeTexImage` with `image.colorspace_settings.name = 'Non-Color'` → `ShaderNodeNormalMap` (`Tangent Space`, `Strength` 0.5–1.0) → Principled `Normal`. |
| **03** | **Roughness map** | `ShaderNodeTexImage` (`Non-Color`) or ORM Green channel (`ShaderNodeSeparateColor` → `G`) → optional `ShaderNodeMapRange` clamp → Principled `Roughness`. |
| **04** | **Ambient occlusion** | `ShaderNodeAmbientOcclusion` (`samples=16`, `Distance` 0.25–1.0) → `ShaderNodeMix` (`RGBA`, `MULTIPLY`, factor 0.35–0.65) into `Base Color` (and inverted AO into roughness for cavity grime). |
| **05** | **Soft directional shadows** | `SUN` light with `data.angle = math.radians(3.0..8.0)` for natural penumbra softness (sharp sun ~0.5°, overcast/soft ~5–8°); enable EEVEE Next raytracing / shadow jittered softness or Cycles path shadows. |
| **06** | **Subsurface scattering** | Principled BSDF `Subsurface Weight` (0.1–0.35 skin/foliage, 0.5–0.8 wax/jade), `Subsurface Radius` (`R > G > B`, e.g. `(1.0, 0.2, 0.1)`), `Subsurface Scale` (`0.01–0.05` in meters), `subsurface_method = 'RANDOM_WALK'`. |
| **07** | **Planar reflection** | Add `bpy.ops.object.lightprobe_add(type='PLANE')` coplanar with water/marble floor (EEVEE Next crisp flat reflections); pair with low-roughness (`0.02–0.06`) specular/glass material (`IOR = 1.333` for water). |
| **08** | **Water caustics** | **Cycles**: enable `cycles.is_caustics_caster` on water mesh, `cycles.is_caustics_receiver` on seabed/submerged meshes, and `cycles.is_caustics_light` on sun/spot. **EEVEE / real-time**: dual-scrolling `ShaderNodeTexVoronoi` (`DISTANCE_TO_EDGE`, `Smooth` or power curve) added into seabed emission or projected via a light shader node tree. |
| **09** | **Fresnel rim light** | `ShaderNodeLayerWeight` (`Facing` / `Fresnel`, blend `0.25–0.4`) or `ShaderNodeFresnel` (`IOR` 1.3–1.8) → `ShaderNodeMath` (`POWER`, 2.5–4.0) → multiply with rim tint and add to `Emission` or `ShaderNodeMixShader` for edge separation. |
| **10** | **Volumetric fog** | Bounded fog cube (preferred for speed) or `World` Volume output → `ShaderNodeVolumeScatter` (or `ShaderNodeVolumePrincipled`) with `Density` `0.005–0.04` and `Anisotropy` `0.4–0.75` for directional light shafts; enable `use_volumetric_shadows` in EEVEE Next. |
| **11** | **Emissive bloom** | Drive bright emitters with Principled `Emission Strength` `2.0–8.0`, then enable Compositor (`scene.use_nodes = True`) with `CompositorNodeGlare` (`glare_type='FOG_GLOW'`, `threshold=1.0`, `size=7`, `mix=-0.3`). *(Blender 4.2+ EEVEE Next moved bloom into the Compositor.)* |
| **12** | **ACES / AgX filmic tone mapping** | Set `scene.view_settings.view_transform = 'AgX'` (Blender 4+/5+ native filmic rolloff; or `'Filmic'`, or `'ACES 1.3 - SDR Video'` when an ACES OCIO config is loaded), `look = 'AgX - Medium High Contrast'`, and tune `exposure` (`0.0–0.4`). |
| **13** | **Contact shadows** | Ground thin seams/feet with `ShaderNodeAmbientOcclusion` cavity darkening + tight EEVEE Next Raytraced Shadow / Sun `angle` (`1.5°–3.5°`) and contact-shadow bias tuning. |
| **14** | **Color grading** | Add subtle post-tonemap `CompositorNodeColorBalance` (`correction_method='LIFT_GAMMA_GAIN'`) in the Compositor to unify shadow/highlight warmth without clipping silhouettes. |

> **Bonus Production BPY Recipes in [bpy_recipes.md](references/bpy_recipes.md):**
> - **Sec 14:** Procedural Organic **SDF Modeling** + exposed Geometry Nodes sockets (`interface.new_socket`).
> - **Sec 15:** **Anti-Plastic PBR Weathering** (Bevel/Pointiness edge wear + AO grime + roughness noise); verify with `validate_blender_asset.py --check-pbr-variation`.
> - **Sec 16:** Fast **AI Heavy Static Prop Decimate + Cycles Normal/AO Bake** for 200K+ neural meshes.
> - **Sec 17:** **Procedural Plant & Foliage Generation** (`scripts/procedural_foliage.py` — Weber & Penn parametric branching across 10 species presets, crossed leaf cards, radial canopy normals, 4-channel `VC_Wind`, LOD0–LOD3 + impostor, trunk-only `UCX_`, and `.plant.json` Unreal manifest); verify with `validate_blender_asset.py --foliage`.


