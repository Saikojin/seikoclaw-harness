---
name: bld-rigging
description: Production rigging in Blender with armatures, IK/FK, constraints, weight painting, mechanical rigs, facial rigs, and drivers. Use before animation on deforming assets via MCP.
license: MIT
metadata:
  author: https://github.com/arjun988
  version: "1.0.0"
  domain: blender
  role: specialist
  triggers: rig, rigging, armature, bone, IK, FK, weight paint, constraint, facial rig, driver
  related-skills: animation, character-artist, blender-modeler
---

# Rigging

Functional rigs supporting intended motion. Clean deformation. Engine-compatible bone hierarchies.

## When to Use

- Character/creature deformation rigs
- Mechanical constraint rigs
- Facial expression rigs
- Prop rigs (doors, vehicles, weapons)
- Before any animation work

## Workflow

```
Skeleton Design → Bone Placement → Hierarchy → Constraints/IK
    → Weight Painting → Deformation Test → Export Prep
```

## Armature Naming

Prefix: `ARM_[AssetName]`
Bones: `[side]_[region]_[name]` — e.g., `L_arm_upper`, `spine_01`, `jaw`

## Bone Hierarchy

```
ARM_Character
├── root
├── spine_01 → spine_02 → spine_03
│   ├── L_clavicle → L_arm_upper → L_arm_lower → L_hand
│   └── R_clavicle → R_arm_upper → R_arm_lower → R_hand
├── L_leg_upper → L_leg_lower → L_foot → L_toe
└── R_leg_upper → R_leg_lower → R_foot → R_toe
```

## IK vs FK

| Use IK | Use FK |
|--------|--------|
| Legs **during ground contact / stance** (floor-locked) | Legs **during swing / recovery** (pelvis-driven inertia) |
| Arms (targeted hand placement / weapon grip) | Spine (flexible arc & counter-rotation) |
| Feet planting | Shoulder → elbow → wrist follow-through overlap |
| Mechanical reach | Finger detail & whip/tail motion |

Standard: **Switchable IK/FK legs** (IK `influence = 1.0` during stance contact, blending to pelvis-driven FK during leg recovery so feet lock to the floor without stiff mechanical swing arcs), FK spine, and switchable IK/FK arms.

## Anatomical Joint Limits (Mandatory Before Animation)

Always attach `LIMIT_ROTATION` (`owner_space='LOCAL'`, `use_transform_limit=True`) via `apply_anatomical_joint_limits(arm_obj)` (`bpy_recipes.md` Sec 12) before handing a rig to animation. Unconstrained wrists, elbows, and knees are the #1 cause of twisted hands and backward joint pops in AI-generated motion.

## Constraints

| Constraint | Use |
|------------|-----|
| IK | Limb positioning |
| Copy Rotation | Mechanical sync |
| Limit Rotation | Joint ranges |
| Stretch To | Tentacles, pistons |
| Child Of | Weapon attach/detach |
| Shrinkwrap | Ground contact (use carefully) |

## Weight Painting

```
1. Automatic weights as starting point only
2. Clean weights: normalize per vertex (max 4 influences)
3. Smooth problematic areas (shoulders, hips)
4. Test extreme poses: T-pose, arms up, crouch, jaw open
5. Gradient weights at joints — no hard 1.0/0.0 at bend center
```

## Mechanical Rigs

- Empty objects as control handles
- Constraints instead of weight painting
- Hinge limits match real joint ranges
- Parent hierarchy mirrors mechanical assembly

## Facial Rigs

| Approach | Use Case |
|----------|----------|
| Bone-based | Game characters |
| Shape keys | Cinematics, dialog |
| Hybrid | Hero game characters |

Minimum game facial: jaw open, blink L/R, brow up/down.

## Drivers

- Gear rotation sync
- Auto eyelid blink
- Weapon reload mechanism
- Procedural antenna/wire motion

## MCP Integration & Automated Pose-Stress Verification Loop

Never stop at `ARMATURE_AUTO`. Agents can systematically inspect hundreds of seams and bend points across poses in `bpy` and fix weight defects before animation handoff (see `bpy_recipes.md` Sections 9–10):

1. Create armature (`ARM_<Asset>`) and bind mesh with automatic weights via MCP.
2. Run `clean_skin_weights(mesh_obj, max_influences=4)` to enforce real-time GPU skinning limits (`<=4` influences/vertex, normalized to `1.0`, dead weights cleaned).
3. Run deterministic rigged validation: `validate_blender_asset.validate_active_scene(rigged=True)` — must confirm 0 unskinned vertices, `<=4` influences/vertex, normalized weights, `>=85%` quads, and 0 n-gons.
4. Attach real human joint angle bounds via `apply_anatomical_joint_limits(arm_obj)` (`bpy_recipes.md` Sec 12) so wrists, elbows, knees, and spine cannot twist past anatomical limits during keyframing.
5. Execute `run_pose_stress_audit(mesh_obj, arm_obj)` across the full pose battery (arms overhead, elbows/knees 110°, deep crouch, torso/neck twist, jaw/fingers/tail). Inspect `stretch_hotspots_by_bone`, `pinch_hotspots_by_bone`, and `collapsed_faces`, smooth/rebalance offending vertex groups, and re-run until `passed == True`.
6. Render a 6-panel rigged verification sheet (`render_6panel_character_sheet()` with rig controls visible, face/hand close-ups, and 3 posed action stances) before certifying export.
7. Export armature + skinned mesh via `export-pipeline` and verify with `python scripts/validate_blender_asset.py <file>.glb --rigged`.

## Deformation Test Poses

- T-pose / A-pose (bind pose)
- Arms fully raised
- Deep crouch
- Neck rotation extremes
- Jaw wide open (characters)

## Constraints

### MUST DO
- Rig after retopology complete
- Name bones consistently
- Limit bone influences to 4 per vertex (game engines)
- Test deformation at extremes before animation
- Document control scheme for animators

### MUST NOT DO
- Auto weights without cleanup (hero assets)
- Scale bones in bind pose
- Rig before topology validated
- Skip IK pole targets on limbs
- Mix multiple root bones without documentation

## Reference Guide

| Topic | Reference | Load When |
|-------|-----------|-----------|
| Humanoid rig | `references/humanoid-rig.md` | Characters |
| Mechanical rig | `references/mechanical-rig.md` | Props, vehicles |
| Rigify, Foot IK & Spring Bones | `references/runtime-ik-and-spring-bones.md` | Rigify `bpy` generation (`DEF-*` export), ground/slope/stair Foot IK (Godot/Unity/Unreal/Three.js), and Verlet/Spring secondary motion for hair, capes, and tails |
