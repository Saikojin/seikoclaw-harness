---
name: gamedev-unreal-rendering-lookdev
description: >
  Configure Unreal Engine 5.5-5.8 PBR materials, Lumen/VSM soft shadows,
  subsurface profiles, planar water reflections, caustic light functions,
  Fresnel rim, ExponentialHeightFog volumetric fog, bloom, and ACES tonemapping.
---

# Unreal Engine 5 Rendering & Lookdev (UE 5.5–5.8)

Production recipes for all 12 real-time 3D lookdev techniques in Unreal Engine 5 (Materials, Lighting, Water, Volumetrics, and Post-Processing).

## When to Use

- Authoring UE5 master materials, `SingleLayerWater` / caustics, `DirectionalLight` soft shadows, `ExponentialHeightFog` volumetrics, or `PostProcessVolume` bloom and ACES filmic grading via Unreal Python, C++, or Material Editor.

---

## 1. Surface Shading: Procedural Noise (01), Normal (02), Roughness/ORM (03) & AO (04)

- **ORM Channel Packing (`TC_Masks`, `sRGB = false`)**:
  - `R` → `AmbientOcclusion`
  - `G` → `Roughness` (remap with `Lerp(MinRough, MaxRough)` so surfaces never read as plastic `0.0` or chalk `1.0`)
  - `B` → `Metallic`
- **Normal Maps (`TC_Normalmap`)**: UE5 uses **DirectX (`-Y` green)** tangents. For OpenGL maps (`nor_gl`), set `bFlipGreenChannel = true` on the `Texture2D` asset. Combine macro + micro detail with `BlendAngleCorrectedNormals`.
- **Procedural Noise**: Feed `AbsoluteWorldPosition * Scale` into a `Noise` node (`NOISEFUNCTION_SimplexTex` or `NOISEFUNCTION_Voronoi`, 3–4 levels) to break up tileable roughness and drive `NormalFromHeightMap` micro-bumps.
- **Ambient Occlusion**: Combine Material `AmbientOcclusion` pin with Lumen short-range AO / GTAO (`PostProcessVolume.Settings.AmbientOcclusionIntensity = 0.5`, `AmbientOcclusionRadius = 100.0`).

---

## 2. Soft Directional Shadows (05)

- **Virtual Shadow Maps (VSM)** are UE5's default soft-shadow system (`r.Shadow.Virtual.Enable=1`).
- Softness is driven physically by `DirectionalLightComponent->LightSourceAngle`:
  - `0.5357°` = sharp midday sun
  - `2.0°–5.0°` = natural soft directional penumbra
- For stylized/mid-spec fallback without VSM, enable `bUseRayTracedDistanceFieldShadows = true` and tune `LightSourceAngle`.

---

## 3. Subsurface Scattering (06) & Fresnel Rim Light (09)

- **Subsurface Scattering**:
  - **Skin / Wax / Marble**: Set Material Shading Model to `MSM_SubsurfaceProfile` and bind a `SubsurfaceProfile` asset (`SubsurfaceColor`, `MeanFreePathColor` with `R > G > B`, `MeanFreePathDistance` in cm).
  - **Foliage / Fabric**: Set Shading Model to `MSM_TwoSidedFoliage` and pipe tinted albedo into `SubsurfaceColor`.
  - **Ice / Jade / Thick Glass**: Set Shading Model to `MSM_Subsurface`, drive `SubsurfaceColor`, and control scatter depth via `Opacity` (`0.2–0.7`).
- **Fresnel Rim Light**:
  - Material graph: `Fresnel(ExponentIn=3.5, BaseReflectFractionIn=0.04)` → `Multiply(RimColor * RimStrength)` → `Add` into `EmissiveColor`.

---

## 4. Planar Reflection (07) & Animated Water Caustics (08)

- **Planar Reflection**:
  1. Set `r.SupportGlobalClipPlane=True` in `Config/DefaultEngine.ini` (requires editor restart).
  2. Spawn `APlanarReflection` coplanar with the water or polished floor (`ScreenPercentage = 50..75`, `NormalDistortionStrength = 100.0`, `PrefilterRoughness = 0.01`).
  3. On hardware ray-tracing targets, `SingleLayerWater` with Lumen Hardware Ray-Traced Reflections (`r.Lumen.Reflections.HardwareRayTracing=1`) provides high-quality reflections without clip-plane overhead.
- **Water Caustics (Light Function or Seabed Custom HLSL)**:
  - Dual-panning seamless Voronoi/caustic texture sampled in `WorldPosition.xy`:
    ```hlsl
    // UE5 Material Custom Node (Inputs: CausticTex, WorldPos, Time, Scale, Speed, WaterZ)
    float2 uv1 = WorldPos.xy * Scale + float2(Time * Speed, Time * Speed * 0.6);
    float2 uv2 = WorldPos.xy * (Scale * 1.37) - float2(Time * Speed * 0.75, Time * Speed * 1.1);
    float c1 = Texture2DSample(CausticTex, CausticTexSampler, uv1).r;
    float c2 = Texture2DSample(CausticTex, CausticTexSampler, uv2).r;
    float depthFade = saturate((WaterZ - WorldPos.z) / 150.0) * saturate(1.0 - (WaterZ - WorldPos.z) / 1200.0);
    return pow(saturate(min(c1, c2) * 1.9), 2.8) * depthFade;
    ```
  - Assign as a `LightFunction` Material on the `DirectionalLight` (or add into underwater terrain `EmissiveColor` / `DecalActor`).

---

## 5. Volumetric Fog (10), Emissive Bloom (11) & ACES Filmic Tonemapping (12)

Editor Python automation snippet (`unreal` module) to configure soft sun, volumetric fog, selective bloom, and ACES filmic grading on a level:

```python
import unreal

editor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

# 05. Soft Directional Shadows + Volumetric Light Shafts
sun = editor_sub.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 500), unreal.Rotator(-42, 35, 0))
sun_comp = sun.light_component
sun_comp.set_editor_property("light_source_angle", 3.5)            # soft directional penumbra
sun_comp.set_editor_property("volumetric_scattering_intensity", 1.8)

# 10. Volumetric Fog via ExponentialHeightFog
fog = editor_sub.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0))
fog_comp = fog.component
fog_comp.set_editor_property("fog_density", 0.015)
fog_comp.set_editor_property("enable_volumetric_fog", True)
fog_comp.set_editor_property("volumetric_fog_scattering_distribution", 0.65)
fog_comp.set_editor_property("volumetric_fog_extinction_scale", 1.2)
fog_comp.set_editor_property("volumetric_fog_distance", 6000.0)

# 11 & 12. Selective HDR Bloom + ACES Filmic Tone Mapping (UE5 native ACES curve)
ppv = editor_sub.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0))
ppv.set_editor_property("unbound", True)
settings = ppv.settings
settings.override_bloom_intensity = True
settings.bloom_intensity = 0.55
settings.override_bloom_threshold = True
settings.bloom_threshold = 1.0
settings.override_film_slope = True
settings.film_slope = 0.88
settings.override_film_toe = True
settings.film_toe = 0.55
settings.override_film_shoulder = True
settings.film_shoulder = 0.26
ppv.settings = settings
```

- Keep `r.TonemapperFilm=1` enabled (UE5's built-in ACES Filmic curve) and tune `FilmSlope`/`FilmToe`/`FilmShoulder` rather than disabling the filmic tonemapper.
