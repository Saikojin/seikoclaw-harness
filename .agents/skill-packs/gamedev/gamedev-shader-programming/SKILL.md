---
name: gamedev-shader-programming
description: >
  Write game shaders from cross-engine fundamentals — the vertex→fragment
  pipeline, coordinate spaces, UV math, and common 2D/3D effects (tint, UV
  scroll, dissolve, outline, fresnel rim, vignette) in GLSL with HLSL
  equivalents. Use when the user mentions shaders, fragment/pixel shader, vertex
  shader, UV, GLSL, HLSL, or effects like dissolve, outline, or rim light.
---

# Shader programming (cross-engine)

Shaders are small programs that run **per vertex** and **per pixel** on the GPU.
The concepts — the pipeline, coordinate spaces, UVs, and how common effects are
built — port across engines; only the language dialect and built-in variable
names change. This skill teaches those portable fundamentals in GLSL with HLSL
equivalents; use `godot-shaders` (or Unity/Unreal material docs) for the exact
engine syntax and built-ins.

## When to use

- Use to understand or write vertex/fragment shaders and to reason about UVs,
  coordinate spaces, and the GPU pipeline.
- Use to build common effects: tint/recolor, scrolling textures, dissolve,
  outlines, fresnel/rim light, vignette, color grading.
- Use to translate a shader concept between GLSL and HLSL, or between engines.

**When *not* to use:** for an engine's exact shader language and built-ins, use
`godot-shaders` (Godot shading language) or the engine's material docs. For full
particle VFX systems, see `unreal-niagara`. For post-process *stacks*, defer to
the engine's renderer settings.

## Core workflow

1. **Know which stage you're in.** The **vertex** shader transforms each vertex
   into clip space and passes data (UVs, normals) onward; the **fragment/pixel**
   shader runs per rasterized pixel and outputs a color. Most game effects live
   in the fragment stage.
2. **Track coordinate spaces.** Positions move model → world → view → clip space;
   normals belong in world or view space. Mixing spaces is the most common bug.
3. **Drive effects with UVs and time.** UVs are `0..1` texture coordinates;
   offset, scale, or distort them, and animate with a `time` uniform.
4. **Work per pixel, branch-light.** Prefer `mix`, `step`, `smoothstep`, and
   `clamp` over `if` where possible; GPUs run pixels in lockstep, so a branch
   whose condition differs between neighbouring pixels runs both sides. A branch
   on a uniform (same for the whole draw) is cheap.
5. **Pass data via uniforms** (constant per draw) and **varyings** (interpolated
   vertex→fragment). Keep texture samples few; they dominate cost.
6. **Validate source before visual testing when the tools are already available.** For
   GLSL, run `glslangValidator path/to/shader.frag` with the matching stage suffix;
   for WGSL, run `naga path/to/shader.wgsl`. Check Godot `.gdshader` files by
   opening the project in Godot, which has no standalone validator for them.
7. **Verify visually and on target hardware.** Shaders that look right on desktop
   can break on mobile (precision, missing features). Test where it ships.

## Patterns

GLSL fragment snippets for desktop `#version 330` (each passes
`glslangValidator` with that header; close to Godot's `canvas_item`/`spatial`
shaders). For GLSL ES 3.00 — WebGL2, three.js `ShaderMaterial`, PixiJS filters —
add `precision highp float;` and set uniform defaults from code: ES rejects
`uniform float edge = 0.05;` with "cannot initialize this type of qualifier"
(Godot's shading language accepts it). See `references/effects.md` for the HLSL
equivalents and the full outline/fresnel/vignette shaders.

### 1. Fragment basics: sample, tint, and combine

```glsl
// Per-pixel: read the texture at this UV, multiply by a color (tint), keep alpha.
uniform sampler2D tex;
uniform vec4 tint;          // e.g. (1,0,0,1) reddens; multiply is non-destructive
in vec2 uv;                 // interpolated 0..1 texture coordinate (a "varying")
out vec4 frag;
void main() {
    vec4 c = texture(tex, uv);   // HLSL: tex.Sample(samp, uv)
    frag = c * tint;             // component-wise multiply tints without clipping
}
```

### 2. Scrolling UVs (animated texture) — frame-rate independent

```glsl
// Add time * speed to the UV to scroll. fract() wraps it into 0..1 so it tiles.
uniform sampler2D tex;
uniform float time;          // seconds, supplied by the engine
uniform vec2 scroll_speed;   // UV units per second, e.g. (0.1, 0.0)
in vec2 uv;
out vec4 frag;
void main() {
    vec2 scrolled = fract(uv + scroll_speed * time);  // HLSL: frac(...)
    frag = texture(tex, scrolled);
}
// Drive with a real time uniform, not a per-frame accumulator, so speed is stable.
```

### 3. Dissolve (threshold a noise map, glow the edge)

```glsl
// Hide pixels where noise < threshold; tint a thin band at the boundary.
uniform sampler2D tex;
uniform sampler2D noise_tex;     // grayscale noise, 0..1
uniform float amount;            // 0 = fully visible, 1 = fully dissolved
uniform float edge = 0.05;       // width of the glowing edge band
uniform vec4 edge_color;
in vec2 uv;
out vec4 frag;
void main() {
    vec4 c = texture(tex, uv);
    float n = texture(noise_tex, uv).r;
    float cut = amount * (1.0 + edge) - edge;  // edge band starts below 0 -> none at amount 0
    if (n <= cut) discard;                     // cut away dissolved pixels (all of them at 1)
    float e = smoothstep(cut, cut + edge, n);  // 0 at the edge -> 1 inside; keep edge > 0
    frag = mix(edge_color, c, e);              // HLSL: lerp(edge_color, c, e)
}
// WRONG: thresholding at `amount` directly — at amount 0 every pixel with
// n < edge is still tinted, so the "fully visible" sprite shows glowing specks.
```

### 4. Fresnel rim light (3D) — brighten glancing angles

```glsl
// Rim = 1 where the surface is edge-on to the camera (silhouette glow).
in vec3 world_normal;        // normalized, world space (from the vertex stage)
in vec3 view_dir;            // normalized, surface -> camera, world space
uniform float power = 3.0;
uniform vec3 rim_color;
out vec4 frag;
void main() {
    float f = pow(1.0 - clamp(dot(world_normal, view_dir), 0.0, 1.0), power);
    frag = vec4(rim_color * f, 1.0);   // add to lighting; f peaks at the silhouette
}
// Correctness: normal and view_dir MUST be in the same space and normalized.
```

### 5. Procedural 2D FBM noise (surface roughness / micro-bump variation)

```glsl
float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}
float vnoise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
               mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p) {
    return vnoise(p) * 0.5 + vnoise(p * 2.03) * 0.25 + vnoise(p * 4.07) * 0.125;
}
// Use to modulate roughness: float rough = clamp(base_rough + (fbm(uv * 8.0) - 0.5) * 0.3, 0.05, 0.98);
```

### 6. Subsurface scattering (cheap backlit translucency)

```glsl
// Add warm backlit glow for foliage, wax, or skin without full raytraced SSS.
vec3 sss_backlit(vec3 N, vec3 V, vec3 L, vec3 sss_color, float thickness, float power) {
    vec3 back_dir = normalize(L + N * 0.35);
    float scatter = pow(clamp(dot(V, -back_dir), 0.0, 1.0), power);
    return sss_color * scatter * thickness;
}
```

### 7. Animated water caustics (dual-scrolling texture / Voronoi ridges)

```glsl
// Sample one seamless Voronoi/caustic grayscale map twice at opposing velocities and scales.
float water_caustics(sampler2D caustic_tex, vec2 world_xz, float time) {
    float c1 = texture(caustic_tex, world_xz * 0.22 + vec2(time * 0.04, time * 0.02)).r;
    float c2 = texture(caustic_tex, world_xz * 0.31 - vec2(time * 0.03, time * 0.05)).r;
    return pow(clamp(min(c1, c2) * 1.85, 0.0, 1.0), 2.5);
}
```

### 8. Planar reflection sampling + Fresnel water blend

```glsl
// Mirror camera renders upside-down/flipped reflection into refl_tex; distort by wave normal.
vec3 planar_water(sampler2D refl_tex, vec2 screen_uv, vec2 wave_n, vec3 N, vec3 V, vec3 deep_col) {
    vec2 uv = clamp(vec2(1.0 - screen_uv.x, screen_uv.y) + wave_n * 0.025, vec2(0.001), vec2(0.999));
    float fresnel = 0.02 + 0.98 * pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 5.0);
    return mix(deep_col, texture(refl_tex, uv).rgb, fresnel);
}
```

### 9. 12-Technique Cross-Engine Lookdev Map

| # | Technique | Portable Shader / Pipeline Mechanism |
|---|---|---|
| 01 | Procedural noise | World/UV FBM or seamless `NoiseTexture` modulating roughness & height-bump |
| 02 | Normal mapping | Tangent-space normal map (`+Y` OpenGL: Blender/Godot/Three.js; `-Y` DirectX: Unity/Unreal) |
| 03 | Roughness map | Linear single-channel roughness (`1 - Smoothness` in Unity) or packed ORM (`R=AO, G=Rough, B=Metal`) |
| 04 | Ambient occlusion | Baked AO texture (`R` in ORM) + screen-space SSAO/GTAO |
| 05 | Soft directional shadows | Angular sun diameter (`angle` / `LightSourceAngle` / `light_angular_distance`) + PCF/VSM/PCSS |
| 06 | Subsurface scattering | Random-walk/Diffusion Profile SSS or backlit `dot(V, -(L + N*distort))` wrap translucency |
| 07 | Planar reflection | Mirrored camera + oblique clip plane (or planar probe / `Reflector`) blended via Schlick Fresnel |
| 08 | Water caustics | Dual-scrolling Voronoi/caustic map projected onto underwater surfaces or light function |
| 09 | Fresnel rim light | `pow(1.0 - saturate(dot(N, V)), power) * rim_color` added to emissive/lighting |
| 10 | Volumetric fog | Exponential depth fog + anisotropic scattering (`0.5–0.75`) or Fresnel-faded light-shaft volumes |
| 11 | Emissive bloom | Linear HDR buffer (`HalfFloat`) + emissive `> 1.0` + selective bloom (`threshold >= 1.0`) |
| 12 | ACES filmic tone mapping | ACES Filmic (or AgX) curve applied once in HDR post before sRGB display output |

## Pitfalls

- **Mixing coordinate spaces** (lighting a world-space normal against a
  view-space light) yields subtly wrong shading. Pick one space and convert
  everything into it.
- **Forgetting to normalize** interpolated normals/directions: interpolation
  shortens vectors, so `dot()` results drift. `normalize()` in the fragment stage.
- **UV assumptions across engines.** Some engines flip V (top-left vs bottom-left
  origin); a texture may appear upside-down. Know your engine's convention.
- **Heavy branching / dynamic loops** stall GPUs. Prefer `step`/`smoothstep`/
  `mix`; reserve `if`/`discard` for genuinely cheap early-outs.
- **`discard` defeats early-Z** and can hurt performance on tiled mobile GPUs;
  prefer alpha blending where you can.
- **Reversed `smoothstep` edges.** The GLSL spec leaves `smoothstep(e0, e1, x)`
  undefined when `e0 >= e1`, so `smoothstep(1.0, 0.5, d)` may work on one GPU
  and not another. Write `1.0 - smoothstep(0.5, 1.0, d)`.
- **Precision on mobile**: `highp` vs `mediump` matters; large UVs or time values
  in low precision shimmer. Use adequate precision for coordinates and time.
- **Assuming GLSL == HLSL.** `mix`↔`lerp`, `fract`↔`frac`, `texture()`↔`.Sample()`,
  `vec2`↔`float2`, `M * v`↔`mul(M, v)`, `mod`↔`fmod` (different for negatives).
  See the reference mapping.
- **A GLSL `ShaderMaterial` that renders nothing in three.js** under
  `WebGPURenderer`: that renderer only runs node materials (TSL), on its WebGPU
  and WebGL 2 backends alike. Keep `WebGLRenderer` for raw GLSL or port to TSL.

## References

- `references/effects.md` — full outline (2D sprite + 3D), vignette, and color
  grading shaders; the GLSL↔HLSL function/type mapping table; per-engine notes
  (Godot `canvas_item`/`spatial`, Unity ShaderLab/HLSL, Unreal material nodes).

## Related skills

- `godot-shaders` — Godot shading language syntax, built-ins, and screen-reading.
- `unreal-niagara` — GPU particle VFX (a different shader use).
- `procedural-gen` — the noise that drives dissolve and procedural texturing.
