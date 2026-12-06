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

## Discovery Fallback

For additional game development or cross-cutting topics, search the full skill-pack index:

```bash
python seikoclaw.py skill --find "<topic>"
```
