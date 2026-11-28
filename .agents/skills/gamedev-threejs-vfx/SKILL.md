---
name: gamedev-threejs-vfx
description: "Author real-time AAA Three.js game VFX with a drop-in strict-TypeScript VFX starter kit: 5-beat choreography, anti-circle 3D topologies, 2-pass HDR DepthTexture soft particles and contact rims, procedural noise/curl-flowmap atlases, NaN-safe GLSL, dynamic trails/lightning, and ImpactPostPass."
author: Saikojin (SeikoClaw - adapted from threejs-game-skills MIT)
---

# Three.js AAA VFX Builder & Starter Kit

Build real-time browser VFX that read like crafted studio effects: bold non-circular 3D silhouettes, disciplined 5-beat timing, depth-softened scene integration, zero-allocation updates, and selective HDR bloom.

## References & Drop-In Starter Kit

Load only what the current VFX task requires:

| Resource | Read / copy when |
| :--- | :--- |
| `references/vfx-architecture.md` | designing 5-beat choreography, choosing distinct 3D silhouettes, wiring the 2-pass `DepthTexture` + `HalfFloatType` bloom + optical post pipeline, or checking desktop/mobile VFX budgets |
| `references/vfx-shaders-and-textures.md` | baking the shared 4-channel procedural noise/curl-flowmap/glint atlas, writing NaN-safe GLSL (`DEPTH_FADE_GLSL`, 2-phase flowmap advection, color-ramp erosion, SDF sigils), or tuning `ImpactPostPass` |
| `references/vfx-geometry-and-motion.md` | authoring parametric ribbons/domes/beams/shards, camera-facing fractal lightning & weapon trails, instanced burst/suction sparks, bone-anchored anticipation, and audio-VFX sync |
| `<this-skill-dir>/assets/vfx-kit/` | drop-in strict-TypeScript modules (`VfxTimeline.ts`, `ProceduralVfxTextures.ts`, `VfxGeometry.ts`, `VfxShaders.ts`, `ImpactPostPass.ts`, `index.ts`) ready to copy into `src/vfx/` |

## Six Non-Negotiable VFX Laws

1. **Shape and value before bloom:** Every effect must read as a crisp dark-to-bright silhouette with bloom disabled. Use a `HalfFloatType` MSAA `EffectComposer` with selective `UnrealBloomPass` (`threshold >= 1.05`, `radius` `0.22–0.34`, `strength` `0.25–0.45`).
2. **5-beat timing grammar:** Signature effects never pop in as flat loops: *Anticipation* (socket buildup / inward suction) → *Telegraph* (readable threat lane) → *Hold + Impact Climax* (50–110ms dip + 1–3 frame punch + optical shockwave) → *Sustained Payload* → *Cooling Aftermath* (scorch, embers, settling smoke).
3. **Anti-"spinning circle" topology diversity:** Distinct abilities/hazards use distinct 3D geometric silhouettes (linear rails, 60° cones, 90° orthogonal cages, spline-growth tendrils, catenary chains, cresting waves, sculpted summons, fault-line ruptures)—never recolored spinning toruses.
4. **Depth-softened scene integration:** Smoke, shields, beams, and domes sample an opaque pre-pass `DepthTexture` (`uHasDepth = 1.0` desktop; `0.0` low-end mobile fallback) to soften hard floor/wall clipping and paint contact rims. Always hide `vfxRootGroup` during the opaque depth pass to prevent WebGL feedback loops.
5. **Zero-alloc, NaN-safe, deterministic:** Pre-allocate `BufferGeometry`, `InstancedMesh` matrices, ribbon buffers (`DynamicDrawUsage`), and scratch math objects at init. Guard GLSL powers/normals (`pow(max(0.0001, x), p)`, `normalize(v + vec3(1e-5))`) because a single `NaN` fragment blacks out the entire `HalfFloatType` bloom framebuffer. Drive randomness from the game's seeded RNG and accumulated effect time.
6. **Character, camera & audio coupling:** Anchor anticipation to bones/sockets, drive reactive Fresnel rim/cloth gusts, emit hitstop/shake/FOV events to `gamedev-threejs-gameplay`, and align phase-specific SFX beats.

## Peak Combat VFX Budget Guardrails

| Budget Item | Desktop | Mobile |
| :--- | :--- | :--- |
| Additional VFX draw calls | `<= 45` | `<= 20` |
| Shared procedural VFX textures | `4` (`<= 384px`, baked once) | `4` (`<= 256px`) |
| Pooled VFX `PointLight`s | `<= 3` (intensity `0` at rest) | `0–1` (prefer floor light cards) |
| Stacked full-screen transparent overdraw | `<= 3` | `<= 1–2` |
| Opaque `DepthTexture` pre-pass | Enabled | Optional (`uHasDepth = 0.0` fallback) |
| `ImpactPostPass` | Enabled (dormant fast-path) | Shockwave/wash or bypassed on low-end |

## Verification

Capture unpaused motion sequences (not only paused stills) covering anticipation, impact climax, sustain, and aftermath; inspect with bloom on/off and check peak vs. idle renderer diagnostics via `scripts/inspect_web_canvas.mjs`.

## Related Skills

- `gamedev-threejs-graphics` — world/hero shaders, `RoomEnvironment` IBL, and render budgets.
- `gamedev-threejs-debug` — fixing HDR `NaN` bloom blackouts and `DepthTexture` feedback loops.
- `gamedev-threejs-gameplay` — event hooks, hitstop/trauma shake, and seeded RNG.
