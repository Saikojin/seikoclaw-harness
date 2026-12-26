# Procedural Material Patterns

## Edge Wear

```
Geometry: Pointiness or Bevel → ColorRamp → Mix with base color/roughness
Mask: Fresnel (high IOR) for edge-only wear
```

## Dirt Accumulation

```
AO (inverted) → Multiply with dirt brown
Combine with cavity mask from curvature
Apply to roughness increase, not albedo darkening alone
```

## Rust Overlay

```
Noise (scale 5–20) → ColorRamp threshold
Mix rust orange-brown over metal base
Increase roughness in rust areas
Metallic: 0 in rust zones
```

## Moss/Growth

```
AO + upward normal (Z+) → Moss green overlay
Roughness increase in moss areas
Subtle subsurface on moss if stylized-realistic
```

## Water Staining

```
Vertical gradient + noise → Darken albedo
Increase roughness slightly
Place on concrete, plaster, ceiling corners
```

## Panel Color Variation

```
Object Info (Random per object) → Hue Saturation Value
Subtle: ±5% hue, ±10% value
```

## Water Caustics (Real-Time / EEVEE Procedural)

```
Texture Coordinate (Object) → Dual 4D Voronoi (DISTANCE_TO_EDGE, scales 4.0 & 6.5, W animated)
→ Multiply / Minimum → ColorRamp (tight bright cyan/white band 0.0–0.12)
→ Add into seabed Emission or project via Sun/Spot Light Shader
```

## Fresnel Rim Light

```
Layer Weight (Facing, blend 0.3–0.4) or Fresnel (IOR 1.3–1.8)
→ Math (POWER 2.5–4.0) → Multiply rim color → Principled Emission Strength
```

## Surface Micro-Imperfection (Procedural Noise + Normal/Roughness)

```
Object Coords → Noise Texture (Scale 8–20, Detail 6–10, Roughness 0.6)
→ Map Range (0.35–0.75) → Principled Roughness
→ Bump (Strength 0.05–0.15, Distance 0.02) → Principled Normal (or combine with Non-Color Normal Map)
```

## Master Graph Pattern

Keep wear/dirt as reusable node groups plugged into master `MAT_*_Base` materials.
