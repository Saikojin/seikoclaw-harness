# Blender Python (bpy) Procedural Recipes for Game Development

This reference contains production-ready Python scripts for use with `execute_blender_code`.

---

## 1. Scene Initialization & Studio Lighting

Clears existing objects and creates a three-point studio lighting setup with a ground plane:

```python
import bpy

# 1. Clear existing objects
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

# 2. Add Ground Plane
bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
ground = bpy.context.active_object
ground.name = "Ground_Plane"

# 3. Create Studio Lights
# Key Light
bpy.ops.object.light_add(type='AREA', location=(4, -4, 5))
key = bpy.context.active_object
key.name = "Light_Key"
key.data.energy = 300
key.data.size = 2.0

# Fill Light
bpy.ops.object.light_add(type='AREA', location=(-4, -2, 3))
fill = bpy.context.active_object
fill.name = "Light_Fill"
fill.data.energy = 100
fill.data.size = 3.0

# Rim / Back Light
bpy.ops.object.light_add(type='POINT', location=(0, 4, 4))
rim = bpy.context.active_object
rim.name = "Light_Rim"
rim.data.energy = 250

# 4. Setup Camera
bpy.ops.object.camera_add(location=(0, -6, 3), rotation=(1.1, 0, 0))
cam = bpy.context.active_object
cam.name = "Main_Camera"
bpy.context.scene.camera = cam
```

---

## 2. Low-Poly Stylized Dungeon Chest (Procedural Mesh & Bevel)

Creates a stylized chest with separate lid, metal bands, and gold clasp:

```python
import bpy

# Base Box
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.5))
chest_base = bpy.context.active_object
chest_base.name = "Chest_Base"
chest_base.scale = (1.4, 0.9, 0.7)
bpy.ops.object.transform_apply(scale=True)

# Add Bevel Modifier for stylized edge highlight
bevel = chest_base.modifiers.new(name="Stylized_Bevel", type='BEVEL')
bevel.width = 0.04
bevel.segments = 2

# Apply Wood Material
mat_wood = bpy.data.materials.new(name="M_Chest_Wood")
mat_wood.use_nodes = True
p_wood = next(n for n in mat_wood.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
p_wood.inputs["Base Color"].default_value = (0.28, 0.15, 0.08, 1.0)
p_wood.inputs["Roughness"].default_value = 0.65
chest_base.data.materials.append(mat_wood)

# Metal Trim Frame
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.5))
trim = bpy.context.active_object
trim.name = "Chest_Trim"
trim.scale = (1.42, 0.92, 0.72)
bpy.ops.object.transform_apply(scale=True)

mat_metal = bpy.data.materials.new(name="M_Chest_Metal")
mat_metal.use_nodes = True
p_metal = next(n for n in mat_metal.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
p_metal.inputs["Base Color"].default_value = (0.12, 0.12, 0.14, 1.0)
p_metal.inputs["Metallic"].default_value = 0.85
p_metal.inputs["Roughness"].default_value = 0.35
trim.data.materials.append(mat_metal)
```

---

## 3. Automated 8-Direction Isometric Sprite Renderer

Renders the active scene from 8 isometric angles (0°, 45°, 90°, 135°, 180°, 225°, 270°, 315°) to disk for 2D game engines:

```python
import bpy
import math
import os

output_dir = "d:/DevWorkspace/GameProject/assets/sprites/character_iso"
os.makedirs(output_dir, exist_ok=True)

scene = bpy.context.scene
scene.render.resolution_x = 128
scene.render.resolution_y = 128
scene.render.film_transparent = True  # Transparent PNG background

cam = scene.camera
if not cam:
    bpy.ops.object.camera_add(location=(0, -7, 5))
    cam = bpy.context.active_object
    scene.camera = cam

# Set Orthographic Camera for pure isometric rendering
cam.data.type = 'ORTHO'
cam.data.ortho_scale = 3.5

# Standard Isometric Pitch: ~54.7 degrees (math.atan(math.sqrt(2)))
pitch = math.atan(math.sqrt(2))

directions = ["S", "SW", "W", "NW", "N", "NE", "E", "SE"]
angles = [0, 45, 90, 135, 180, 225, 270, 315]

dist = 8.0

for name, deg in zip(directions, angles):
    rad = math.radians(deg)
    cam.location.x = dist * math.sin(rad)
    cam.location.y = -dist * math.cos(rad)
    cam.location.z = dist * 0.707
    cam.rotation_euler = (pitch, 0, rad)
    
    scene.render.filepath = os.path.join(output_dir, f"walk_{name}.png")
    bpy.ops.render.render(write_still=True)
```

---

## 4. Production glTF/GLB Export with PBR Materials

Exports the selected 3D object as a self-contained binary GLB for Godot, WebGL, or Unreal Engine:

```python
import bpy

def export_active_as_glb(target_filepath):
    # Ensure active object is selected
    bpy.ops.object.select_all(action='DESELECT')
    obj = bpy.context.active_object
    if not obj:
        raise ValueError("No active object to export")
    obj.select_set(True)

    bpy.ops.export_scene.gltf(
        filepath=target_filepath,
        export_format='GLB',
        use_selection=True,
        export_apply=True,
        export_materials='EXPORT',
        export_cameras=False,
        export_lights=False,
        export_yup=True
    )

# Example usage:
# export_active_as_glb("d:/DevWorkspace/GameProject/assets/models/chest.glb")
```

---

## 5. Appending / Linking External `.blend` Assets (BlendSwap Pipeline)

Appends collections, hierarchies, and objects from an external `.blend` library into the active scene, preserving parent-child rigs, selecting new items, and automatically grounding to $Z=0$:

```python
import bpy
import mathutils
from pathlib import Path

def append_blend_asset(blend_filepath, link=False, ground_to_z=True):
    blend_path = Path(blend_filepath).resolve().as_posix()
    if not Path(blend_path).exists():
        raise FileNotFoundError(f"Asset file not found: {blend_path}")

    # Deselect all objects in current scene
    bpy.ops.object.select_all(action='DESELECT')

    # 1. Inspect and load data-blocks
    with bpy.data.libraries.load(blend_path, link=link) as (data_from, data_to):
        if data_from.collections:
            # Prefer collections: preserves hierarchies, armatures, and group transforms
            data_to.collections = list(data_from.collections)
        elif data_from.objects:
            data_to.objects = list(data_from.objects)
        elif data_from.materials:
            data_to.materials = list(data_from.materials)

    # 2. Link newly loaded collections/objects to active scene collection
    appended_objects = []
    if hasattr(data_to, 'collections') and data_to.collections:
        for coll in data_to.collections:
            if coll:
                bpy.context.scene.collection.children.link(coll)
                appended_objects.extend(coll.all_objects)
    elif hasattr(data_to, 'objects') and data_to.objects:
        for obj in data_to.objects:
            if obj:
                bpy.context.scene.collection.objects.link(obj)
                appended_objects.append(obj)

    # 3. Grounding and View Selection
    if appended_objects:
        for obj in appended_objects:
            if obj:
                obj.select_set(True)

        if ground_to_z:
            mesh_objs = [o for o in appended_objects if o and o.type == 'MESH']
            if mesh_objs:
                all_min_z = []
                for obj in mesh_objs:
                    bbox_corners = [obj.matrix_world @ mathutils.Vector(corner) for corner in obj.bound_box]
                    all_min_z.append(min(corner.z for corner in bbox_corners))
                global_min_z = min(all_min_z)
                # Translate root parent objects only
                for root in [o for o in appended_objects if o and o.parent is None]:
                    root.location.z -= global_min_z

        bpy.context.view_layer.objects.active = appended_objects[0]
        print(f"Loaded {len(appended_objects)} objects from {blend_path}")
        return appended_objects

    return []

# Example usage:
# append_blend_asset("d:/DevWorkspace/SeikoClaw-Harness/assets/blendswap/chest.blend")
```

---

## 6. In-Scene DCC Validation & Punch Remediation Recipes

### A. Quick In-Scene Assertion Script (Execute via `execute_blender_code`)
```python
import bpy, bmesh, mathutils

def validate_active_model(max_tris=15000):
    obj = bpy.context.active_object
    if not obj or obj.type != 'MESH':
        return {"status": "FAIL", "error": "No active mesh object"}

    errors = []
    
    # 1. Scale applied check
    if any(abs(s - 1.0) > 1e-4 for s in obj.scale):
        errors.append(f"Unapplied scale: {tuple(round(s, 4) for s in obj.scale)}. Run bpy.ops.object.transform_apply(scale=True)")

    # 2. Ground check
    bbox = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
    min_z = min(c.z for c in bbox)
    if abs(min_z) > 0.005:
        errors.append(f"Not grounded: min Z is {min_z:.4f}m. Lowest vertex must rest on Z=0")

    # 3. Manifold check
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    non_manifold_edges = [e for e in bm.edges if not e.is_manifold]
    loose_verts = [v for v in bm.verts if len(v.link_edges) == 0]
    bm.free()

    if non_manifold_edges:
        errors.append(f"Mesh has {len(non_manifold_edges)} non-manifold edges")
    if loose_verts:
        errors.append(f"Mesh has {len(loose_verts)} loose vertices")

    # 4. Triangle budget
    tri_count = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    if tri_count > max_tris:
        errors.append(f"Poly count {tri_count} exceeds budget of {max_tris}")

    status = "PASS" if not errors else "FAIL"
    print(f"[{status}] Validation for '{obj.name}': {errors if errors else '0 defects'}")
    return {"status": status, "triangles": tri_count, "errors": errors}

# Run assertion
validate_active_model(max_tris=15000)
```

### B. Common Actionable Remediation Snippets

#### 1. Instant Transform & Grounding Fix
```python
import bpy, mathutils

obj = bpy.context.active_object
# Apply scale and rotation
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

# Snap minimum Z to 0.0
bbox = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
min_z = min(c.z for c in bbox)
obj.location.z -= min_z
bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
```

#### 2. Clean Non-Manifold Geometry & Remove Doubles
```python
import bpy, bmesh

obj = bpy.context.active_object
bm = bmesh.new()
bm.from_mesh(obj.data)

# Merge duplicate vertices within 0.1mm
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0001)

# Recalculate face normals outward
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

# Delete loose isolated geometry
loose_verts = [v for v in bm.verts if len(v.link_edges) == 0]
bmesh.ops.delete(bm, geom=loose_verts, context='VERTS')

bm.to_mesh(obj.data)
bm.free()
obj.data.update()
```

#### 3. PBR Material Metallicity & Roughness Punch Fix
```python
import bpy

mat = bpy.context.active_object.active_material
if mat and mat.use_nodes:
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    # Brass/Gold: Metallic 1.0, Roughness 0.2-0.3, Golden Base Color
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Base Color"].default_value = (0.78, 0.57, 0.22, 1.0)
```

---

## 7. 12-Technique Lookdev, Water & Atmosphere `bpy` Recipes (Blender 4.2+ / 5.x)

All snippets below look up nodes by `node.type` (never localized display names) so they run safely across any Blender locale.

### A. PBR Surface Stack: Procedural Noise (01), Normal Map (02), Roughness Map (03), AO (04), SSS (06) & Fresnel Rim (09)
```python
import bpy

def build_lookdev_material(
    name="MAT_Lookdev_Hero",
    base_color=(0.45, 0.36, 0.30, 1.0),
    normal_img_path=None,
    roughness_img_path=None,
    sss_weight=0.0,
    rim_color=(0.35, 0.75, 1.0, 1.0),
    rim_strength=0.4,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")

    # 01. Procedural Noise -> micro-imperfection roughness & subtle bump
    tex_coord = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 12.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.6
    links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])

    # 03. Roughness Map (or procedural roughness variation via Map Range)
    if roughness_img_path:
        rough_tex = nodes.new("ShaderNodeTexImage")
        rough_tex.image = bpy.data.images.load(roughness_img_path, check_existing=True)
        rough_tex.image.colorspace_settings.name = "Non-Color"
        links.new(rough_tex.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        map_r = nodes.new("ShaderNodeMapRange")
        map_r.inputs["To Min"].default_value = 0.35
        map_r.inputs["To Max"].default_value = 0.72
        links.new(noise.outputs["Fac"], map_r.inputs["Value"])
        links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])

    # 02. Normal Mapping (Non-Color tangent-space map) or Noise Bump fallback
    if normal_img_path:
        norm_tex = nodes.new("ShaderNodeTexImage")
        norm_tex.image = bpy.data.images.load(normal_img_path, check_existing=True)
        norm_tex.image.colorspace_settings.name = "Non-Color"
        norm_map = nodes.new("ShaderNodeNormalMap")
        norm_map.inputs["Strength"].default_value = 0.85
        links.new(norm_tex.outputs["Color"], norm_map.inputs["Color"])
        links.new(norm_map.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.12
        bump.inputs["Distance"].default_value = 0.02
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # 04. Ambient Occlusion -> crevice darkening multiplied into Base Color
    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.45
    ao.inputs["Color"].default_value = base_color
    mix_ao = nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs["Factor"].default_value = 0.5
    mix_ao.inputs["A"].default_value = base_color
    links.new(ao.outputs["AO"], mix_ao.inputs["B"])
    links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    # 06. Subsurface Scattering (skin, wax, foliage, jade)
    if sss_weight > 0.0:
        bsdf.subsurface_method = "RANDOM_WALK"
        if "Subsurface Weight" in bsdf.inputs:
            bsdf.inputs["Subsurface Weight"].default_value = sss_weight
        if "Subsurface Radius" in bsdf.inputs:
            bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.2, 0.1)
        if "Subsurface Scale" in bsdf.inputs:
            bsdf.inputs["Subsurface Scale"].default_value = 0.02

    # 09. Fresnel Rim Light -> grazing-angle edge emission
    if rim_strength > 0.0:
        lw = nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.35
        pwr = nodes.new("ShaderNodeMath")
        pwr.operation = "POWER"
        pwr.inputs[1].default_value = 3.0
        links.new(lw.outputs["Facing"], pwr.inputs[0])
        scale = nodes.new("ShaderNodeMath")
        scale.operation = "MULTIPLY"
        scale.inputs[1].default_value = rim_strength
        links.new(pwr.outputs["Value"], scale.inputs[0])
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = rim_color
            links.new(scale.outputs["Value"], bsdf.inputs["Emission Strength"])

    return mat
```

### B. Water Surface: Planar Reflection Probe (07) & Animated Procedural Water Caustics (08)
```python
import bpy
import math

def setup_planar_water_and_caustics(water_z=0.0, size=20.0, seabed_obj=None):
    # 07. Water mesh + EEVEE Next Planar Reflection Probe
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, water_z))
    water = bpy.context.active_object
    water.name = "Water_Surface"

    mat = bpy.data.materials.new(name="MAT_Water_Planar")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.04, 0.16, 0.22, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.03
    bsdf.inputs["IOR"].default_value = 1.333
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.85

    # Subtle animated wave normal via Noise -> Bump
    tc = nodes.new("ShaderNodeTexCoord")
    wave_noise = nodes.new("ShaderNodeTexNoise")
    wave_noise.noise_dimensions = "4D"
    wave_noise.inputs["Scale"].default_value = 6.0
    wave_noise.inputs["Detail"].default_value = 4.0
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.06
    links.new(tc.outputs["Object"], wave_noise.inputs["Vector"])
    links.new(wave_noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    water.data.materials.append(mat)

    # Planar Reflection Light Probe (EEVEE Next crisp flat reflections)
    bpy.ops.object.lightprobe_add(type="PLANE", location=(0, 0, water_z + 0.01))
    probe = bpy.context.active_object
    probe.name = "LPR_Water_Planar"
    probe.scale = (size * 0.5, size * 0.5, 1.0)

    # 08. Cycles Shadow Caustics flags (water casts, seabed receives)
    if hasattr(water, "cycles"):
        water.cycles.is_caustics_caster = True
    if seabed_obj and hasattr(seabed_obj, "cycles"):
        seabed_obj.cycles.is_caustics_receiver = True

    # Real-time / EEVEE procedural Voronoi caustic overlay material for seabed
    if seabed_obj:
        bed_mat = bpy.data.materials.new(name="MAT_Seabed_Caustics")
        bed_mat.use_nodes = True
        bn, bl = bed_mat.node_tree.nodes, bed_mat.node_tree.links
        bed_bsdf = next(n for n in bn if n.type == "BSDF_PRINCIPLED")
        bed_bsdf.inputs["Base Color"].default_value = (0.18, 0.22, 0.20, 1.0)
        bed_bsdf.inputs["Roughness"].default_value = 0.85

        btc = bn.new("ShaderNodeTexCoord")
        vor = bn.new("ShaderNodeTexVoronoi")
        vor.voronoi_dimensions = "4D"
        vor.feature = "DISTANCE_TO_EDGE"
        vor.inputs["Scale"].default_value = 4.5
        # Invert + sharpen Voronoi ridges into glowing underwater caustic webs
        ramp = bn.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (0.55, 0.92, 1.0, 1.0)
        ramp.color_ramp.elements[1].position = 0.12
        ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
        bl.new(btc.outputs["Object"], vor.inputs["Vector"])
        bl.new(vor.outputs["Distance"], ramp.inputs["Fac"])
        if "Emission Color" in bed_bsdf.inputs:
            bl.new(ramp.outputs["Color"], bed_bsdf.inputs["Emission Color"])
            bed_bsdf.inputs["Emission Strength"].default_value = 1.6
        seabed_obj.data.materials.clear()
        seabed_obj.data.materials.append(bed_mat)

    return water, probe
```

### C. Atmosphere & Cinema Finishing: Soft Sun Shadows (05), Volumetric Fog (10), Emissive Bloom (11) & AgX/ACES Tone Mapping (12)
```python
import bpy
import math

def setup_atmosphere_and_post(sun_softness_deg=5.0, fog_density=0.015, bloom_threshold=1.0):
    scene = bpy.context.scene

    # 05. Soft Directional Shadows (Sun angular diameter controls penumbra softness)
    bpy.ops.object.light_add(type="SUN", location=(0, 0, 10))
    sun = bpy.context.active_object
    sun.name = "LGT_Key_Sun_Soft"
    sun.rotation_euler = (math.radians(48), math.radians(15), math.radians(32))
    sun.data.energy = 4.0
    sun.data.angle = math.radians(sun_softness_deg)  # 0.5 deg = sharp, 4-8 deg = soft natural
    if hasattr(sun.data, "cycles"):
        sun.data.cycles.is_caustics_light = True

    # 10. Volumetric Fog (World Volume Scatter with directional anisotropy for light shafts)
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    wn, wl = world.node_tree.nodes, world.node_tree.links
    w_out = next(n for n in wn if n.type == "OUTPUT_WORLD")
    vol = wn.new("ShaderNodeVolumeScatter")
    vol.inputs["Color"].default_value = (0.78, 0.85, 0.94, 1.0)
    vol.inputs["Density"].default_value = fog_density
    vol.inputs["Anisotropy"].default_value = 0.6
    wl.new(vol.outputs["Volume"], w_out.inputs["Volume"])
    if hasattr(scene.eevee, "use_volumetric_shadows"):
        scene.eevee.use_volumetric_shadows = True

    # 11. Emissive Bloom via Compositor Glare (Fog Glow) - works in Cycles & EEVEE Next (4.2+/5.x)
    scene.use_nodes = True
    cn, cl = scene.node_tree.nodes, scene.node_tree.links
    rl = next((n for n in cn if n.type == "R_LAYERS"), None) or cn.new("CompositorNodeRLayers")
    comp = next((n for n in cn if n.type == "COMPOSITE"), None) or cn.new("CompositorNodeComposite")
    glare = cn.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    glare.threshold = bloom_threshold
    glare.size = 7
    glare.mix = -0.35
    cl.new(rl.outputs["Image"], glare.inputs["Image"])
    cl.new(glare.outputs["Image"], comp.inputs["Image"])

    # 12. Filmic / AgX / ACES Tone Mapping (check available OCIO view transforms safely)
    valid_vt = [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
    for preferred in ("ACES 1.3 - SDR Video", "AgX", "Filmic"):
        if preferred in valid_vt:
            scene.view_settings.view_transform = preferred
            break
    valid_looks = [i.identifier for i in scene.view_settings.bl_rna.properties["look"].enum_items]
    for look in ("AgX - Medium High Contrast", "Medium High Contrast", "None"):
        if look in valid_looks:
            scene.view_settings.look = look
            break
    scene.view_settings.exposure = 0.1
```

---

## 8. Organic Character Pipeline: High-Poly Sculpt -> Rig-Aware Retopo -> Cycles Cage Bake

Use this pipeline for characters, creatures, and complex organic forms—never box/boolean-model a hero character directly into final low-poly topology.

### A. High-Poly Sculpt Preparation (`COL_Sculpt_HighPoly`)
Fuse organic blockout primitives into a watertight, contiguous-quad high-poly canvas so silhouette, proportions, and surface character can be iterated freely before worrying about game topology:

```python
import bpy

def prepare_highpoly_sculpt(blockout_objs, name="Sculpt_Hero_HighPoly", voxel_size=0.015, multires_levels=2):
    """Join organic blockout parts into a high-poly sculpt mesh inside COL_Sculpt_HighPoly."""
    col = bpy.data.collections.get("COL_Sculpt_HighPoly") or bpy.data.collections.new("COL_Sculpt_HighPoly")
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)

    bpy.ops.object.select_all(action="DESELECT")
    for obj in blockout_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = blockout_objs[0]
    if len(blockout_objs) > 1:
        bpy.ops.object.join()

    high = bpy.context.active_object
    high.name = name
    for c in list(high.users_collection):
        c.objects.unlink(high)
    col.objects.link(high)

    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    # Voxel remesh into uniform watertight quads for freeform sculpting
    high.data.remesh_voxel_size = voxel_size
    high.data.use_remesh_preserve_volume = True
    bpy.ops.object.voxel_remesh()

    # Optional Multiresolution stack for secondary/tertiary detail passes
    if multires_levels > 0:
        mr = high.modifiers.new(name="Multires", type="MULTIRES")
        for _ in range(multires_levels):
            bpy.ops.object.multires_subdivide(modifier=mr.name, mode="CATMULL_CLARK")

    bpy.ops.object.shade_smooth()
    print(f"[SCULPT_READY] '{high.name}' faces={len(high.data.polygons)} voxel_size={voxel_size}")
    return high
```

### B. Rig-Aware Retopology & Shrinkwrap Projection (`COL_Geo_LowPoly`)
Create the game-ready low-poly mesh knowing upfront it **will be skinned and rigged**, projecting cleanly onto the high-poly sculpt and preserving even-sized quads across deforming joints:

```python
import bpy

def retopo_and_project(high_obj, name="SM_Hero_LowPoly", target_faces=12000, use_symmetry=True):
    """Duplicate high-poly sculpt, quad-remesh to target budget, shrinkwrap back, and UV unwrap."""
    col = bpy.data.collections.get("COL_Geo_LowPoly") or bpy.data.collections.new("COL_Geo_LowPoly")
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)

    low = high_obj.copy()
    low.data = high_obj.data.copy()
    low.name = name
    low.modifiers.clear()
    col.objects.link(low)

    bpy.ops.object.select_all(action="DESELECT")
    low.select_set(True)
    bpy.context.view_layer.objects.active = low

    # QuadriFlow produces clean quad-dominant flow; refine elbow/knee/neck/face loops manually or via BMesh
    bpy.ops.object.quadriflow_remesh(
        use_mesh_symmetry=use_symmetry,
        use_preserve_sharp=False,
        use_preserve_boundary=True,
        preserve_attributes=False,
        smooth_normals=True,
        mode="FACES",
        target_faces=target_faces,
    )

    # Project retopo surface tightly back onto high-poly silhouette
    sw = low.modifiers.new(name="Retopo_Shrinkwrap", type="SHRINKWRAP")
    sw.target = high_obj
    sw.wrap_method = "NEAREST_SURFACEPOINT"
    sw.wrap_mode = "ON_SURFACE"
    bpy.ops.object.modifier_apply(modifier=sw.name)

    # Unwrap clean UVs for baking (replace with seam-guided unwrap for hero faces)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15192, island_margin=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.shade_smooth()

    quads = sum(1 for p in low.data.polygons if len(p.vertices) == 4)
    ratio = quads / max(1, len(low.data.polygons))
    print(f"[RETOPO_DONE] '{low.name}' polys={len(low.data.polygons)} quad_ratio={ratio:.2%}")
    return low
```

### C. Cycles High-to-Low Bake (Normal, AO, Optional Displacement) & PBR Wiring
Bakes multi-million-poly sculpt detail onto the low-poly mesh so silhouette and surface detail remain near-indistinguishable at a fraction of the polycount:

```python
import os
import bpy

def bake_high_to_low(
    high_obj,
    low_obj,
    out_dir,
    asset_slug="Hero",
    tex_size=2048,
    cage_extrusion=0.03,
    max_ray_distance=0.08,
    bake_displacement=False,
):
    """Bake Tangent Normal, Ambient Occlusion (and optional Displacement) from high_obj -> low_obj."""
    os.makedirs(out_dir, exist_ok=True)
    scene = bpy.context.scene
    prev_engine = scene.render.engine
    valid_engines = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    if "CYCLES" not in valid_engines:
        raise RuntimeError("Cycles render engine is required for Selected-to-Active baking.")

    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.render.bake.use_selected_to_active = True
    scene.render.bake.cage_extrusion = cage_extrusion
    scene.render.bake.max_ray_distance = max_ray_distance
    scene.render.bake.margin = 16
    scene.render.bake.use_clear = True

    # Ensure low_obj has a node-based Principled BSDF material
    mat = low_obj.active_material or bpy.data.materials.new(name=f"MAT_{asset_slug}_Baked")
    mat.use_nodes = True
    if not low_obj.data.materials:
        low_obj.data.materials.append(mat)
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")

    def _bake_map(bake_type, suffix, colorspace="Non-Color"):
        img_name = f"T_{asset_slug}_{suffix}"
        img = bpy.data.images.new(name=img_name, width=tex_size, height=tex_size, alpha=False)
        img.colorspace_settings.name = colorspace
        tex_node = nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nodes.active = tex_node

        bpy.ops.object.select_all(action="DESELECT")
        high_obj.hide_render = False
        high_obj.select_set(True)
        low_obj.select_set(True)
        bpy.context.view_layer.objects.active = low_obj

        bpy.ops.object.bake(type=bake_type)
        filepath = os.path.join(out_dir, f"{img_name}.png")
        img.filepath_raw = filepath
        img.file_format = "PNG"
        img.save()
        return tex_node, filepath

    norm_node, norm_path = _bake_map("NORMAL", "Normal", "Non-Color")
    ao_node, ao_path = _bake_map("AO", "AO", "Non-Color")
    disp_path = None
    if bake_displacement:
        _, disp_path = _bake_map("EMIT", "Displacement", "Non-Color")  # or Multires bake_type='DISPLACEMENT'

    # Wire Normal map into Principled BSDF
    norm_map = nodes.new("ShaderNodeNormalMap")
    norm_map.inputs["Strength"].default_value = 1.0
    links.new(norm_node.outputs["Color"], norm_map.inputs["Color"])
    links.new(norm_map.outputs["Normal"], bsdf.inputs["Normal"])

    # Multiply AO subtly into Base Color (keep AO separate for engine ORM packing too)
    mix_ao = nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs["Factor"].default_value = 0.45
    mix_ao.inputs["A"].default_value = tuple(bsdf.inputs["Base Color"].default_value)
    links.new(ao_node.outputs["Color"], mix_ao.inputs["B"])
    links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    scene.render.engine = prev_engine
    return {"normal": norm_path, "ao": ao_path, "displacement": disp_path}
```

---

## 9. Automated Pose-Stress Rigging & Weight-Seam Verification Loop

Never stop at `parent_set(type='ARMATURE_AUTO')`. Clean vertex weights to real-time engine limits (`<=4` influences, normalized), then step the rig through extreme joint bends to detect stretching, pinching, and seam tearing automatically before handing off to animation.

### A. Real-Time Skin Weight Hygiene (`<=4` Influences + Normalize All)
```python
import bpy

def clean_skin_weights(mesh_obj, max_influences=4):
    """Enforce game-engine GPU skinning limits: max 4 bone influences per vertex, normalized to 1.0."""
    bpy.ops.object.select_all(action="DESELECT")
    mesh_obj.select_set(True)
    bpy.context.view_layer.objects.active = mesh_obj
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_limit_total(group_select_mode="BONE_DEFORM", limit=max_influences)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)
    bpy.ops.object.vertex_group_clean(group_select_mode="BONE_DEFORM", limit=0.001)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")
```

### B. Multi-Pose Deformation & Seam Stress Auditor (`run_pose_stress_audit`)
```python
import bpy
import math
import json

# Heuristic bone-name matcher -> test rotations (Euler XYZ degrees) for common joints
POSE_BATTERY = {
    "arms_overhead": [
        (("upperarm", "arm_upper", "shoulder", "upper_arm"), (0, 0, 120)),
    ],
    "elbows_knees_bend": [
        (("forearm", "arm_lower", "lower_arm", "elbow"), (0, 0, 110)),
        (("shin", "leg_lower", "lower_leg", "calf", "knee"), (110, 0, 0)),
    ],
    "deep_crouch": [
        (("thigh", "leg_upper", "upper_leg"), (-95, 0, 0)),
        (("shin", "leg_lower", "lower_leg", "calf"), (115, 0, 0)),
        (("spine",), (25, 0, 0)),
    ],
    "torso_neck_twist": [
        (("spine",), (0, 25, 0)),
        (("neck", "head"), (15, 35, 0)),
    ],
    "jaw_fingers_tail": [
        (("jaw",), (35, 0, 0)),
        (("finger", "thumb", "index", "middle", "ring", "pinky", "claw"), (65, 0, 0)),
        (("tail",), (0, 30, 25)),
    ],
}

def _match_bones(arm_obj, keywords):
    out = []
    for pb in arm_obj.pose.bones:
        lname = pb.name.lower()
        if any(k in lname for k in keywords):
            out.append(pb)
    return out

def _dominant_group(mesh_obj, vert_idx):
    v = mesh_obj.data.vertices[vert_idx]
    if not v.groups:
        return "UNSKINNED"
    best = max(v.groups, key=lambda g: g.weight)
    return mesh_obj.vertex_groups[best.group].name

def run_pose_stress_audit(mesh_obj, arm_obj, max_stretch_ratio=2.2, min_compress_ratio=0.2):
    """
    Steps arm_obj through POSE_BATTERY and measures deformed edge stretch/compression vs rest pose.
    Returns structured defect report attributing seam/bend issues to specific bones, then restores bind pose.
    """
    depsgraph = bpy.context.evaluated_depsgraph_get()
    # Save original pose transforms & rest edge lengths
    saved_rots = {pb.name: (pb.rotation_mode, pb.rotation_euler.copy(), pb.rotation_quaternion.copy()) for pb in arm_obj.pose.bones}

    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()

    rest_eval = mesh_obj.evaluated_get(depsgraph)
    rest_mesh = rest_eval.to_mesh()
    rest_lengths = [
        (rest_mesh.vertices[e.vertices[0]].co - rest_mesh.vertices[e.vertices[1]].co).length
        for e in rest_mesh.edges
    ]
    edge_verts = [(e.vertices[0], e.vertices[1]) for e in rest_mesh.edges]
    rest_eval.to_mesh_clear()

    pose_reports = {}
    all_passed = True

    try:
        for pose_name, rules in POSE_BATTERY.items():
            for pb in arm_obj.pose.bones:
                pb.rotation_euler = (0.0, 0.0, 0.0)
            posed_bones = []
            for keywords, deg_xyz in rules:
                for pb in _match_bones(arm_obj, keywords):
                    sign = -1.0 if (".r" in pb.name.lower() or pb.name.lower().startswith("r_")) else 1.0
                    pb.rotation_euler = (
                        math.radians(deg_xyz[0]),
                        math.radians(deg_xyz[1] * sign),
                        math.radians(deg_xyz[2] * sign),
                    )
                    posed_bones.append(pb.name)

            bpy.context.view_layer.update()
            eval_obj = mesh_obj.evaluated_get(depsgraph)
            dm = eval_obj.to_mesh()

            worst_stretch = 1.0
            worst_compress = 1.0
            stretch_hotspots = {}
            pinch_hotspots = {}
            collapsed_faces = sum(1 for p in dm.polygons if p.area < 1e-7)

            for idx, (v0, v1) in enumerate(edge_verts):
                rlen = rest_lengths[idx]
                if rlen < 1e-5:
                    continue
                dlen = (dm.vertices[v0].co - dm.vertices[v1].co).length
                ratio = dlen / rlen
                if ratio > worst_stretch:
                    worst_stretch = ratio
                if ratio < worst_compress:
                    worst_compress = ratio
                if ratio > max_stretch_ratio:
                    grp = _dominant_group(mesh_obj, v0)
                    stretch_hotspots[grp] = stretch_hotspots.get(grp, 0) + 1
                elif ratio < min_compress_ratio:
                    grp = _dominant_group(mesh_obj, v0)
                    pinch_hotspots[grp] = pinch_hotspots.get(grp, 0) + 1

            eval_obj.to_mesh_clear()
            passed = (not stretch_hotspots) and (not pinch_hotspots) and (collapsed_faces == 0)
            if not passed:
                all_passed = False
            pose_reports[pose_name] = {
                "passed": passed,
                "posed_bones": len(posed_bones),
                "worst_stretch_ratio": round(worst_stretch, 3),
                "worst_compress_ratio": round(worst_compress, 3),
                "collapsed_faces": collapsed_faces,
                "stretch_hotspots_by_bone": stretch_hotspots,
                "pinch_hotspots_by_bone": pinch_hotspots,
            }
    finally:
        # Always restore exact original bind pose
        for pb in arm_obj.pose.bones:
            mode, eul, quat = saved_rots[pb.name]
            pb.rotation_mode = mode
            pb.rotation_euler = eul
            pb.rotation_quaternion = quat
        bpy.context.view_layer.update()

    report = {"status": "PASS" if all_passed else "FAIL", "passed": all_passed, "poses": pose_reports}
    print(json.dumps(report, indent=2))
    return report
```

---

## 10. 6-Panel Hero & Close-Up Inspection Sheet Renderer

A `512px` 4-view full-body thumbnail hides normal-bake seams, facial edge flow, finger weight tearing, and skin texture artifacts. Render a **2×3 (6-panel) stage contact sheet** mixing full-body orthographics with tight close-ups (head/face, hands/joints, back/detail) at every character stage gate (Sculpt, Bake Parity, and Rig/Pose):

```python
import os
import math
import bpy
import mathutils

def render_6panel_character_sheet(target_obj, out_dir, stage_tag="sculpt", panel_res=512):
    """
    Renders 6 diagnostic views into out_dir (Front, Side, Back, Face Close-up, Hand/Joint Close-up, 3/4 Detail).
    Optionally stitch into a 2x3 PNG sheet using Pillow if available.
    """
    os.makedirs(out_dir, exist_ok=True)
    scene = bpy.context.scene
    prev_res = (scene.render.resolution_x, scene.render.resolution_y)
    scene.render.resolution_x = panel_res
    scene.render.resolution_y = panel_res

    bbox = [target_obj.matrix_world @ mathutils.Vector(c) for c in target_obj.bound_box]
    min_c = mathutils.Vector((min(c.x for c in bbox), min(c.y for c in bbox), min(c.z for c in bbox)))
    max_c = mathutils.Vector((max(c.x for c in bbox), max(c.y for c in bbox), max(c.z for c in bbox)))
    center = (min_c + max_c) * 0.5
    size = max_c - min_c
    h = max(size.z, 0.1)
    w = max(size.x, 0.1)

    # Create temporary inspection camera
    cam_data = bpy.data.cameras.new(name="CAM_Inspect6P")
    cam_data.lens = 65.0
    cam_obj = bpy.data.objects.new(name="CAM_Inspect6P", object_data=cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    prev_cam = scene.camera
    scene.camera = cam_obj

    def _aim(cam_pos, aim_target):
        cam_obj.location = cam_pos
        direction = mathutils.Vector(aim_target) - mathutils.Vector(cam_pos)
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    head_target = mathutils.Vector((center.x, center.y, min_c.z + h * 0.84))
    hand_target = mathutils.Vector((center.x + w * 0.38, center.y, min_c.z + h * 0.48))
    dist_full = h * 1.9
    dist_close = h * 0.55

    shots = [
        ("01_front_full", center + mathutils.Vector((0, -dist_full, 0)), center),
        ("02_side_full",  center + mathutils.Vector((dist_full, 0, 0)), center),
        ("03_back_full",  center + mathutils.Vector((0, dist_full, 0)), center),
        ("04_head_34",    head_target + mathutils.Vector((dist_close * 0.55, -dist_close * 0.85, dist_close * 0.15)), head_target),
        ("05_head_front", head_target + mathutils.Vector((0, -dist_close, 0)), head_target),
        ("06_joint_hand", hand_target + mathutils.Vector((dist_close * 0.4, -dist_close * 0.8, dist_close * 0.1)), hand_target),
    ]

    rendered_paths = []
    try:
        for label, pos, aim in shots:
            _aim(pos, aim)
            path = os.path.join(out_dir, f"{stage_tag}_{label}.png")
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True)
            rendered_paths.append(path)
    finally:
        scene.camera = prev_cam
        scene.render.resolution_x, scene.render.resolution_y = prev_res
        bpy.data.objects.remove(cam_obj, do_unlink=True)
        bpy.data.cameras.remove(cam_data, do_unlink=True)

    # Assemble 2x3 contact sheet if Pillow is available in Blender Python
    sheet_path = os.path.join(out_dir, f"{stage_tag}_6panel_sheet.png")
    try:
        from PIL import Image
        sheet = Image.new("RGB", (panel_res * 3, panel_res * 2), (24, 28, 36))
        for i, p in enumerate(rendered_paths):
            with Image.open(p) as im:
                sheet.paste(im.convert("RGB"), ((i % 3) * panel_res, (i // 3) * panel_res))
        sheet.save(sheet_path)
        return {"sheet": sheet_path, "panels": rendered_paths}
    except ImportError:
        return {"sheet": None, "panels": rendered_paths}
```

---

## 11. 8-View Body/Face Turnaround & Holdout Camera Rig (ZONA + OpenCV Ruler)

Locks camera position, focal length, resolution, and transparent silhouette matte across rounds so `scripts/visual_diff_ruler.py` can measure exact Silhouette IoU, pixel heatmaps, and multi-angle regressions—plus reserves 3 unseen holdout angles with alternate lighting for final anti-overfitting sign-off.

```python
import os
import json
import math
import bpy
import mathutils

def render_8view_turnaround(
    target_obj,
    out_dir,
    focus="body",       # "body" or "face"
    panel_res=512,
    lens=65.0,
    transparent=True,
    angles=(0, 45, 90, 135, 180, 225, 270, 315),
):
    """
    Renders 8 locked turnaround views (every 45 deg) for full body or close-up face likeness,
    writes `camera_lock.json` for `scripts/visual_diff_ruler.py --camera-meta`, and stitches a 2x4 sheet.
    """
    os.makedirs(out_dir, exist_ok=True)
    scene = bpy.context.scene
    prev_res = (scene.render.resolution_x, scene.render.resolution_y)
    prev_trans = scene.render.film_transparent
    prev_fmt = scene.render.image_settings.color_mode

    scene.render.resolution_x = panel_res
    scene.render.resolution_y = panel_res
    scene.render.film_transparent = transparent
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"

    bbox = [target_obj.matrix_world @ mathutils.Vector(c) for c in target_obj.bound_box]
    min_c = mathutils.Vector((min(c.x for c in bbox), min(c.y for c in bbox), min(c.z for c in bbox)))
    max_c = mathutils.Vector((max(c.x for c in bbox), max(c.y for c in bbox), max(c.z for c in bbox)))
    center = (min_c + max_c) * 0.5
    h = max((max_c - min_c).z, 0.1)

    if focus == "face":
        aim_target = mathutils.Vector((center.x, center.y, min_c.z + h * 0.85))
        dist = h * 0.48
    else:
        aim_target = center
        dist = h * 1.95

    cam_data = bpy.data.cameras.new(name=f"CAM_Turn8_{focus}")
    cam_data.lens = lens
    cam_obj = bpy.data.objects.new(name=f"CAM_Turn8_{focus}", object_data=cam_data)
    scene.collection.objects.link(cam_obj)
    prev_cam = scene.camera
    scene.camera = cam_obj

    rendered = []
    cam_views = {}
    try:
        for deg in angles:
            rad = math.radians(deg)
            # 0 deg = front (-Y), rotating counter-clockwise around +Z
            pos = aim_target + mathutils.Vector((math.sin(rad) * dist, -math.cos(rad) * dist, 0.0))
            cam_obj.location = pos
            cam_obj.rotation_euler = (aim_target - pos).to_track_quat("-Z", "Y").to_euler()
            tag = f"{focus}_{deg:03d}"
            path = os.path.join(out_dir, f"{tag}.png")
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True)
            rendered.append((tag, path))
            cam_views[tag] = {"deg": deg, "location": [round(v, 5) for v in pos], "target": [round(v, 5) for v in aim_target]}
    finally:
        scene.camera = prev_cam
        scene.render.resolution_x, scene.render.resolution_y = prev_res
        scene.render.film_transparent = prev_trans
        scene.render.image_settings.color_mode = prev_fmt
        bpy.data.objects.remove(cam_obj, do_unlink=True)
        bpy.data.cameras.remove(cam_data, do_unlink=True)

    lock_meta = {
        "focus": focus,
        "resolution": [panel_res, panel_res],
        "lens_mm": lens,
        "transparent": transparent,
        "views": cam_views,
    }
    lock_path = os.path.join(out_dir, f"camera_lock_{focus}.json")
    with open(lock_path, "w", encoding="utf-8") as f:
        json.dump(lock_meta, f, indent=2)

    sheet_path = os.path.join(out_dir, f"{focus}_8view_sheet.png")
    try:
        from PIL import Image
        sheet = Image.new("RGB", (panel_res * 4, panel_res * 2), (20, 24, 30))
        for i, (_, p) in enumerate(rendered):
            with Image.open(p) as im:
                sheet.paste(im.convert("RGB"), ((i % 4) * panel_res, (i // 4) * panel_res))
        sheet.save(sheet_path)
    except ImportError:
        sheet_path = None

    return {"sheet": sheet_path, "camera_lock": lock_path, "panels": dict(rendered)}


def render_holdout_views(target_obj, out_dir, panel_res=512, lens=50.0):
    """
    Renders 3 unseen holdout views (high-3/4, low-3/4, rear-oblique) with temporary raking rim light.
    NEVER use these views during iterative mesh edits; run only at final sign-off to catch overfitting.
    """
    os.makedirs(out_dir, exist_ok=True)
    scene = bpy.context.scene
    prev_res = (scene.render.resolution_x, scene.render.resolution_y)
    scene.render.resolution_x = panel_res
    scene.render.resolution_y = panel_res

    bbox = [target_obj.matrix_world @ mathutils.Vector(c) for c in target_obj.bound_box]
    min_c = mathutils.Vector((min(c.x for c in bbox), min(c.y for c in bbox), min(c.z for c in bbox)))
    max_c = mathutils.Vector((max(c.x for c in bbox), max(c.y for c in bbox), max(c.z for c in bbox)))
    center = (min_c + max_c) * 0.5
    h = max((max_c - min_c).z, 0.1)
    dist = h * 1.9

    cam_data = bpy.data.cameras.new(name="CAM_Holdout")
    cam_data.lens = lens
    cam_obj = bpy.data.objects.new(name="CAM_Holdout", object_data=cam_data)
    scene.collection.objects.link(cam_obj)
    prev_cam = scene.camera
    scene.camera = cam_obj

    # Temporary raking rim light to expose surface dents/seams hidden under flat key lighting
    lgt_data = bpy.data.lights.new(name="LGT_Holdout_Rim", type="AREA")
    lgt_data.energy = 180.0
    lgt_obj = bpy.data.objects.new(name="LGT_Holdout_Rim", object_data=lgt_data)
    scene.collection.objects.link(lgt_obj)
    lgt_obj.location = center + mathutils.Vector((-dist * 0.8, dist * 0.7, h * 0.8))
    lgt_obj.rotation_euler = (center - lgt_obj.location).to_track_quat("-Z", "Y").to_euler()

    shots = [
        ("holdout_high_34", center + mathutils.Vector((dist * 0.65, -dist * 0.65, dist * 0.48))),
        ("holdout_low_34",  center + mathutils.Vector((-dist * 0.68, -dist * 0.62, -dist * 0.22))),
        ("holdout_rear_oblique", center + mathutils.Vector((-dist * 0.55, dist * 0.78, dist * 0.25))),
    ]
    paths = []
    try:
        for name, pos in shots:
            cam_obj.location = pos
            cam_obj.rotation_euler = (center - pos).to_track_quat("-Z", "Y").to_euler()
            path = os.path.join(out_dir, f"{name}.png")
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True)
            paths.append(path)
    finally:
        scene.camera = prev_cam
        scene.render.resolution_x, scene.render.resolution_y = prev_res
        bpy.data.objects.remove(cam_obj, do_unlink=True)
        bpy.data.cameras.remove(cam_data, do_unlink=True)
        bpy.data.objects.remove(lgt_obj, do_unlink=True)
        bpy.data.lights.remove(lgt_data, do_unlink=True)

    return {"holdout_panels": paths}
```

---

## 12. Anatomical Joint Rotation Limits (`apply_anatomical_joint_limits`)

Attach local `LIMIT_ROTATION` constraints before generating any AI keyframes so wrists cannot twist grotesquely and elbows/knees cannot hyper-extend backwards.

```python
import math
import bpy

# Human anatomical local-space rotation bounds (min_deg, max_deg) per axis (X=pitch/flex, Y=twist, Z=roll/abduct)
HUMANOID_JOINT_LIMITS_DEG = {
    ("hand", "wrist"): ((-70, 70), (-20, 20), (-20, 35)),
    ("forearm", "lower_arm", "arm_lower", "elbow"): ((0, 145), (-80, 80), (-5, 5)),
    ("upperarm", "upper_arm", "arm_upper"): ((-60, 165), (-70, 90), (-40, 130)),
    ("neck",): ((-40, 50), (-65, 65), (-35, 35)),
    ("head",): ((-35, 45), (-70, 70), (-30, 30)),
    ("spine", "chest"): ((-30, 45), (-35, 35), (-25, 25)),
    ("thigh", "upper_leg", "leg_upper"): ((-120, 30), (-45, 45), (-45, 20)),
    ("shin", "lower_leg", "leg_lower", "calf", "knee"): ((0, 140), (-10, 10), (-5, 5)),
    ("foot", "ankle"): ((-45, 25), (-20, 20), (-25, 25)),
}

def apply_anatomical_joint_limits(arm_obj, overwrite=True):
    """Attach LOCAL LIMIT_ROTATION constraints with real human bounds to matched humanoid pose bones."""
    applied = []
    for pb in arm_obj.pose.bones:
        lname = pb.name.lower()
        matched_bounds = None
        for keywords, bounds in HUMANOID_JOINT_LIMITS_DEG.items():
            if any(k in lname for k in keywords):
                matched_bounds = bounds
                break
        if matched_bounds is None:
            continue

        con = next((c for c in pb.constraints if c.type == "LIMIT_ROTATION" and c.name == "AnatomicalLimit"), None)
        if con is None:
            con = pb.constraints.new(type="LIMIT_ROTATION")
            con.name = "AnatomicalLimit"
        elif not overwrite:
            continue

        con.owner_space = "LOCAL"
        con.use_transform_limit = True
        (x0, x1), (y0, y1), (z0, z1) = matched_bounds
        con.use_limit_x, con.min_x, con.max_x = True, math.radians(x0), math.radians(x1)
        con.use_limit_y, con.min_y, con.max_y = True, math.radians(y0), math.radians(y1)
        con.use_limit_z, con.min_z, con.max_z = True, math.radians(z0), math.radians(z1)
        applied.append(pb.name)
    return {"constrained_bones": applied, "count": len(applied)}
```

---

## 13. Automated Animation QA (`audit_animation_clip`) & Front-View 0.25x Clipping Strip

Deterministically audits an animated armature for **foot sliding**, **joint snapping**, **loop continuity**, and the **duplicate first/last loop-frame hitch**, then renders a dense front + 3/4-front motion contact sheet (0.25x-equivalent inspection) to expose arm-through-torso clipping invisible from side views.

```python
import os
import json
import math
import bpy
import mathutils

def audit_animation_clip(
    arm_obj,
    cyclic=True,
    ground_z_threshold=0.04,
    max_foot_slide_m=0.015,
    max_joint_step_deg=35.0,
    max_loop_seam_deg=5.0,
):
    """
    Steps through scene.frame_start..scene.frame_end and checks:
      1. Foot sliding (horizontal XY travel while foot/toe bone Z <= ground_z_threshold)
      2. Joint snapping (per-frame quaternion delta > max_joint_step_deg)
      3. Cyclic loop continuity + duplicate first/last frame detection (2-frame stutter pitfall)
    """
    scene = bpy.context.scene
    f_start, f_end = scene.frame_start, scene.frame_end
    orig_frame = scene.frame_current

    foot_bones = [pb.name for pb in arm_obj.pose.bones if any(k in pb.name.lower() for k in ("foot", "toe", "ankle"))]
    bone_names = [pb.name for pb in arm_obj.pose.bones]

    quats_by_frame = []
    feet_by_frame = []
    try:
        for f in range(f_start, f_end + 1):
            scene.frame_set(f)
            bpy.context.view_layer.update()
            quats_by_frame.append({b: arm_obj.pose.bones[b].matrix_basis.to_quaternion().normalized() for b in bone_names})
            feet_by_frame.append({b: (arm_obj.matrix_world @ arm_obj.pose.bones[b].head).copy() for b in foot_bones})
    finally:
        scene.frame_set(orig_frame)

    max_slide = 0.0
    slide_frames = []
    max_snap = 0.0
    snap_events = []

    for i in range(1, len(quats_by_frame)):
        frame_num = f_start + i
        for b in foot_bones:
            p0, p1 = feet_by_frame[i - 1][b], feet_by_frame[i][b]
            if p0.z <= ground_z_threshold and p1.z <= ground_z_threshold:
                xy = math.hypot(p1.x - p0.x, p1.y - p0.y)
                if xy > max_slide:
                    max_slide = xy
                if xy > max_foot_slide_m:
                    slide_frames.append({"frame": frame_num, "bone": b, "slide_m": round(xy, 4)})
        for b in bone_names:
            q0, q1 = quats_by_frame[i - 1][b], quats_by_frame[i][b]
            dot = min(1.0, abs(q0.dot(q1)))
            deg = math.degrees(2.0 * math.acos(dot))
            if deg > max_snap:
                max_snap = deg
            if deg > max_joint_step_deg:
                snap_events.append({"frame": frame_num, "bone": b, "step_deg": round(deg, 2)})

    loop_seam_deg = 0.0
    duplicate_end_frame = False
    failures = []
    if slide_frames:
        failures.append("foot_sliding")
    if snap_events:
        failures.append("joint_snapping")

    if cyclic and len(quats_by_frame) >= 3:
        # Compare last playback frame -> first playback frame
        seam_deltas = [
            math.degrees(2.0 * math.acos(min(1.0, abs(quats_by_frame[-1][b].dot(quats_by_frame[0][b])))))
            for b in bone_names
        ]
        loop_seam_deg = max(seam_deltas) if seam_deltas else 0.0
        # If frame_end pose is identical to frame_start, playback plays the same pose twice in a row!
        if loop_seam_deg < 0.05:
            duplicate_end_frame = True
            failures.append("duplicate_loop_end_frame")
        elif loop_seam_deg > max(max_loop_seam_deg, max_joint_step_deg):
            failures.append("loop_discontinuity")

    report = {
        "status": "PASS" if not failures else "FAIL",
        "passed": len(failures) == 0,
        "frame_range": [f_start, f_end],
        "cyclic": cyclic,
        "failures": failures,
        "max_foot_slide_m": round(max_slide, 4),
        "max_joint_step_deg": round(max_snap, 2),
        "loop_wrap_deg": round(loop_seam_deg, 2),
        "duplicate_end_frame": duplicate_end_frame,
        "slide_events": slide_frames[:10],
        "snap_events": snap_events[:10],
    }
    print(json.dumps(report, indent=2))
    return report


def render_front_motion_strip(target_obj, out_dir, steps=16, view="front", panel_res=320):
    """
    Renders a dense 4x4 (0.25x-equivalent) front or 3/4-front motion contact sheet across
    scene.frame_start..scene.frame_end to catch arm-through-torso clipping invisible in side views.
    """
    os.makedirs(out_dir, exist_ok=True)
    scene = bpy.context.scene
    f_start, f_end = scene.frame_start, scene.frame_end
    orig_frame = scene.frame_current
    prev_res = (scene.render.resolution_x, scene.render.resolution_y)
    scene.render.resolution_x = panel_res
    scene.render.resolution_y = panel_res

    bbox = [target_obj.matrix_world @ mathutils.Vector(c) for c in target_obj.bound_box]
    min_c = mathutils.Vector((min(c.x for c in bbox), min(c.y for c in bbox), min(c.z for c in bbox)))
    max_c = mathutils.Vector((max(c.x for c in bbox), max(c.y for c in bbox), max(c.z for c in bbox)))
    center = (min_c + max_c) * 0.5
    h = max((max_c - min_c).z, 0.1)
    dist = h * 1.95
    rad = math.radians(0.0 if view == "front" else 35.0)
    cam_pos = center + mathutils.Vector((math.sin(rad) * dist, -math.cos(rad) * dist, 0.0))

    cam_data = bpy.data.cameras.new(name=f"CAM_Motion_{view}")
    cam_data.lens = 65.0
    cam_obj = bpy.data.objects.new(name=f"CAM_Motion_{view}", object_data=cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = cam_pos
    cam_obj.rotation_euler = (center - cam_pos).to_track_quat("-Z", "Y").to_euler()
    prev_cam = scene.camera
    scene.camera = cam_obj

    frames = [f_start + (f_end - f_start) * (i / max(steps - 1, 1)) for i in range(steps)]
    rendered = []
    try:
        for idx, f_val in enumerate(frames):
            f_int = int(math.floor(f_val))
            scene.frame_set(f_int, subframe=f_val - f_int)
            path = os.path.join(out_dir, f"motion_{view}_{idx:02d}.png")
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True)
            rendered.append(path)
    finally:
        scene.frame_set(orig_frame)
        scene.camera = prev_cam
        scene.render.resolution_x, scene.render.resolution_y = prev_res
        bpy.data.objects.remove(cam_obj, do_unlink=True)
        bpy.data.cameras.remove(cam_data, do_unlink=True)

    sheet_path = os.path.join(out_dir, f"motion_{view}_strip.png")
    try:
        from PIL import Image
        cols = 4
        rows = int(math.ceil(len(rendered) / cols))
        sheet = Image.new("RGB", (panel_res * cols, panel_res * rows), (20, 24, 30))
        for i, p in enumerate(rendered):
            with Image.open(p) as im:
                sheet.paste(im.convert("RGB"), ((i % cols) * panel_res, (i // cols) * panel_res))
        sheet.save(sheet_path)
    except ImportError:
        sheet_path = None
    return {"sheet": sheet_path, "panels": rendered}
```

---

## 14. Procedural Organic SDF Modeling & Parametric Geometry Nodes (`bpy` 4.2+ / 5.x)

Build smooth organic forms (boulders, alien flora, stylized rocks, creature blockouts) using **Signed Distance Fields (SDF)** inside Geometry Nodes (`Volume Cube` → SDF math + smooth-union → `Volume to Mesh`) with **every parameter exposed as modifier inputs** (`interface.new_socket`) so art direction can iterate without rewriting scripts:

```python
import bpy


def build_sdf_organic_rock(
    name: str = "SM_SDF_OrganicRock",
    radius: float = 0.85,
    noise_scale: float = 2.4,
    noise_strength: float = 0.22,
    voxel_res: int = 48,
):
    """Create a parametric SDF-driven organic mesh in Geometry Nodes with exposed sockets."""
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    mod = obj.modifiers.new(name="GN_SDF_Organic", type="NODES")
    ng = bpy.data.node_groups.new(name=f"GN_{name}", type="GeometryNodeTree")
    mod.node_group = ng

    # Expose parameters in Blender 4.0+ / 5.x NodeTreeInterface
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    s_rad = ng.interface.new_socket("Radius", in_out="INPUT", socket_type="NodeSocketFloat")
    s_rad.default_value = radius
    s_scale = ng.interface.new_socket("NoiseScale", in_out="INPUT", socket_type="NodeSocketFloat")
    s_scale.default_value = noise_scale
    s_amp = ng.interface.new_socket("NoiseStrength", in_out="INPUT", socket_type="NodeSocketFloat")
    s_amp.default_value = noise_strength
    s_res = ng.interface.new_socket("VoxelResolution", in_out="INPUT", socket_type="NodeSocketInt")
    s_res.default_value = voxel_res

    nodes, links = ng.nodes, ng.links
    n_in = nodes.new("NodeGroupInput")
    n_out = nodes.new("NodeGroupOutput")
    n_pos = nodes.new("GeometryNodeInputPosition")

    # Sphere SDF: length(p) - radius
    n_len = nodes.new("ShaderNodeVectorMath")
    n_len.operation = "LENGTH"
    n_sub = nodes.new("ShaderNodeMath")
    n_sub.operation = "SUBTRACT"

    # 3D FBM noise displacement in SDF domain: (noise - 0.5) * strength
    n_noise = nodes.new("ShaderNodeTexNoise")
    n_noise.inputs["Detail"].default_value = 4.0
    n_noise.inputs["Roughness"].default_value = 0.55
    n_center = nodes.new("ShaderNodeMath")
    n_center.operation = "SUBTRACT"
    n_center.inputs[1].default_value = 0.5
    n_mul = nodes.new("ShaderNodeMath")
    n_mul.operation = "MULTIPLY"
    n_sdf = nodes.new("ShaderNodeMath")
    n_sdf.operation = "ADD"
    # Invert sign so interior (sdf < 0) has positive density for Volume to Mesh
    n_neg = nodes.new("ShaderNodeMath")
    n_neg.operation = "MULTIPLY"
    n_neg.inputs[1].default_value = -1.0

    n_vcube = nodes.new("GeometryNodeVolumeCube")
    n_vcube.inputs["Min"].default_value = (-1.6, -1.6, -1.6)
    n_vcube.inputs["Max"].default_value = (1.6, 1.6, 1.6)
    n_v2m = nodes.new("GeometryNodeVolumeToMesh")
    n_v2m.inputs["Threshold"].default_value = 0.0
    n_smooth = nodes.new("GeometryNodeSetShadeSmooth")

    links.new(n_pos.outputs["Position"], n_len.inputs[0])
    links.new(n_len.outputs["Value"], n_sub.inputs[0])
    links.new(n_in.outputs["Radius"], n_sub.inputs[1])
    links.new(n_pos.outputs["Position"], n_noise.inputs["Vector"])
    links.new(n_in.outputs["NoiseScale"], n_noise.inputs["Scale"])
    links.new(n_noise.outputs["Fac"], n_center.inputs[0])
    links.new(n_center.outputs["Value"], n_mul.inputs[0])
    links.new(n_in.outputs["NoiseStrength"], n_mul.inputs[1])
    links.new(n_sub.outputs["Value"], n_sdf.inputs[0])
    links.new(n_mul.outputs["Value"], n_sdf.inputs[1])
    links.new(n_sdf.outputs["Value"], n_neg.inputs[0])
    links.new(n_neg.outputs["Value"], n_vcube.inputs["Density"])
    for axis in ("Resolution X", "Resolution Y", "Resolution Z"):
        links.new(n_in.outputs["VoxelResolution"], n_vcube.inputs[axis])
    links.new(n_vcube.outputs["Volume"], n_v2m.inputs["Volume"])
    links.new(n_v2m.outputs["Mesh"], n_smooth.inputs["Geometry"])
    links.new(n_smooth.outputs["Geometry"], n_out.inputs["Geometry"])
    return obj
```

---

## 15. Anti-Plastic PBR Weathering Material (`create_weathered_pbr_material`)

Eliminates uniform plastic-looking AI/procedural materials by wiring **Bevel/Pointiness edge wear**, **inverted-AO cavity grime**, and **multi-scale roughness variation** directly into `Principled BSDF`:

```python
import bpy


def create_weathered_pbr_material(
    name: str = "MAT_Weathered_Metal",
    base_rgba=(0.24, 0.27, 0.31, 1.0),
    edge_rgba=(0.68, 0.71, 0.75, 1.0),
    dirt_rgba=(0.08, 0.06, 0.05, 1.0),
    metallic: float = 0.85,
    rough_min: float = 0.25,
    rough_max: float = 0.72,
):
    """Build an anti-plastic Principled BSDF with edge wear, AO grime, and roughness noise."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Metallic"].default_value = metallic

    # 1. Object-space procedural noise for roughness + micro-bump breakup
    n_coord = nodes.new("ShaderNodeTexCoord")
    n_noise = nodes.new("ShaderNodeTexNoise")
    n_noise.inputs["Scale"].default_value = 9.0
    n_noise.inputs["Detail"].default_value = 8.0
    n_noise.inputs["Roughness"].default_value = 0.62
    n_rmap = nodes.new("ShaderNodeMapRange")
    n_rmap.inputs["To Min"].default_value = rough_min
    n_rmap.inputs["To Max"].default_value = rough_max

    links.new(n_coord.outputs["Object"], n_noise.inputs["Vector"])
    links.new(n_noise.outputs["Fac"], n_rmap.inputs["Value"])
    links.new(n_rmap.outputs["Result"], bsdf.inputs["Roughness"])

    n_bump = nodes.new("ShaderNodeBump")
    n_bump.inputs["Strength"].default_value = 0.08
    n_bump.inputs["Distance"].default_value = 0.01
    links.new(n_noise.outputs["Fac"], n_bump.inputs["Height"])
    links.new(n_bump.outputs["Normal"], bsdf.inputs["Normal"])

    # 2. Cavity dirt from Ambient Occlusion + edge wear from Geometry Pointiness
    n_ao = nodes.new("ShaderNodeAmbientOcclusion")
    n_ao.samples = 16
    n_ao.inputs["Distance"].default_value = 0.35
    n_ao.inputs["Color"].default_value = base_rgba

    n_mix_dirt = nodes.new("ShaderNodeMix")
    n_mix_dirt.data_type = "RGBA"
    n_mix_dirt.inputs["A"].default_value = dirt_rgba
    links.new(n_ao.outputs["AO"], n_mix_dirt.inputs["Factor"])
    links.new(n_ao.outputs["Color"], n_mix_dirt.inputs["B"])

    n_geom = nodes.new("ShaderNodeNewGeometry")
    n_ramp = nodes.new("ShaderNodeValToRGB")
    n_ramp.color_ramp.elements[0].position = 0.51
    n_ramp.color_ramp.elements[1].position = 0.58
    links.new(n_geom.outputs["Pointiness"], n_ramp.inputs["Fac"])

    n_mix_edge = nodes.new("ShaderNodeMix")
    n_mix_edge.data_type = "RGBA"
    n_mix_edge.inputs["B"].default_value = edge_rgba
    links.new(n_ramp.outputs["Color"], n_mix_edge.inputs["Factor"])
    links.new(n_mix_dirt.outputs["Result"], n_mix_edge.inputs["A"])
    links.new(n_mix_edge.outputs["Result"], bsdf.inputs["Base Color"])
    return mat
```

---

## 16. Fast AI-Generated Heavy Static Prop Cleanup (`decimate_and_bake_static_prop`)

Neural 3D models (Tripo, Hunyuan3D, TRELLIS) frequently arrive at 200K–500K triangles. For **non-deforming static props**, use this fast silhouette-preserving decimate + Cycles Normal/AO bake path (for deforming characters, always use Section 8 QuadriFlow + rig-aware retopo instead):

```python
import bpy


def decimate_and_bake_static_prop(
    high_obj,
    target_tris: int = 8000,
    tex_size: int = 2048,
    cage_extrusion: float = 0.03,
):
    """Decimate a heavy static AI mesh to a fixed triangle budget and bake Normal + AO maps."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32

    # 1. Duplicate high-poly into low-poly target
    low_obj = high_obj.copy()
    low_obj.data = high_obj.data.copy()
    low_obj.name = f"{high_obj.name}_Low"
    bpy.context.collection.objects.link(low_obj)

    current_tris = sum(len(p.vertices) - 2 for p in low_obj.data.polygons)
    if current_tris > target_tris and current_tris > 0:
        mod = low_obj.modifiers.new(name="DecimateBudget", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = max(0.01, min(1.0, target_tris / float(current_tris)))
        bpy.ops.object.select_all(action="DESELECT")
        low_obj.select_set(True)
        bpy.context.view_layer.objects.active = low_obj
        bpy.ops.object.modifier_apply(modifier=mod.name)

    # 2. Automatic non-overlapping UV unwrap on low-poly
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")

    # 3. Create bake target images (Normal + AO) and bake Selected-to-Active
    mat = bpy.data.materials.new(name=f"MAT_{low_obj.name}")
    mat.use_nodes = True
    low_obj.data.materials.clear()
    low_obj.data.materials.append(mat)
    nodes = mat.node_tree.nodes

    baked = {}
    for bake_type, colorspace in (("NORMAL", "Non-Color"), ("AO", "Non-Color")):
        img = bpy.data.images.new(f"{low_obj.name}_{bake_type}", width=tex_size, height=tex_size)
        img.colorspace_settings.name = colorspace
        tex_node = nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nodes.active = tex_node

        bpy.ops.object.select_all(action="DESELECT")
        high_obj.select_set(True)
        low_obj.select_set(True)
        bpy.context.view_layer.objects.active = low_obj
        bpy.ops.object.bake(
            type=bake_type,
            use_selected_to_active=True,
            cage_extrusion=cage_extrusion,
            margin=8,
        )
        baked[bake_type] = img
    return low_obj, baked
```

---

## 17. Procedural Plant & Foliage Generation (Weber & Penn + `VC_Wind` + Radial Normals + LOD/UCX)

Zero-addon parametric tree, shrub, palm, bamboo, fern, and grass generation using `.agents/skills/blender-developer/scripts/procedural_foliage.py` directly inside `execute_blender_code`:

```python
import sys, json
sys.path.append("d:/DevWorkspace/SeikoClaw-Harness/.agents/skills/blender-developer/scripts")
sys.path.append("d:/DevWorkspace/SeikoClaw-Harness/scripts")

import procedural_foliage as pf
import validate_blender_asset as vba

# 1. Inspect available presets:
# ['bamboo_clump', 'broadleaf_oak', 'conifer_fir', 'forest_fern', 'meadow_grass_clump',
#  'silver_birch', 'stylized_hero_tree', 'tropical_palm', 'weeping_willow', 'woodland_shrub']
print(pf.list_species())

# 2. Generate complete game-ready hero tree (LOD0..LOD3 + trunk-only UCX + VC_Wind + radial normals)
manifest = pf.build_plant_in_blender(
    species_id="broadleaf_oak",
    seed=42,
    asset_name="SM_Tree_Oak_01",
    generate_lods=True,
    generate_collision=True,
    clear_scene=True,
    export_fbx="d:/DevWorkspace/GameProject/assets/foliage/SM_Tree_Oak_01.fbx",
    export_glb="d:/DevWorkspace/GameProject/assets/foliage/SM_Tree_Oak_01.glb",
    manifest_out="d:/DevWorkspace/GameProject/assets/foliage/SM_Tree_Oak_01.plant.json",
)

# 3. Validate with foliage=True (allows open alpha leaf cards while checking VC_Wind, UVs, grounding & budget)
report = vba.validate_active_scene(max_tris=15000, foliage=True, check_pbr_variation=True)
print(json.dumps(report, indent=2))
assert report["passed"], f"Foliage validation failed: {report}"
```

**Batch Biome Kit Generator (Multiple Seeds & Species in One Pass):**
```python
biome_kit = [
    ("broadleaf_oak", 101, "SM_Tree_Oak_A"),
    ("broadleaf_oak", 202, "SM_Tree_Oak_B"),
    ("conifer_fir", 303, "SM_Tree_Fir_A"),
    ("woodland_shrub", 404, "SM_Shrub_Woodland_A"),
    ("forest_fern", 505, "SM_Fern_Forest_A"),
    ("meadow_grass_clump", 606, "SM_Grass_Meadow_A"),
]
for species, seed, name in biome_kit:
    pf.build_plant_in_blender(
        species_id=species,
        seed=seed,
        asset_name=name,
        clear_scene=True,
        export_fbx=f"assets/foliage/{name}.fbx",
        manifest_out=f"assets/foliage/{name}.plant.json",
    )
```






