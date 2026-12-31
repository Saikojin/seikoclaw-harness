# Rigify, Runtime Foot IK & Spring Bones (Cross-Engine)

Eliminate ice-skating characters, stiff floating feet on slopes/stairs, and rigid plastic hair/capes/tails across Blender, Godot 4.7, Unity 6.3 LTS, Unreal Engine 5, and Three.js.

---

## 1. Blender Rigify Generation & Game-Safe Export (`bpy`)

For production humanoids and quadrupeds, generate a full IK/FK control rig with **Rigify** and export **only deform bones (`DEF-*`)** so control widgets never pollute the game skeleton:

```python
import bpy

# 1. Ensure Rigify addon is active and add metarig
bpy.ops.preferences.addon_enable(module="rigify")
bpy.ops.object.armature_human_metarig_add(location=(0, 0, 0))
metarig = bpy.context.active_object
metarig.name = "METARIG_Hero"

# (Align metarig bones to character mesh landmarks in Edit Mode before generating)
bpy.context.view_layer.objects.active = metarig
bpy.ops.pose.rigify_generate()
rig = bpy.data.objects.get("rig")
if rig:
    rig.name = "ARM_Hero_Rigify"

# 2. Export ONLY deform bones to glTF/GLB (strips MCH/ORG/control widgets)
bpy.ops.export_scene.gltf(
    filepath="assets/models/hero_rigged.glb",
    export_format="GLB",
    use_selection=True,
    export_def_bones=True,       # CRITICAL: keeps skeleton lean (<=65 bones)
    export_skins=True,
    export_animations=True,
    export_yup=True,
)
```

> Always attach anatomical joint limits (`apply_anatomical_joint_limits` in `bpy_recipes.md` Sec 12) and run `run_pose_stress_audit()` + `validate_blender_asset.py --rigged` before engine handoff.

---

## 2. Runtime Foot IK: Ground, Slope & Stair Adaptation

Every engine follows the exact same **4-step Foot IK contract** executed *after* animation sampling:
1. **Raycast down** from each foot's animated world position (`+0.5m` up → `-0.6m` down) against the static ground/stair layer.
2. **Drop the pelvis/hips** by `min(leftDeltaY, rightDeltaY)` (clamped to `-0.35m..0m`) so the lower leg on stairs/slopes never hyper-extends.
3. **Solve 2-bone / Full-Body IK** from hip → knee (with forward pole vector) → clamped foot hit point `+ footHeightOffset`.
4. **Align foot pitch/roll** smoothly to the hit surface normal (`slerp` over `0.08s`) and blend IK weight to `0` during airborne/swing phases (driven by an animation foot-lock curve).

### A. Godot 4.7 (`SkeletonModifier3D` / `IKModifier3D`)
```gdscript
# Attach as child of Skeleton3D (Godot 4.3+ SkeletonModifier3D runs deterministically after AnimationTree)
extends SkeletonModifier3D

@export var left_foot_bone := "DEF-foot.L"
@export var right_foot_bone := "DEF-foot.R"
@export var hips_bone := "DEF-spine"
@export var foot_height := 0.08
@export var max_pelvis_drop := 0.35

func _process_modification() -> void:
    var skel := get_skeleton()
    if not skel:
        return
    var space := skel.get_world_3d().direct_space_state
    var l_off := _probe_foot_offset(skel, space, left_foot_bone)
    var r_off := _probe_foot_offset(skel, space, right_foot_bone)
    var pelvis_drop := clampf(minf(l_off, r_off), -max_pelvis_drop, 0.0)
    var hips_idx := skel.find_bone(hips_bone)
    if hips_idx != -1:
        var pose := skel.get_bone_pose(hips_idx)
        pose.origin.y += pelvis_drop
        skel.set_bone_pose(hips_idx, pose)
    # Drive TwoBoneIK3D / SkeletonIK3D targets to (hit.position + hit.normal * foot_height)
```

### B. Unity 6.3 LTS (Animation Rigging Package — `com.unity.animation.rigging`)
Prefer **Animation Rigging** (`RigBuilder` + `TwoBoneIKConstraint`) over legacy `OnAnimatorIK` for multi-pass constraints, weapon grips, and generic rigs:
```csharp
using UnityEngine;
using UnityEngine.Animations.Rigging;

public class FootIKController : MonoBehaviour
{
    [SerializeField] private TwoBoneIKConstraint leftLegIK, rightLegIK;
    [SerializeField] private Transform leftTarget, rightTarget, hipsBone;
    [SerializeField] private LayerMask groundMask;
    [SerializeField] private float footHeight = 0.08f;

    private void LateUpdate()
    {
        float lDelta = SolveFoot(leftLegIK, leftTarget);
        float rDelta = SolveFoot(rightLegIK, rightTarget);
        float pelvisDrop = Mathf.Clamp(Mathf.Min(lDelta, rDelta), -0.35f, 0f);
        hipsBone.localPosition += new Vector3(0f, pelvisDrop, 0f);
    }

    private float SolveFoot(TwoBoneIKConstraint ik, Transform target)
    {
        Vector3 origin = ik.data.tip.position + Vector3.up * 0.5f;
        if (Physics.Raycast(origin, Vector3.down, out var hit, 1.1f, groundMask))
        {
            target.position = hit.point + Vector3.up * footHeight;
            target.rotation = Quaternion.FromToRotation(Vector3.up, hit.normal) * ik.data.tip.rotation;
            ik.weight = Mathf.MoveTowards(ik.weight, 1f, Time.deltaTime * 12f);
            return hit.point.y - ik.data.tip.position.y;
        }
        ik.weight = Mathf.MoveTowards(ik.weight, 0f, Time.deltaTime * 12f);
        return 0f;
    }
}
```

### C. Unreal Engine 5.5–5.8 (Control Rig Full-Body IK)
1. Use a **Control Rig** (`CR_Character_FootIK`) evaluated in the Animation Blueprint *after* locomotion state machines.
2. Inside the Rig Graph:
   - Run `SphereTraceByChannel` (`Start = Foot + (0,0,50)`, `End = Foot - (0,0,60)`, `Radius = 10 cm`) for `foot_l` and `foot_r`.
   - Smooth Z offsets with `AlphaInterp` (`Speed = 15.0`) to prevent stair popping.
   - Offset `pelvis` by `Min(ZOffset_L, ZOffset_R)`.
   - Feed adjusted foot effector transforms + normal-aligned rotations into a **Full Body IK (`PBIK`)** node with knee pole vectors and `Root = pelvis`.
   - Multiply effector weight by an animation curve (`FootLock_L` / `FootLock_R`) so mid-air feet don't snap prematurely.

### D. Three.js Analytical Two-Bone Foot IK
Run immediately after `mixer.update(dt)` and `root.updateMatrixWorld(true)`:
- Compute distances `a = upperLegLen`, `b = lowerLegLen`, `c = clamp(dist(hip, target), |a-b|+0.001, a+b-0.001)`.
- Solve knee bend angle via law of cosines: `cosKnee = (a*a + b*b - c*c) / (2 * a * b)` and align upper-leg plane toward the character's forward knee pole vector.

---

## 3. Spring Bones & Secondary Motion (Hair, Capes, Tails)

Never hand-animate every tail wag or cape sway when spring physics can react dynamically to acceleration, jumps, and turns.

| Engine | Recommended Built-In / Standard Solution | Key Tuning Defaults |
|---|---|---|
| **Godot 4.7** | **`SpringBoneSimulator3D`** child of `Skeleton3D` + `SpringBoneCollisionSphere3D` / `Capsule3D` attached to head/chest/thighs | `stiffness = 0.6–1.2`, `drag = 0.35–0.6`, `gravity = 0.4`, `radius = 0.04` |
| **Unreal 5.5–5.8** | **`AnimDynamics`** (lightweight linear/angular spring per bone chain) or **`RigidBody`** AnimGraph node (for full cape/ponytail collision against Physics Asset) | `LinearDamping = 0.7`, `AngularSpringConstant = 120`, `LimitBox/PlanarLimit` to block torso clipping |
| **Unity 6.3 LTS** | Damped Verlet chain in `LateUpdate` (or UniVRM `VRM10SpringBone`) with head/torso sphere colliders | `stiffness = 0.8`, `drag = 0.4`, `gravity = -9.81 * 0.25`, `maxAngleDeg = 45` |
| **Three.js** | Frame-rate-independent Verlet bone-chain updater run after `mixer.update(dt)` | See snippet below |

### Three.js / Engine-Neutral Verlet Spring-Bone Chain
```ts
import * as THREE from 'three';

export interface SpringBoneNode {
  bone: THREE.Bone;
  restLocalDir: THREE.Vector3;
  length: number;
  prevTipWorld: THREE.Vector3;
  currTipWorld: THREE.Vector3;
}

export function stepSpringChain(
  chain: SpringBoneNode[],
  dt: number,
  stiffness = 18.0,
  damping = 0.85,
  gravityY = -4.0,
): void {
  const clampedDt = Math.min(dt, 0.033);
  const parentQuat = new THREE.Quaternion();
  const rootPos = new THREE.Vector3();
  const restDirWorld = new THREE.Vector3();
  const nextTip = new THREE.Vector3();

  for (const node of chain) {
    node.bone.updateWorldMatrix(true, false);
    node.bone.getWorldPosition(rootPos);
    node.bone.parent!.getWorldQuaternion(parentQuat);

    restDirWorld.copy(node.restLocalDir).applyQuaternion(parentQuat).normalize();
    const restTip = rootPos.clone().addScaledVector(restDirWorld, node.length);

    // Verlet integration + spring pull back toward rest pose + gravity
    const vel = node.currTipWorld.clone().sub(node.prevTipWorld).multiplyScalar(damping);
    node.prevTipWorld.copy(node.currTipWorld);

    nextTip.copy(node.currTipWorld).add(vel);
    nextTip.addScaledVector(restTip.sub(node.currTipWorld), Math.min(1, stiffness * clampedDt));
    nextTip.y += gravityY * clampedDt * clampedDt;

    // Enforce rigid bone length constraint
    const dir = nextTip.sub(rootPos).normalize();
    node.currTipWorld.copy(rootPos).addScaledVector(dir, node.length);

    // Rotate bone from rest direction to solved direction
    const deltaQuat = new THREE.Quaternion().setFromUnitVectors(restDirWorld, dir);
    node.bone.quaternion.premultiply(parentQuat.clone().invert().multiply(deltaQuat).multiply(parentQuat));
  }
}
```
