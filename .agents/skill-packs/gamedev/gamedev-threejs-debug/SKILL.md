---
name: gamedev-threejs-debug
description: "Diagnose and profile Three.js WebGL/WebGPU browser game defects: blank canvases, HDR bloom NaN blackouts, 8-bit composer clamping, DepthTexture feedback loops, GLB spurious COLOR_0 black meshes, Mixamo Z-up bind mismatches, SwiftShader detection, and GPU/CPU frame bottlenecks."
author: Saikojin (SeikoClaw - adapted from threejs-game-skills MIT)
---

# Three.js Debug & Performance Profiler

Isolate WebGL/Three.js root causes rapidly and optimize measured bottlenecks without breaking playability or visual fidelity.

## Reference

Read `references/debug-playbook.md` for the full Symptom → Root Cause → First Check table, ordered blank-canvas triage, asset/audio/physics/mobile checklists, profiling sequence, and `window.__THREE_GAME_DIAGNOSTICS__` schema.

## High-Signal Failure Matrix (Check First)

| Symptom | Root Cause | First Check |
| :--- | :--- | :--- |
| Black screen only when bloom is enabled or a shader enters view | **HDR `NaN` blackout** poisoning `HalfFloatType` bloom mip chain | Toggle `bloomPass.enabled = false`; replace `pow(x, p)` with `pow(max(0.0001, x), p)` / `x * x` and guard `normalize(v + vec3(1e-5))` |
| Bloom ignores `emissiveIntensity > 1` or washes out walls | **8-bit `EffectComposer` clamping** (`UnsignedByteType` default) | Use `WebGLRenderTarget(w, h, { type: THREE.HalfFloatType, samples: 4 })` and `threshold >= 1.05` |
| Black canvas + `GL_INVALID_OPERATION: Feedback loop` | **DepthTexture feedback loop** from VFX mesh visible during depth pass | Set `vfxRootGroup.visible = false` during `depthTarget` render pass |
| Imported GLB submesh/cloak renders pitch black | **Spurious `COLOR_0` attribute** treated as `vertexColors` | Inspect `mesh.geometry.attributes.color`; set `mat.vertexColors = false; mat.needsUpdate = true` |
| Character flips 90° face-down on Mixamo clip playback | **Blender Z-up Hips bind mismatch** | Premultiply retargeted `Hips.quaternion` keyframes by `targetHips.quaternion` |
| Canvas drag/orbit dead over portions of screen | **HUD overlay swallowing pointer events** | Set `pointer-events: none` on overlay container; `pointer-events: auto` only on interactive buttons |
| Great local FPS, terrible Playwright FPS | **SwiftShader software fallback** (`chromium_headless_shell`) | Check `gpu.softwareRendered` via `scripts/inspect_web_canvas.mjs`; run `npx playwright install --no-shell chromium` |

## Profiling Discipline

1. Reproduce on the **production preview** (`npm run build && npm run preview`), never only the dev server.
2. Baseline one fixed state using `scripts/inspect_web_canvas.mjs` (`calls`, `triangles`, `geometries`, `textures`, GPU renderer, frame time).
3. Classify the bottleneck (CPU sim/alloc, GPU draw calls, fragment overdraw/DPR/post, vertex/shadow density, GPU memory, or bundle/network).
4. Change one variable at a time, re-measure the exact same state, and confirm zero visual or gameplay regressions.

## Related Skills

- `gamedev-threejs-vfx` — NaN-safe shader guidelines and 2-pass `DepthTexture` pipeline.
- `gamedev-threejs-graphics` — render budgets, instancing, and LOD rules.
- `gamedev-threejs-gltf-loading` — DRACO/KTX2/Meshopt loader setup and `AnimationMixer` pitfalls.
- `seikojin-qa` — real-GPU browser verification and evidence manifests.
