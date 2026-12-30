---
name: bld-retopology
description: Production retopology for animation-ready, low-poly, quad-dominant meshes with proper edge loops and efficient polygon flow. Use after sculpting or high-poly modeling before rigging and UV work in Blender via MCP.
license: MIT
metadata:
  author: https://github.com/arjun988
  version: "1.0.0"
  domain: blender
  role: specialist
  triggers: retopo, retopology, edge loop, quad, topology, animation ready, poly reduction, remesh
  related-skills: character-artist, creature-artist, sculpting, uv-workflow
---

# Retopology

Clean, purposeful topology for deformation, UVs, and performance. Quad-dominant. Animation-ready.

## When to Use

- After sculpting high-poly characters/creatures
- Before rigging any deforming mesh
- Poly reduction while preserving silhouette
- Fixing topology from boolean or scan cleanup

## Downstream Rigging Contract & Camera-Distance Rule (Read Before Retopo)

Every retopology pass MUST carry two explicit inputs from the Production Brief:
1. **`rig_intent` (`static` vs. `deforming` + joint list):** If the mesh *will be skinned and rigged*, retopology is NOT just polygon reduction—every deforming region (elbows, knees, neck, shoulders, hips, fingers, face, tail) **must use evenly sized, contiguous quads with concentric bending loops**. Uneven quads, triangles, or n-gons across joints cause pinching, shading artifacts, and voids/holes once weights deform the mesh.
2. **`camera_distance` (`first-person` | `third-person` | `top-down/isometric`):** Decide how much geometry to strip vs. offload to normal/displacement/AO maps based on how close the game camera gets (see `../references/polycount-budgets.md`). Preserve silhouette edge rings on close-up heroes; strip micro-geometry aggressively on distant third-person/isometric actors and let baked maps do the work.

## Workflow

```
High-Poly Reference → Confirm rig_intent & camera_distance → Quad Retopo & Shrinkwrap Projection
    → Joint Edge-Loop Refinement → Pole & Sliver-Quad Cleanup → Rig-Ready Validation (--rigged)
    → UV & High-to-Low Bake Handoff
```

## Retopology Methods

| Method | Best For | Speed |
|--------|----------|-------|
| Manual (Poly Build tool) | Hero characters | Slow, best quality |
| Shrinkwrap retopo | Creatures, organic | Medium |
| Quad Remesh (voxel) | Quick blockout retopo | Fast, needs cleanup |
| Instant Meshes (external) | Background assets | Fast |
| Symmetry retopo | Bilateral characters | Medium |

**Production default:** Manual with shrinkwrap for hero; Quad Remesh + cleanup for background.

## Edge Loop Rules

- Loops follow muscle/deformation direction
- One loop per major form change
- Maintain even edge length in deformation zones
- Redirect loops at poles (minimum 3 edges meeting)
- Hide poles at back of head, armpits, groin

## Pole Management

| Location | Acceptable | Avoid |
|----------|------------|-------|
| Top of head | 3–5 pole | — |
| Inner eye corner | Redirect pole | Pole directly at corner |
| Shoulder | 3-edge pole hidden | Star pattern on deltoid |
| Back of knee | Pole in crease | Pole on front of knee |

## Triangle Policy

- Triangles OK on non-deforming static mesh
- Convert tris to quads on face, joints, fingers
- No n-gons on deforming surfaces
- Tris at hidden areas (scalp under hair, mouth interior)

## Polycount Targets

See `../references/polycount-budgets.md`. Retopo is where budget is enforced.

## Shrinkwrap Retopo Setup

```
1. Duplicate high-poly to reference collection (hidden in render)
2. Create retopo mesh with Poly Build / manual extrude
3. Shrinkwrap modifier → Target: high-poly
4. Snap to face with project individual elements
5. Validate shrinkwrap distance (no intersection)
```

## Validation Checklist

- [ ] `rig_intent` satisfied: quad ratio `>= 85%`, 0 n-gons on all deforming surfaces
- [ ] Even-sized deforming quads across elbows, knees, neck, shoulders, face, and fingers (minimal sliver quads >6:1)
- [ ] Edge loops support planned rig joints
- [ ] No non-manifold geometry
- [ ] Silhouette matches high-poly reference (verified via 6-panel Bake Parity sheet after baking)
- [ ] Polycount matches `camera_distance` budget
- [ ] Poles placed at acceptable locations
- [ ] Passes `validate_blender_asset.py` (`--no-ngons`, and `--rigged` once skinned)

## MCP Integration

1. Keep high-poly sculpt in `COL_Sculpt_HighPoly` and create retopo target in `COL_Geo_LowPoly` (see `bpy_recipes.md` Section 8B)
2. Run QuadriFlow / manual loop refinement + `SHRINKWRAP` (`NEAREST_SURFACEPOINT`, `ON_SURFACE`) onto high-poly via MCP
3. Verify quad ratio, 0 n-gons, and polycount via `validate_blender_asset.validate_active_scene()`
4. Unwrap UVs and hand off directly to Cycles Selected-to-Active baking (`bpy_recipes.md` Section 8C)
5. Compare baked low-poly vs. high-poly via `render_6panel_character_sheet()` (`bpy_recipes.md` Section 10)

## Constraints

### MUST DO
- Retopo before rigging deforming meshes
- Preserve silhouette vs high-poly reference
- Plan loops for facial expressions (characters)
- Enforce polycount budget
- Validate manifold before UV pass

### MUST NOT DO
- Auto-retopo without manual cleanup (hero assets)
- Leave n-gons on deformation surfaces
- Skip validation against reference
- Retopo without knowing rig requirements
- Uniform density (more density at face/hands)

## Reference Guide

| Topic | Reference | Load When |
|-------|-----------|-----------|
| Facial retopo | `references/facial-retopo.md` | Character faces |
| Game vs cinematic | `references/game-cinematic-topo.md` | Budget decisions |
