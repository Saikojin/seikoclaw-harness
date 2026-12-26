---
name: gamedev-unity-rendering-lookdev
description: >
  Configure Unity 6 URP and HDRP 3D rendering, PBR materials, soft directional
  shadows, subsurface scattering, planar water reflections, caustics, Fresnel
  rim, volumetric fog, selective HDR bloom, and ACES tonemapping.
---

# Unity 6 Rendering & Lookdev (URP / HDRP)

Production recipes for all 12 real-time 3D lookdev techniques in Unity 6 (URP 17+ and HDRP).

## When to Use

- Configuring PBR materials (`Lit`, Shader Graph, HLSL), lighting, water surfaces, atmosphere, or post-processing Volumes in Unity 6.
- Writing C# setup scripts via `script-execute` or `script-update-or-create` to configure URP/HDRP lights, materials, and `Volume` profiles.

---

## 1. Surface Shading: Procedural Noise (01), Normal (02), Roughness/Smoothness (03) & AO (04)

- **Unity Smoothness Convention**: Unity's `Lit` shader uses **Smoothness = `1.0 - Roughness`**. If importing a Roughness map from Blender/Poly Haven, invert it before packing into the Alpha channel of `_MetallicGlossMap` (URP) or HDRP Mask Map (`R=Metallic, G=AO, B=Detail, A=Smoothness`).
- **Normal Map Convention**: Unity expects **DirectX (`-Y` green channel)** normals. Mark textures `TextureImporterType.NormalMap`; flip green if importing OpenGL (`nor_gl`) maps.
- **URP Material Setup (C#)**:
```csharp
using UnityEngine;

public static class LookdevMaterialHelper
{
    public static Material CreateUrpLit(
        Color baseColor, Texture2D normalMap, Texture2D metallicSmoothness,
        Texture2D occlusionMap, float smoothness = 0.55f, Color? hdrEmission = null)
    {
        var mat = new Material(Shader.Find("Universal Render Pipeline/Lit"));
        mat.SetColor("_BaseColor", baseColor);
        mat.SetFloat("_Smoothness", smoothness);
        if (normalMap != null) {
            mat.EnableKeyword("_NORMALMAP");
            mat.SetTexture("_BumpMap", normalMap);
            mat.SetFloat("_BumpScale", 0.85f);
        }
        if (metallicSmoothness != null) {
            mat.EnableKeyword("_METALLICSPECGLOSSMAP");
            mat.SetTexture("_MetallicGlossMap", metallicSmoothness);
        }
        if (occlusionMap != null) {
            mat.SetTexture("_OcclusionMap", occlusionMap);
            mat.SetFloat("_OcclusionStrength", 0.8f);
        }
        if (hdrEmission.HasValue) {
            mat.EnableKeyword("_EMISSION");
            mat.SetColor("_EmissionColor", hdrEmission.Value);
        }
        return mat;
    }
}
```
- **Screen-Space AO**: Add **Screen Space Ambient Occlusion** Renderer Feature to `UniversalRendererData` (`Source = Depth Normals`, `Intensity = 0.4–0.7`, `Radius = 0.35`).
- **Procedural Noise**: In Shader Graph, feed `Position (Object)` → `Gradient Noise` / `Simple Noise` → `Remap` (`0.25..0.65`) into `Smoothness` and `Normal From Height` (strength `0.08`) for organic micro-imperfections.

---

## 2. Soft Directional Shadows (05)

- Set `Light.type = LightType.Directional`, `Light.shadows = LightShadows.Soft`, `Light.shadowStrength = 0.9f`.
- In `UniversalRenderPipelineAsset`: enable **Soft Shadows** (Medium or High PCF kernel), `shadowCascadeCount = 4`, `mainLightShadowmapResolution = 2048`.
- In **HDRP**: set `HDAdditionalLightData.angularDiameter = 3.5f` (2°–6° for natural soft penumbra) and enable PCSS filtering.

---

## 3. Subsurface Scattering (06) & Fresnel Rim Light (09)

- **HDRP**: Set Material Type to `Subsurface Scattering` and bind a `DiffusionProfileSettings` asset (`Scattering Distance` with `R > G > B` for skin/wax, or `Transmission` for thin foliage).
- **URP HLSL / Shader Graph Custom Function (Wrap SSS + Fresnel Rim)**:
```hlsl
void SubsurfaceAndFresnel_float(
    float3 NormalWS, float3 ViewDirWS, float3 LightDirWS, float3 LightColor,
    float3 SubsurfaceColor, float Thickness, float RimPower, float3 RimColor,
    out float3 OutEmission)
{
    // Backlit translucent scatter (foliage, wax, ears)
    float3 backLightDir = normalize(LightDirWS + NormalWS * 0.35);
    float vDotH = pow(saturate(dot(ViewDirWS, -backLightDir)), 4.0);
    float3 sss = LightColor * SubsurfaceColor * vDotH * Thickness;

    // Grazing-angle Fresnel rim separation
    float fresnel = pow(1.0 - saturate(dot(normalize(NormalWS), normalize(ViewDirWS))), RimPower);
    OutEmission = sss + RimColor * fresnel;
}
```

---

## 4. Planar Reflection (07) & Animated Water Caustics (08)

- **Planar Reflection**:
  - **HDRP**: Place a `PlanarReflectionProbe` at `y = waterY`, matching water bounds.
  - **URP**: Use a secondary `Camera` mirrored across `Plane(Vector3.up, -waterY)` with `camera.projectionMatrix = camera.CalculateObliqueMatrix(clipPlane)` rendering into a half-res `RenderTexture` (`_PlanarReflectionTex`), excluding the `Water` layer. Sample in the water shader at `screenUV + waveNormal.xz * _Distortion` and blend via Fresnel (`F0 = 0.02` for water).
- **Water Caustics (Dual-Scrolling Voronoi HLSL)**:
```hlsl
float3 SampleCaustics(Texture2D causticTex, SamplerState samp, float3 worldPos, float time, float3 tint)
{
    float2 uv1 = worldPos.xz * 0.22 + float2(time * 0.04, time * 0.02);
    float2 uv2 = worldPos.xz * 0.31 - float2(time * 0.03, time * 0.05);
    float c1 = causticTex.Sample(samp, uv1).r;
    float c2 = causticTex.Sample(samp, uv2).r;
    float caustic = pow(saturate(min(c1, c2) * 1.8), 2.5);
    return tint * caustic;
}
```
  Apply either in the underwater seabed shader (masked by `worldPos.y < _WaterLevel`) or via a **URP Decal Projector** / directional Light Cookie.

---

## 5. Volumetric Fog (10), Emissive Bloom (11) & ACES Filmic Tonemapping (12)

```csharp
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

public static class LookdevPostSetup
{
    public static void ConfigureUrpVolumeAndFog(Volume globalVolume)
    {
        // 10. Exponential Fog baseline (pair with URP Volumetric Fog Renderer Feature or HDRP Volumetric Fog for shafts)
        RenderSettings.fog = true;
        RenderSettings.fogMode = FogMode.ExponentialSquared;
        RenderSettings.fogColor = new Color(0.55f, 0.65f, 0.78f);
        RenderSettings.fogDensity = 0.015f;

        var profile = globalVolume.profile;

        // 11. Selective HDR Bloom (only HDR emissives > 1.0 glow)
        if (!profile.TryGet(out Bloom bloom)) bloom = profile.Add<Bloom>(true);
        bloom.threshold.Override(1.0f);
        bloom.intensity.Override(0.35f);
        bloom.scatter.Override(0.65f);

        // 12. ACES Filmic Tone Mapping
        if (!profile.TryGet(out Tonemapping tonemap)) tonemap = profile.Add<Tonemapping>(true);
        tonemap.mode.Override(TonemappingMode.ACES);
    }
}
```
- Always confirm **HDR** is enabled on the `UniversalRenderPipelineAsset` and `renderPostProcessing = true` on `UniversalAdditionalCameraData`; without HDR, selective bloom (`threshold >= 1.0`) and ACES highlight rolloff clamp to `[0, 1]`.
