---
name: gamedev-threejs-graphics
description: "Upgrade Three.js browser games to studio-grade visuals: authored procedural model kits, RoomEnvironment IBL, onBeforeCompile surface shaders, HalfFloatType HDR bloom, desktop/mobile render budgets, and the calibrated 10-category visual scorecard."
author: Saikojin (SeikoClaw - adapted from threejs-game-skills MIT)
---

# Three.js AAA Graphics, Shaders & Visual Scorecard

Turn prototype Three.js scenes into authored, readable, budget-compliant browser visuals.

> **Core Rule:** Glow does not make primitives look AAA. Build authored forms first, then materials, then lighting, then effects—in that order.

## References & Calibration Anchors

Load each reference only when entering that sub-task:

| Resource | Read / inspect when |
| :--- | :--- |
| `references/authoring-recipes.md` | authoring hero, obstacle, reward, world-kit, or prop geometry; setting up lighting, tone mapping, shadows, and fog |
| `references/technical-art.md` | enforcing desktop/mobile render budgets (`<=300/150` calls, `<=750k/300k` tris, `<=60/40` textures), shared material roles, instancing/LOD, and imported GLB cleanup |
| `references/shader-cookbook.md` | implementing `RoomEnvironment` PMREM IBL, PBR material recipes, real vs. fake glass, `onBeforeCompile` + `customProgramCacheKey`, skies, and `HalfFloatType` HDR bloom |
| `references/visual-scorecard.md` | scoring active-play screenshots against `assets/scorecard-anchors/scene-1..3.jpg` and measured canvas metrics |
| `<this-skill-dir>/assets/scorecard-anchors/` | calibration anchor screenshots (`scene-1.jpg` = 1, `scene-2.jpg` = 2, `scene-3.jpg` = 2.5–3) |

## Workflow

1. **Baseline & Art Direction**: Capture active-play screenshots on target viewports (or lock art direction, camera scale, and hero targets for greenfield projects).
2. **Material Kit & World Architecture**: Establish shared material roles (`bodyPrimary`, `bodySecondary`, `trim`, `hazard`, `reward`, `shieldBoost`, `glass`, `emissiveSignal`, `groundContact`, `decalDark`/`decalLight`) so world and UI share one color/signal language.
3. **Local-First & Gemini-First Asset Sourcing**: Follow `references/asset-recovery-and-routing.md`—use local `llmworkbench` prompt expansion + local `effigy-asset-pipeline` / `blender-developer` / `polyhaven-assets` for 3D hero assets and PBR maps, Gemini (`image-generator`) for 2D concepts/skies/decals/UI art, and procedural Three.js kits (`InstancedMesh`) for repeated props and collision proxies.
4. **Lighting & Disciplined Post**: Add `RoomEnvironment` PMREM IBL, ACES/AgX tone mapping, tight shadow frustums, and selective `HalfFloatType` bloom (`threshold >= 1.05`) only after authored geometry reads clearly unlit/unbloomed.
5. **Delegate Combat/Ability VFX**: Hand multi-phase spells, explosions, shields, trails, and optical impact distortion to `gamedev-threejs-vfx`.
6. **Score with Measured Evidence**: Run `scripts/inspect_web_canvas.mjs --manifest artifacts/evidence.json` and evaluate all 10 categories in `references/visual-scorecard.md` using genre equivalents, anchor images, and pixel/budget metrics (`colorEntropyBits`, `edgeDensity`, `luminance.contrast`, `renderBudget`). Premium bar: no category `< 2`, average `>= 2.3`, zero automatic failures.

## Related Skills

- `gamedev-threejs-materials-lighting` — r186 PBR fundamentals and `HDRLoader` setup.
- `gamedev-threejs-vfx` — real-time AAA VFX starter kit and 2-pass `DepthTexture` shaders.
- `gamedev-threejs-debug` — diagnosing shader/bloom/GLB defects and frame bottlenecks.
- `game-design-critic` — SxS visual parity punch lists and Anti-Soft-Pass enforcement.
