# Shader And Material Cookbook

Concrete material, shader, and post-processing recipes. Use with `technical-art.md` (budgets, when shader work is justified) and `authoring-recipes.md` (render pipeline, lighting, fog, post).

Targets three.js `^0.184`; imports use the `three/addons/*` alias (maps to `examples/jsm`). Every entry lists **When**, **Cost** (draw calls / fill rate / compile), and **Read** (the rule: effects clarify gameplay, never hide missing geometry). For multi-phase combat/ability VFX, depth-softened particles, flowmap atlases, and optical impact post-passes, use `threejs-aaa-vfx-builder`.

> **HDR NaN-safety rule:** Under a `HalfFloatType` `EffectComposer` + `UnrealBloomPass`, a single `NaN` pixel propagates across the blur mip chain and blacks out the entire screen. In GLSL ES 3.0, `pow(x, y)` is undefined whenever `x < 0` (or `x == 0 && y <= 0`), even for `pow(x, 2.0)`. Use `x * x` for squares, `pow(max(0.0001, x), p)` for fractional powers, and `normalize(v + vec3(1e-5))` on vectors that can collapse to zero.

## Prerequisite: Renderer And Environment Map

Metals and glossy dielectrics read as flat gray without an environment map to reflect. Set this up once before PBR materials.

```ts
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping; // simpler tone mapping for bright arcade reads
renderer.toneMappingExposure = 1.0;
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));

// 5-line env map: neutral studio IBL, no HDR file needed.
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture; // r184: RoomEnvironment() takes no args
scene.environmentIntensity = 1.0; // r184 global multiplier over per-material envMapIntensity
pmrem.dispose();
```

Needed by any scene with metal, ceramic, glass, or clearcoat. Cost is one PMREM bake at startup, near-zero per frame; it lights support surfaces so hero emissive/trim still wins attention.

## PBR Material Recipes

Copy the config; tune `color` to the palette. `envMapIntensity` values assume the env map above. Use `MeshStandardMaterial` unless a `MeshPhysicalMaterial`-only feature (clearcoat, transmission, sheen) is visible during play.

```ts
// Painted metal (car body, ship hull panel) — dielectric paint over metal read via clearcoat.
new THREE.MeshPhysicalMaterial({ color: 0x1f6feb, metalness: 0.0, roughness: 0.5,
  clearcoat: 0.9, clearcoatRoughness: 0.15, envMapIntensity: 1.0 });

// Bare brushed metal (raw steel, gun frame) — needs the env map to look metallic.
new THREE.MeshStandardMaterial({ color: 0xaeb4bd, metalness: 1.0, roughness: 0.4, envMapIntensity: 1.1 });

// Rubber / tire — near-black, no reflection, kills the env map.
new THREE.MeshStandardMaterial({ color: 0x0a0a0b, metalness: 0.0, roughness: 0.92, envMapIntensity: 0.35 });

// Matte plastic (housings, crates) — dielectric, mid roughness, muted reflection.
new THREE.MeshStandardMaterial({ color: 0xd23b3b, metalness: 0.0, roughness: 0.62, envMapIntensity: 0.6 });

// Glossy ceramic / clean hull — sharp reflection, add clearcoat for wet-look premium.
new THREE.MeshPhysicalMaterial({ color: 0xf5f5f5, metalness: 0.0, roughness: 0.12,
  clearcoat: 1.0, clearcoatRoughness: 0.05, envMapIntensity: 1.0 });

// Emissive signal (beacon, pickup core) — dark base so only the glow reads; >1 intensity feeds bloom.
new THREE.MeshStandardMaterial({ color: 0x101010, emissive: 0x18e0ff, emissiveIntensity: 2.5,
  metalness: 0.0, roughness: 0.4 });

// Cloth / fabric — high roughness + sheen for the soft edge highlight.
new THREE.MeshPhysicalMaterial({ color: 0x3a4a6b, metalness: 0.0, roughness: 0.9,
  sheen: 1.0, sheenRoughness: 0.5, sheenColor: new THREE.Color(0x8899bb), envMapIntensity: 0.5 });
```

**Read:** separate roles by roughness/metalness contrast (matte vs glossy, metal vs plastic), not hue alone.

### Glass: real vs fake

```ts
// REAL refractive glass — MeshPhysicalMaterial transmission.
new THREE.MeshPhysicalMaterial({ metalness: 0.0, roughness: 0.05, transmission: 1.0,
  thickness: 0.5, ior: 1.5, envMapIntensity: 1.0 });
```

- **When:** one or two hero surfaces (cockpit canopy, potion vial) at close range.
- **Cost:** high. Each transmissive material triggers an extra scene render into a transmission buffer every frame; fill-rate heavy and multiplies with resolution. Never use on repeated/instanced props.
- **Read:** refraction must not smear the hazard behind it into unreadability.

```ts
// CHEAP fake glass — no transmission buffer. Use for repeated windows, visors, shields.
new THREE.MeshPhysicalMaterial({ color: 0x88ccff, metalness: 0.0, roughness: 0.1,
  transparent: true, opacity: 0.25, clearcoat: 1.0, envMapIntensity: 1.5, depthWrite: false });
```

- **Cost:** one transparent draw call, no extra render target. Add the fresnel rim below for a readable edge.

## onBeforeCompile Patterns

Inject GLSL into stock materials to keep PBR lighting for free. Rules that make this safe with shared materials:

- **Cache key:** any material whose `onBeforeCompile` injects code MUST set `customProgramCacheKey` returning a string unique to that injection. Without it three can hand back a cached program compiled from a different (un-injected) material of the same type, silently dropping your code.
- **Sharing:** `onBeforeCompile` runs once per compiled program. Reuse one material instance across meshes and its uniforms update once for all. For per-object variation, use separate material instances (same cache key → program is still reused) or drive it from `instanceMatrix` / `instanceColor`.
- **Animating uniforms:** `onBeforeCompile` fires once, so stash the shader (`material.userData.shader = shader`) and write the uniform each frame: `if (m.userData.shader) m.userData.shader.uniforms.uTime.value = t;`. The snippets below use this pattern.

### (a) Fresnel rim glow

`vNormal` and `vViewPosition` (both view space) exist in the Standard/Physical fragment shader; `saturate` is defined in `<common>`.

```ts
material.onBeforeCompile = (shader) => {
  shader.uniforms.uRimColor = { value: new THREE.Color(0x33ccff) };
  shader.uniforms.uRimPower = { value: 3.0 };
  shader.uniforms.uRimStrength = { value: 1.5 };
  shader.fragmentShader =
    'uniform vec3 uRimColor;\nuniform float uRimPower;\nuniform float uRimStrength;\n' +
    shader.fragmentShader.replace(
      '#include <emissivemap_fragment>',
      `#include <emissivemap_fragment>
       float fres = pow(max(0.0001, 1.0 - saturate(dot(normalize(vNormal + vec3(1e-5)), normalize(vViewPosition + vec3(1e-5))))), uRimPower);
       totalEmissiveRadiance += uRimColor * fres * uRimStrength;`
    );
};
material.customProgramCacheKey = () => 'fresnel-rim';
```

- **When:** shields, cloak/invuln states, silhouette separation from a busy background.
- **Cost:** a few ALU ops, no extra passes.
- **Read:** the rim marks a state change; keep base color readable when the rim is off.

### (b) Scrolling emissive panels

Inject a private UV varying so it works without a map assigned.

```ts
material.onBeforeCompile = (shader) => {
  shader.uniforms.uTime = { value: 0 };
  shader.uniforms.uPanelColor = { value: new THREE.Color(0x18e0ff) };
  material.userData.shader = shader;
  shader.vertexShader = 'varying vec2 vCookUv;\n' + shader.vertexShader.replace(
    '#include <begin_vertex>', '#include <begin_vertex>\n vCookUv = uv;');
  shader.fragmentShader =
    'uniform float uTime;\nuniform vec3 uPanelColor;\nvarying vec2 vCookUv;\n' +
    shader.fragmentShader.replace(
      '#include <emissivemap_fragment>',
      `#include <emissivemap_fragment>
       float scroll = fract(vCookUv.y * 6.0 - uTime * 0.5);
       float band = smoothstep(0.46, 0.5, scroll) * smoothstep(0.54, 0.5, scroll);
       totalEmissiveRadiance += uPanelColor * band * 2.0;`
    );
};
material.customProgramCacheKey = () => 'scroll-emissive';
```

- **When:** energy conduits, reactor walls, loading/charge bars, boost lanes.
- **Cost:** one `fract`/`smoothstep`, no textures.
- **Read:** scroll direction/speed should encode state (charging up, draining down).

### (c) Wind sway (foliage / flags)

`transformed` is object space and displaced before `<project_vertex>` applies `instanceMatrix`, so read the instance translation column for per-instance phase. Assumes model origin at the base, up = +Y.

```ts
material.onBeforeCompile = (shader) => {
  shader.uniforms.uTime = { value: 0 };
  material.userData.shader = shader;
  shader.vertexShader = 'uniform float uTime;\n' + shader.vertexShader.replace(
    '#include <begin_vertex>',
    `#include <begin_vertex>
     #ifdef USE_INSTANCING
       float phase = instanceMatrix[3].x + instanceMatrix[3].z; // instance world offset
     #else
       float phase = 0.0;
     #endif
     float h = max(position.y, 0.0); // base stays planted, tips move most
     transformed.x += sin(uTime * 1.5 + phase) * 0.08 * h;
     transformed.z += cos(uTime * 1.1 + phase) * 0.05 * h;`
  );
};
material.customProgramCacheKey = () => 'wind-sway';
```

- **When:** grass cards, banners, antennae, kelp — background life, not gameplay geometry.
- **Cost:** two trig ops per vertex; free on an `InstancedMesh`.
- **Read:** sway is ambient motion; never move collidable/interactable geometry with it.

### (d) Dissolve / spawn

Threshold-discard with a glowing edge. Inject a local-position varying and a hash; drive `uProgress` 0→1 to despawn, 1→0 to spawn.

```ts
material.onBeforeCompile = (shader) => {
  shader.uniforms.uProgress = { value: 0 };
  shader.uniforms.uEdgeColor = { value: new THREE.Color(0xff6a00) };
  material.userData.shader = shader;
  shader.vertexShader = 'varying vec3 vDisPos;\n' + shader.vertexShader.replace(
    '#include <begin_vertex>', '#include <begin_vertex>\n vDisPos = position;');
  shader.fragmentShader =
    `uniform float uProgress;\nuniform vec3 uEdgeColor;\nvarying vec3 vDisPos;
     float hash13(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.yzx + 33.33); return fract((p.x + p.y) * p.z); }\n` +
    shader.fragmentShader.replace(
      '#include <dithering_fragment>',
      `float n = hash13(floor(vDisPos * 12.0));
       if (n < uProgress) discard;
       float edge = smoothstep(uProgress, uProgress + 0.08, n);
       gl_FragColor.rgb += uEdgeColor * (1.0 - edge) * 3.0; // post-tonemap add feeds bloom
       #include <dithering_fragment>`
    );
};
material.customProgramCacheKey = () => 'dissolve';
```

- **When:** enemy death, teleport-in, pickup spawn, object streaming.
- **Cost:** one hash + `discard` (discard disables early-Z; keep it to spawning objects, not the whole scene).
- **Read:** the edge color/direction telegraphs the event — spawn vs destroy must look different.

### (e) Subsurface scattering (cheap backlit translucency)

Inject backlit scatter into `MeshStandardMaterial` without paying for a transmission render target (ideal for leaves, cloth canopies, wax, ears).

```ts
material.onBeforeCompile = (shader) => {
  shader.uniforms.uSunDir = { value: new THREE.Vector3(0.4, 0.7, 0.5).normalize() };
  shader.uniforms.uSssColor = { value: new THREE.Color(0xff7744) };
  shader.uniforms.uSssStrength = { value: 0.65 };
  material.userData.shader = shader;
  shader.vertexShader = 'varying vec3 vSssWorldNormal;\nvarying vec3 vSssWorldPos;\n' +
    shader.vertexShader.replace('#include <worldpos_vertex>',
      `#include <worldpos_vertex>
       vSssWorldNormal = normalize(mat3(modelMatrix) * objectNormal);
       vSssWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;`);
  shader.fragmentShader =
    'uniform vec3 uSunDir;\nuniform vec3 uSssColor;\nuniform float uSssStrength;\nvarying vec3 vSssWorldNormal;\nvarying vec3 vSssWorldPos;\n' +
    shader.fragmentShader.replace(
      '#include <emissivemap_fragment>',
      `#include <emissivemap_fragment>
       vec3 viewW = normalize(cameraPosition - vSssWorldPos + vec3(1e-5));
       vec3 backDir = normalize(uSunDir + vSssWorldNormal * 0.35 + vec3(1e-5));
       float sss = pow(max(0.0001, saturate(dot(viewW, -backDir))), 3.5);
       totalEmissiveRadiance += uSssColor * sss * uSssStrength;`
    );
};
material.customProgramCacheKey = () => 'backlit-sss';
```

- **When:** foliage, wax candles, skin ears, translucent banners backlit by the key sun.
- **Cost:** ~6 ALU ops, zero extra passes.

### (f) Procedural surface noise (micro-roughness imperfection)

Break up flat plastic PBR roughness in world space with a 2-octave value noise (no extra texture fetch).

```ts
material.onBeforeCompile = (shader) => {
  shader.vertexShader = 'varying vec3 vNoiseWPos;\n' + shader.vertexShader.replace(
    '#include <worldpos_vertex>',
    `#include <worldpos_vertex>\n vNoiseWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;`);
  shader.fragmentShader =
    `varying vec3 vNoiseWPos;
     float h31(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.yzx + 33.33); return fract((p.x + p.y) * p.z); }
     float vnoise(vec3 p){
       vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
       return mix(mix(mix(h31(i), h31(i+vec3(1,0,0)), f.x), mix(h31(i+vec3(0,1,0)), h31(i+vec3(1,1,0)), f.x), f.y),
                  mix(mix(h31(i+vec3(0,0,1)), h31(i+vec3(1,0,1)), f.x), mix(h31(i+vec3(0,1,1)), h31(i+vec3(1,1,1)), f.x), f.y), f.z);
     }\n` +
    shader.fragmentShader.replace(
      '#include <roughnessmap_fragment>',
      `#include <roughnessmap_fragment>
       float pn = vnoise(vNoiseWPos * 3.5) * 0.65 + vnoise(vNoiseWPos * 11.0) * 0.35;
       roughnessFactor = clamp(roughnessFactor + (pn - 0.5) * 0.25, 0.08, 0.96);`
    );
};
material.customProgramCacheKey = () => 'proc-roughness-noise';
```

### (g) Planar water reflection (`Reflector`) + animated water caustics

Combine a half-res `Reflector` for crisp flat mirror reflections with dual-scrolling interference caustics on the underwater seabed:

```ts
import { Reflector } from 'three/addons/objects/Reflector.js';

// 1. Planar mirror reflection plane (half-res for 60 FPS)
const waterReflector = new Reflector(new THREE.PlaneGeometry(40, 40), {
  textureWidth: Math.floor(innerWidth * 0.5),
  textureHeight: Math.floor(innerHeight * 0.5),
  color: 0x6f93a8,
});
waterReflector.rotation.x = -Math.PI / 2;
waterReflector.position.y = 0.0;
scene.add(waterReflector);

// 2. Underwater seabed caustic projection via onBeforeCompile (world-space dual interference)
seabedMat.onBeforeCompile = (shader) => {
  shader.uniforms.uTime = { value: 0 };
  shader.uniforms.uWaterY = { value: 0.0 };
  seabedMat.userData.shader = shader;
  shader.vertexShader = 'varying vec3 vCaustWPos;\n' + shader.vertexShader.replace(
    '#include <worldpos_vertex>',
    `#include <worldpos_vertex>\n vCaustWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;`);
  shader.fragmentShader =
    `uniform float uTime;\nuniform float uWaterY;\nvarying vec3 vCaustWPos;
     float causticLayer(vec2 p, float t){
       vec2 i = p; float c = 0.0;
       for (int n = 0; n < 3; n++) {
         i = p + vec2(cos(t - i.x) + sin(t + i.y), sin(t - i.y) + cos(t + i.x));
         c += 1.0 / max(0.05, length(vec2(p.x / (sin(i.x + t) * 0.5 + 1.1), p.y / (cos(i.y + t) * 0.5 + 1.1))));
       }
       return clamp(pow(max(0.0001, c * 0.14), 3.0), 0.0, 1.5);
     }\n` +
    shader.fragmentShader.replace(
      '#include <emissivemap_fragment>',
      `#include <emissivemap_fragment>
       float depth = uWaterY - vCaustWPos.y;
       float underwater = smoothstep(0.0, 0.25, depth) * (1.0 - smoothstep(2.0, 12.0, depth));
       float caust = causticLayer(vCaustWPos.xz * 0.8, uTime * 0.9);
       totalEmissiveRadiance += vec3(0.35, 0.85, 1.0) * caust * underwater * 0.65;`
    );
};
seabedMat.customProgramCacheKey = () => 'water-caustics';
```

### (h) Volumetric fog haze & additive light shafts

Pair `scene.fog = new THREE.FogExp2(0x8ea9c4, 0.015)` with edge-faded volumetric shaft cones (`ConeGeometry` open-ended, `depthWrite: false`, `AdditiveBlending`) where fragment alpha uses `pow(max(0.0001, abs(dot(N, V))), 2.5) * smoothstep(0.0, 0.25, vUv.y) * smoothstep(1.0, 0.15, vUv.y)` so shafts dissolve softly at grazing edges and endpoints without hard polygon silhouettes.

## Gradient Sky Dome

Cheaper than a cubemap for stylized scenes: a `BackSide` sphere with a top/horizon lerp plus a sun disc and halo.

```ts
const skyUniforms = {
  uTop:      { value: new THREE.Color(0x3a6fb0) },
  uHorizon:  { value: new THREE.Color(0xcfe4f5) },
  uSunColor: { value: new THREE.Color(0xfff2cc) },
  uSunDir:   { value: new THREE.Vector3(0.4, 0.28, 0.6).normalize() },
};
const sky = new THREE.Mesh(
  new THREE.SphereGeometry(500, 32, 16),
  new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: skyUniforms,
    vertexShader: `varying vec3 vDir;
      void main(){ vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `varying vec3 vDir;
      uniform vec3 uTop, uHorizon, uSunColor, uSunDir;
      void main(){
        float h = clamp(vDir.y * 0.5 + 0.5, 0.0, 1.0);
        vec3 col = mix(uHorizon, uTop, pow(max(0.0001, h), 0.6));
        float d = clamp(dot(normalize(vDir + vec3(1e-5)), normalize(uSunDir + vec3(1e-5))), 0.0, 1.0);
        col += uSunColor * (pow(max(0.0001, d), 800.0) + pow(max(0.0001, d), 8.0) * 0.25); // disc + halo
        gl_FragColor = vec4(col, 1.0);
      }`,
  })
);
sky.frustumCulled = false;
scene.add(sky);
```

- **When:** any stylized outdoor scene without a photographic backdrop.
- **Cost:** one draw call, no cubemap textures, no mips.
- **Read:** a raw `ShaderMaterial` bypasses tone mapping and sRGB conversion — author colors in display space; if the scene runs ACES, nudge them brighter. Keep horizon value distinct from hazards silhouetted against it.

## Post-Processing Chain

Finishing pass only. **Always pass an explicit `HalfFloatType` render target to `EffectComposer`** — default `new EffectComposer(renderer)` allocates an 8-bit `UnsignedByteType` buffer that clamps HDR `emissiveIntensity > 1.0` to `1.0` before `UnrealBloomPass` sees it, breaking selective bloom. Place `OutputPass` before display-space overlays (vignette, optical impact frames) so tone mapping and sRGB conversion happen once on the HDR scene.

```ts
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

// Explicit HalfFloatType MSAA target preserves HDR > 1.0 values for selective bloom.
const hdrTarget = new THREE.WebGLRenderTarget(innerWidth, innerHeight, {
  type: THREE.HalfFloatType,
  samples: renderer.capabilities.isWebGL2 ? 4 : 0,
});
const composer = new EffectComposer(renderer, hdrTarget);
composer.setPixelRatio(Math.min(devicePixelRatio, 2));
composer.addPass(new RenderPass(scene, camera));

// UnrealBloomPass(resolution, strength, radius, threshold)
const bloom = new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight),
  0.38,  // strength: 0.25-0.5
  0.28,  // radius: 0.2-0.35 (tight halo keeps graphic edges crisp)
  1.05); // threshold > 1.0: ONLY true HDR emissives bloom, never white walls/skies
composer.addPass(bloom);

composer.addPass(new OutputPass()); // Tone mapping + sRGB on the HDR buffer

const VignetteShader = {
  uniforms: { tDiffuse: { value: null }, uStrength: { value: 0.35 }, uSize: { value: 0.78 } },
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `uniform sampler2D tDiffuse; uniform float uStrength, uSize; varying vec2 vUv;
    void main(){
      vec4 c = texture2D(tDiffuse, vUv);
      float d = distance(vUv, vec2(0.5));
      c.rgb *= mix(1.0, smoothstep(uSize, uSize - 0.45, d), uStrength);
      gl_FragColor = c;
    }`,
};
composer.addPass(new ShaderPass(VignetteShader)); // Display-space finishing pass

// loop: composer.render() instead of renderer.render()
// resize: composer.setPixelRatio(Math.min(devicePixelRatio, 2)); composer.setSize(w, h); bloom.resolution.set(w, h);
```

- **Bloom rule:** selective HDR bloom (`threshold >= 1.05` on `HalfFloatType`) sells authored emissive (`emissiveIntensity: 1.5–3.5`) without washing out bright lit surfaces. Bloom must never replace authored geometry.
- **Vignette & optical VFX:** keep `uStrength` subtle so the play path stays clear. For radial optical shockwaves, heat-haze, lensing, or 1–3 frame impact flashes, use `threejs-aaa-vfx-builder` (`ImpactPostPass`).
- **Mobile:** HDR MSAA targets scale with `DPR²`. Drop `samples` to `0` and cap DPR to `1.25–1.5` before adding passes; on low-end devices bypass the composer (`renderer.render`) and compare screenshots/FPS with post on vs off.

## Cheap Tricks

- **Vertex-color AO** — bake occlusion into the mesh: `geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3))`, material `{ vertexColors: true }`, darken cavities/creases. **When:** static props/terrain. **Cost:** one attribute, zero draw calls. **Read:** ground shapes with contact darkness; don't tint gameplay-critical surfaces.
- **Polygon-offset decals** — coplanar decal mesh with `{ polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1, transparent: true }` to kill z-fighting. **When:** panel lines, numbers, faction glyphs. **Cost:** +1 draw call each — instance repeats. **Read:** decals imply function/scale, not random surface noise.
- **Fake contact shadow** — flat `PlaneGeometry` with a radial-gradient `CanvasTexture`, `{ transparent: true, depthWrite: false }`, under the object; scale/fade alpha with height. **When:** hovering or moving props that don't warrant a shadow map. **Cost:** one draw call, no shadow pass. **Read:** anchors floating objects so position reads.
- **Emissive LOD signals** — swap `emissiveIntensity` or material by distance so far pickups/beacons still read, add geometry detail only up close. **When:** dense repeated signals. **Cost:** a material/uniform swap. **Read:** keep the signal color constant across LOD so identity survives the transition.
- **Matcap props** — `new THREE.MeshMatcapMaterial({ matcap })` bakes lighting into one texture; no lights or env needed. **When:** background/stylized props. **Cost:** the cheapest lit-looking material, one texture. **Read:** matcap ignores scene lights, so never use it where a dynamic light or state glow must show on the surface.

---

## WebGPU + TSL (`three/tsl`) Node Materials & Post-Processing (r186+)

When opting into `THREE.WebGPURenderer`, custom GLSL (`ShaderMaterial` / `onBeforeCompile`) is **incompatible**. Author custom surface effects and post-processing in **TSL (Three.js Shading Language)**, which compiles cleanly to **WGSL** (WebGPU) with automatic GLSL fallback (WebGL 2):

### 1. TSL Anti-Plastic Surface Material (Edge Wear + Roughness Breakup + Fresnel Rim)
```ts
import * as THREE from 'three/webgpu';
import {
  color, float, mix, mx_noise_float, normalView, positionLocal,
  positionViewDirection, pow, saturate, dot,
} from 'three/tsl';

export function createWeatheredMetalTSL(baseHex = 0x4b5563, rimHex = 0x93c5fd) {
  const mat = new THREE.MeshStandardNodeMaterial({ metalness: 0.85 });

  // Procedural multi-scale roughness breakup so metal never looks like uniform plastic
  const macroNoise = mx_noise_float(positionLocal.mul(2.5)).mul(0.5).add(0.5);
  const microNoise = mx_noise_float(positionLocal.mul(18.0)).mul(0.5).add(0.5);
  const wearMask = saturate(macroNoise.mul(0.7).add(microNoise.mul(0.3)));

  mat.colorNode = mix(color(baseHex), color(baseHex).mul(1.35), wearMask.mul(0.35));
  mat.roughnessNode = mix(float(0.22), float(0.68), wearMask);

  // Subtle view-space Fresnel rim separation
  const ndotv = saturate(dot(normalView, positionViewDirection));
  const rim = pow(float(1.0).sub(ndotv), float(3.2)).mul(0.35);
  mat.emissiveNode = color(rimHex).mul(rim);
  return mat;
}
```

### 2. WebGPU `PostProcessing` Graph (GTAO + Selective Bloom + Filmic Color Grading)
```ts
import * as THREE from 'three/webgpu';
import { pass, mrt, output, normalView, vec3, float, mix } from 'three/tsl';
import { ao } from 'three/addons/tsl/display/GTAONode.js';
import { bloom } from 'three/addons/tsl/display/BloomNode.js';

export function createWebGPUPostProcessing(
  renderer: THREE.WebGPURenderer,
  scene: THREE.Scene,
  camera: THREE.Camera,
) {
  const postProcessing = new THREE.PostProcessing(renderer);
  const scenePass = pass(scene, camera);
  scenePass.setMRT(mrt({ output, normal: normalView }));

  const sceneColor = scenePass.getTextureNode('output');
  const sceneDepth = scenePass.getTextureNode('depth');
  const sceneNormal = scenePass.getTextureNode('normal');

  // Screen-space GTAO (grounds contact crevices)
  const aoPass = ao(sceneDepth, sceneNormal, camera);
  aoPass.resolutionScale = 0.5;
  const occluded = sceneColor.mul(aoPass.getTextureNode().r);

  // Selective HDR bloom (emissives > 1.05 only)
  const bloomPass = bloom(sceneColor, 0.35, 0.25, 1.05);

  // Subtle color grading: warm highlights, cool shadow lift, controlled contrast
  const combined = occluded.add(bloomPass);
  const graded = combined.mul(vec3(1.03, 1.0, 0.97)).pow(vec3(float(1.02)));

  postProcessing.outputNode = graded;
  return postProcessing;
}
```

### 3. Contact Shadows & Color Grading (WebGL & WebGPU Checklist)
- **Contact Shadows:** Shadow maps alone miss thin feet/prop contact gaps because of `bias`/`normalBias`. Pair tight directional shadows with either **screen-space GTAO** (WebGPU `GTAONode` / WebGL `GTAOPass`), **baked AO contact decals** under characters/props, or **tight `ContactShadowLength`** (Unreal/Godot).
- **Color Grading (LUT / Lift-Gamma-Gain):** Always grade *after* ACES/AgX tone mapping (`LUTPass` with a 32³ `.cube` LUT in WebGL, or a TSL color-transform node in WebGPU). Keep saturation and vignette restrained so gameplay telegraphs stay readable.
