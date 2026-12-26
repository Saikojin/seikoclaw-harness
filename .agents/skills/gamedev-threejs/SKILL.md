---
name: gamedev-threejs
description: Three.js and WebGL/WebGPU game development hub. Routes scene setup, PBR materials/lighting, glTF loading, gameplay loops, custom shaders/graphics, VFX particles, and debugging to specialist playbooks.
---

# Three.js Game Development Hub

Unified router for Three.js and WebGL/WebGPU 3D game development. Dispatches to the 7 specialist playbooks under `.agents/skill-packs/gamedev/`.

## Signal -> Playbook Dispatch

| Signal / Task | Specialist Playbook |
|---|---|
| Renderer, camera, resize loop, OrbitControls, canvas setup | [gamedev-threejs-scene-setup](../../skill-packs/gamedev/gamedev-threejs-scene-setup/SKILL.md) |
| PBR materials, HDRI environment maps, shadows, tone mapping | [gamedev-threejs-materials-lighting](../../skill-packs/gamedev/gamedev-threejs-materials-lighting/SKILL.md) |
| glTF/GLB loading, Draco/KTX2 compression, skeletal animation | [gamedev-threejs-gltf-loading](../../skill-packs/gamedev/gamedev-threejs-gltf-loading/SKILL.md) |
| Input, raycasting, collision, fixed-timestep game loop | [gamedev-threejs-gameplay](../../skill-packs/gamedev/gamedev-threejs-gameplay/SKILL.md) |
| Custom GLSL/TSL shaders, post-processing, instancing, LOD | [gamedev-threejs-graphics](../../skill-packs/gamedev/gamedev-threejs-graphics/SKILL.md) |
| Particles, trails, billboards, explosions, weather VFX | [gamedev-threejs-vfx](../../skill-packs/gamedev/gamedev-threejs-vfx/SKILL.md) |
| Draw calls, memory leaks, dispose(), FPS profiling, WebGL errors | [gamedev-threejs-debug](../../skill-packs/gamedev/gamedev-threejs-debug/SKILL.md) |

## 12-Technique 3D Lookdev Stack (Quick Reference — r184+)

Full copy-pasteable TypeScript/GLSL recipes live in [shader-cookbook.md](../../skill-packs/gamedev/gamedev-threejs-graphics/references/shader-cookbook.md) and [materials-lights-table.md](../../skill-packs/gamedev/gamedev-threejs-materials-lighting/references/materials-lights-table.md):

| # | Technique | Three.js Pattern |
|---|---|---|
| **01** | **Procedural noise** | Tileable FBM/Voronoi noise texture or GLSL hash/FBM via `onBeforeCompile` modulating `roughnessFactor` and bump. |
| **02** | **Normal mapping** | `MeshStandardMaterial({ normalMap, normalScale })` (OpenGL `+Y` tangent space; `NoColorSpace`). |
| **03** | **Roughness map** | `MeshStandardMaterial({ roughnessMap, roughness: 1.0 })` (green channel, linear `NoColorSpace`). |
| **04** | **Ambient occlusion** | `MeshStandardMaterial({ aoMap, aoMapIntensity })` (requires `uv1` / `uv2`) or baked `vertexColors` AO. |
| **05** | **Soft directional shadows** | `DirectionalLight` with tight ortho frustum + `renderer.shadowMap.type = THREE.PCFShadowMap` (soft since r182), `mapSize` 1024–2048, `normalBias`. |
| **06** | **Subsurface scattering** | `MeshPhysicalMaterial({ transmission, thickness, attenuationColor, attenuationDistance })` for thick translucents, or backlit wrap-SSS `onBeforeCompile` for foliage/skin/wax. |
| **07** | **Planar reflection** | `Reflector` (`three/addons/objects/Reflector.js`) at half-res for mirror-flat water/floors, layered under semi-transparent Fresnel water. |
| **08** | **Water caustics** | Dual-panning Voronoi/interference GLSL projected in world XZ on underwater seabeds (`totalEmissiveRadiance`) or water depth shader. |
| **09** | **Fresnel rim light** | `onBeforeCompile` `#include <emissivemap_fragment>`: `pow(max(0.0001, 1.0 - saturate(dot(N, V))), uRimPower) * uRimColor`. |
| **10** | **Volumetric fog** | `scene.fog = new THREE.FogExp2(color, 0.015)` for depth haze + additive Fresnel-faded light-shaft cones (`depthWrite: false`) or raymarched fog pass. |
| **11** | **Emissive bloom** | `HalfFloatType` `EffectComposer` + `UnrealBloomPass(res, 0.38, 0.28, 1.05)` + `emissiveIntensity: 1.5–3.5` + `OutputPass`. |
| **12** | **ACES filmic tone mapping** | `renderer.toneMapping = THREE.ACESFilmicToneMapping` (or `AgXToneMapping`) + `renderer.toneMappingExposure = 1.0` (+ `OutputPass` with composer). |

## Discovery Fallback

For additional game development or cross-cutting topics, search the full skill-pack index:

```bash
python seikoclaw.py skill --find "<topic>"
```
