# Tree & Plant LOD Chain + Impostor Strategy

## 1. Canonical 4-Tier Foliage LOD Chain

Generated automatically by `procedural_foliage.py` (`generate_lods=True`):

| LOD | Mesh Name | Branch Depth Kept | Wood Ring Sides | Leaf Cards Kept | Card Scale Inflation | UE5 Screen Size | Target Tri Share |
|---|---|---|---|---|---:|---:|---:|
| **LOD0** | `SM_<Name>_LOD0` | Trunk + Primary + Twigs (`0..2`) | `(8, 6, 4)` | 100% | `1.00×` | `1.00` | 100% |
| **LOD1** | `SM_<Name>_LOD1` | Trunk + Primary (`0..1`) | `(6, 4, 3)` | ~58% | **`1.18×`** | `0.45` | ~30–40% |
| **LOD2** | `SM_<Name>_LOD2` | Trunk + Main Boughs (`0..1`) | `(5, 3, 3)` | ~30% | **`1.42×`** | `0.18` | ~15–22% |
| **LOD3** | `SM_<Name>_LOD3` | Crossed 2-Plane Billboard Impostor | — | 2 quads | Bounds-fit | `0.06` | **4 tris** |

## 2. Why Card Inflation Is Mandatory on LOD1 / LOD2

If you naively delete 50–70% of leaf cards at `LOD1`/`LOD2` (like naive polygon decimation or `tree-gen`'s raw face deletion), the tree visibly "pops" and looks sparse/bald at mid-distance.

**Fix**: Whenever reducing card count by ratio `k`, scale surviving cards up by roughly `1 / sqrt(k)` (clamped to `1.15×–1.45×`) and preserve the outer crown perimeter cards so silhouette volume stays identical across LOD transitions.

## 3. Billboard Impostor (`LOD3`) & Octahedral Upgrades

- **Baseline (`LOD3`)**: Crossed 2-plane vertical billboard (`4 tris`) matching the exact `[min_z..max_z]` and canopy radius bounds. Render orthographic Front (`+Y`) and Side (`+X`) cards with `film_transparent = True` and bake BaseColor + Normal + Alpha.
- **High-Craft Open World (UE5)**: Bake an 8×8 **Octahedral Impostor** texture sheet (or use UE5 HLOD/ImpostorBaker) for zero-popping panoramic forest silhouettes beyond `100–180 m`.

## 4. Trunk-Only Collision Rule (`UCX_`)

- Never generate complex or canopy-enveloping convex hulls for trees.
- Export `UCX_SM_<Name>_01` as a single 8-sided tapered convex prism wrapping only the **lower trunk** (`height = min(65% tree height, max(2.4m, 38% tree height))`).
- Groundcover (`fern`, `grass`) must have **no collision** (`collision.type = "none"`).
