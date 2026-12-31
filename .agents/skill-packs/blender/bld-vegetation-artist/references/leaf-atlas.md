# Leaf Atlas, Card Clusters & Radial Canopy Normals

## 1. Card Cluster Geometry (Solving Cardboard Planes)

Never place flat isolated square planes or 40,000 single-leaf polygons on game trees:

- **Crossed & Cupped Clusters (`crossed_cards`)**: Place 2 intersecting quads rotated ~90° around the twig axis, with slight upward cupping (`card_cup_depth = 0.10–0.15 × length`). Anchor the quad's bottom-center edge directly on the twig so wind flutter pivots from the stem.
- **Stylized Clusters (`stylized_clusters`)**: 3 intersecting planes at 60° increments with bolder silhouettes and higher radial normal blending (`0.85–0.92`) for painterly/Ghibli canopies.
- **Blades (`blades` for grass, ferns, palms)**: Tapered multi-segment arched ribbons with 0 alpha transparency whenever possible (opaque geometry eliminates quad overdraw on dense grass fields).

## 2. Leaf Atlas Packing Rules

- Pack 3–4 branchlet/twig variants per 2048×2048 atlas (`BaseColor`, `Normal`, `Opacity/Alpha`, `Roughness`, `Subsurface/Translucency`).
- **Pivot Discipline**: Place the stem attachment point at the bottom-center of each UV tile `(U=0.5, V=0.0)` matching `procedural_foliage.py` card UVs.
- **Alpha Padding (Dilation)**: Dilate leaf base color at least **16–32 px** into transparent pixels (never black/white background bleed) to prevent dark fringes on mipmaps.
- **Alpha Mode**: Use **Alpha Clip / Masked** (`AlphaClip = 0.35–0.50`) or dithered temporal alpha; avoid sorted translucent alpha blending on foliage canopies.

## 3. Radial / Hemispherical Normal Transfer

Raw flat quad normals cause abrupt light/shadow flips across intersecting cards. Compute blended outward normals from the canopy centroid `(cx, cy, cz)`:

```python
# Blender 4.2+ / 5.x custom split normal transfer (no deprecated use_auto_smooth)
import mathutils

crown_center = mathutils.Vector((cx, cy, cz))
loop_normals = []
for poly in mesh.polygons:
    geo_n = poly.normal.normalized()
    for loop_idx in poly.loop_indices:
        v = mesh.vertices[mesh.loops[loop_idx].vertex_index]
        radial = (v.co - crown_center)
        radial.z = max(radial.z + 0.15, -0.35)  # subtle sky-lift prevents dark under-canopy
        radial.normalize()
        if geo_n.dot(radial) < 0.0:
            geo_n = -geo_n
        loop_normals.append(geo_n.lerp(radial, 0.78).normalized())
mesh.normals_split_custom_set(loop_normals)
```

## 4. UE5 Nanite vs. Masked Alpha Card Tradeoff

- **Standard LOD Trees (`LOD0..LOD3`)**: Use crossed masked alpha cards (fast, low triangle count, works across UE5/Godot/Unity/WebGL).
- **UE5 Nanite Hero Foliage**: Masked pixels cost significantly more in Nanite programmable rasterization. If enabling Nanite on close-up hero trees, either keep cards **tightly cut-out** (minimize empty transparent card area) with `Preserve Area = True`, or model **opaque twig geometry** (`bAllowNanite = True` with zero alpha mask).
