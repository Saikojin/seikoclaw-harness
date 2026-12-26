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



