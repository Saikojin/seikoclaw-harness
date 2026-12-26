# 3D scene & environment reference (Godot 4.7)

Depth companion to `godot-3d-essentials`.

## Transform3D

A `Node3D` has a `Transform3D` = `Basis` (3x3 rotation/scale) + `origin` (Vector3).

```gdscript
global_position = Vector3(1, 0, 2)
rotate_y(deg_to_rad(90))                 # rotate about local Y
rotation_degrees = Vector3(0, 45, 0)
look_at(target_global_pos, Vector3.UP)   # global-space orientation
transform = transform.translated_local(Vector3.FORWARD * 2.0)  # move along local -Z
basis = basis.orthonormalized()          # fix drift after many rotations
```

Godot 3D convention: **-Z is forward**, +Y is up, +X is right.

## Camera3D

- `projection`: `PROJECTION_PERSPECTIVE` (fov) or `PROJECTION_ORTHOGONAL` (size).
- `fov`, `near`, `far`, `current`, `make_current()`, `clear_current()`.
- `project_ray_origin(screen_pos)` / `project_ray_normal(screen_pos)` for click-to-world
  picking (combine with a physics raycast).
- `unproject_position(world_pos)` → screen position (e.g. floating health bars).
- For follow/orbit, parent the camera to a pivot `Node3D` and rotate the pivot.

## Lights

| Node | Role | Key props |
|------|------|-----------|
| `DirectionalLight3D` | Sun (parallel rays) | `shadow_enabled`, `light_energy`, `light_angular_distance` (1.5°–4° soft penumbra), `shadow_blur` (1.5–2.5), `directional_shadow_mode` (`SHADOW_PARALLEL_4_SPLITS`), `directional_shadow_blend_splits` |
| `OmniLight3D` | Point light | `omni_range`, `light_energy`, `shadow_enabled`, `light_projector` |
| `SpotLight3D` | Cone | `spot_range`, `spot_angle`, `shadow_enabled`, `light_projector` (caustics/gobos) |
| `AreaLight3D` (4.7+) | Rectangle (screens, light panels) | `area_size`, `area_range`, `area_attenuation`, `area_texture` |

Common: `light_color`, `light_energy`, `light_indirect_energy`, shadow bias settings.
Too many shadow-casting lights hurts performance — bake static lighting where possible.
`AreaLight3D` costs more than omni/spot lights: in Forward+ one visible area light adds cost to every
rendered object, and the Compatibility renderer cannot draw its shadows. Keep it for close-ups
and high-end targets.

## Environment & post-processing

`WorldEnvironment.environment` (an `Environment` resource):

- **Background:** `BG_CLEAR_COLOR`, `BG_COLOR`, `BG_SKY` (with a `Sky` +
  `ProceduralSkyMaterial`/`PanoramaSkyMaterial`).
- **Ambient:** `ambient_light_source` (sky/color/disabled), `ambient_light_color`,
  `ambient_light_energy`.
- **Tonemap:** `tonemap_mode` (`TONE_MAPPER_LINEAR`, `_REINHARDT`, `_FILMIC`, `_ACES`,
  `_AGX`), `tonemap_exposure`, `tonemap_white`.
- **Post:** `glow_enabled` (`glow_hdr_threshold = 1.0`, `glow_bloom = 0.2`, selective HDR bloom), `ssao_enabled` (`ssao_radius`, `ssao_intensity`), `ssil_enabled`,
  `sdfgi_enabled` (real-time GI), `fog_enabled`/`volumetric_fog_enabled` (`volumetric_fog_density = 0.01..0.05`, `volumetric_fog_anisotropy = 0.6`, plus `FogVolume` for local fog),
  `adjustment_enabled` (brightness/contrast/saturation + color correction).

A `CameraAttributes` resource (Practical/Physical) adds DOF, auto-exposure, and exposure
controls, assigned on the camera or environment.

## Materials

`StandardMaterial3D` (PBR) key fields: `albedo_color`/`albedo_texture`, `metallic`,
`roughness` + `roughness_texture`, `normal_enabled`+`normal_texture` (OpenGL `+Y`),
`ao_enabled`+`ao_texture`, `rim_enabled`+`rim`+`rim_tint`, `subsurf_scatter_enabled` +
`subsurf_scatter_strength` (`subsurf_scatter_skin_mode` or `subsurf_scatter_transmittance_enabled`),
`emission_enabled`+`emission`+`emission_energy_multiplier` (>1.0 feeds bloom),
`transparency` (`TRANSPARENCY_ALPHA`/`ALPHA_SCISSOR`), `cull_mode`, `shading_mode`
(`SHADING_MODE_PER_PIXEL` / `UNSHADED`). Apply via `MeshInstance3D.material_override` (all
surfaces) or `set_surface_override_material(i, mat)` (per surface). `ORMMaterial3D` packs
occlusion/roughness/metallic into one texture. Attach `NoiseTexture2D` (`FastNoiseLite`,
`seamless = true`, optional `as_normal_map = true`) for procedural surface detail.

## Planar Reflections & Water Caustics

- **Planar reflection (flat water/floors):** Pair a `SubViewport` + mirrored `Camera3D`
  (position reflected across `y = water_y`, inverted X rotation, water layer excluded from
  `cull_mask`) and sample `ViewportTexture` in the water shader at flipped `SCREEN_UV` with
  wave-normal distortion and Fresnel blend.
- **Water caustics:** Scroll two seamless Voronoi/cellular `NoiseTexture2D` layers in
  opposite directions inside a spatial shader (`EMISSION` on seabed) or project a caustic
  texture via `SpotLight3D.light_projector` / `Decal`.

## GridMap & MeshLibrary

1. Build a scene where each child is a mesh + optional collision; export it as a
   `MeshLibrary` (Scene > Export As > MeshLibrary). In 4.7+ a dedicated `MeshLibrary` editor
   (like the 2D `TileSet` editor) makes adding and
   editing items much quicker.
2. Assign the `MeshLibrary` to the `GridMap.mesh_library` and set `cell_size`.
3. Paint in the editor, or from code:
   ```gdscript
   grid.set_cell_item(Vector3i(x, y, z), item_id, orientation)
   grid.get_cell_item(Vector3i(x, y, z))          # -1 if empty (GridMap.INVALID_CELL_ITEM)
   grid.get_used_cells()
   grid.clear()
   grid.map_to_local(cell) / grid.local_to_map(pos)
   ```
   Orientation comes from `GridMap.get_orthogonal_index_from_basis(basis)`.

## Baked lighting & probes

- `LightmapGI` — bake static GI into lightmaps for static geometry (mark meshes "bake").
- `ReflectionProbe` — local cubemap reflections for an area.
- `VoxelGI` / `SDFGI` — dynamic GI (heavier). Use baked lightmaps for ship-quality static
  scenes and reserve real-time GI for dynamic needs.
