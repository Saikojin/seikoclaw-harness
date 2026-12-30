---
name: bld-animation
description: Game-ready animation in Blender including walk/run/idle cycles, combat, mechanical animation, camera animation, constraints, Graph Editor, and NLA workflows via MCP.
license: MIT
metadata:
  author: https://github.com/arjun988
  version: "1.0.0"
  domain: blender
  role: specialist
  triggers: animation, animate, walk cycle, run cycle, idle, combat, NLA, graph editor, keyframe
  related-skills: rigging, blender-modeler, export-pipeline
---

# Animation

Game-ready motion with clean keyframes. Readable silhouettes in motion. Engine-compatible export.

## When to Use

- Character locomotion (walk, run, idle)
- Combat animations
- Mechanical/prop animation
- Camera animation
- Object animation with constraints

## Workflow (Biomechanics-First Pipeline)

```
Locomotion Biomechanics Brief & Numeric Metrics → Anatomical Joint Limits
    → Stance-IK / Swing-FK Setup → Blocking → Counter-Rotation & Arm Phase Lag
    → Splining → Automated Motion QA (audit_animation_clip)
    → Front-View 0.25x Clipping Review → NLA Strip → Export
```

**Never jump straight into placing keyframes from a vague prompt** ("make it walk naturally"). Before setting frame 1, execute the **7 Biomechanical Settings**:
1. **Research & state locomotion biomechanics first** (double-support ratio, vertical COM arc, heel-strike to toe-off roll).
2. **Pin numerical gait metrics** from `references/walk-cycle.md` (cadence, stride length in leg lengths, stance duty %, forward torso lean °).
3. **Apply anatomical rotation limits** via `apply_anatomical_joint_limits(arm_obj)` (`bpy_recipes.md` Sec 12) so wrists cannot twist grotesquely and elbows/knees cannot hyper-extend.
4. **Split leg phases: Stance = Floor-Locked IK, Recovery/Swing = Pelvis-Driven FK** (keyframe IK influence `1.0` during ground contact so feet never slide; blend to pelvis-driven FK during forward leg recovery for natural hip-led inertia).
5. **Add pelvis-torso counter-rotation + horizontal head stabilization** (pelvis and chest twist in opposite directions around vertical axis; counter-rotate neck/head in heading space so gaze stays level).
6. **Cascade arm phase lag (Shoulder → Elbow → Wrist)** (elbow lags shoulder by ~2 frames / 25–35°, wrist lags elbow by ~2 frames / 25–35° to eliminate "log arms").
7. **Run automated QA until clean**: execute `audit_animation_clip(arm_obj, cyclic=True)` (`bpy_recipes.md` Sec 13) to certify 0 foot sliding, 0 joint snapping, and seamless loop continuity.

## Locomotion Cycles

| Cycle | Key Poses | Frames (30fps) |
|-------|-----------|----------------|
| Walk | Contact, Down, Pass, Up × 2 | 24–32 |
| Run | Contact, Drive, Flight, Recovery | 16–24 |
| Idle | Breathe, weight shift, blink | 60–120 loop |

Naming: `AN_[Char]_[Action]_[Variant]`

## Animation Principles (Applied)

1. **Timing** — Weight through spacing
2. **Arcs** — Natural limb paths
3. **Overlap** — Secondary motion offset
4. **Anticipation** — Wind-up before action
5. **Exaggeration** — Style-dependent (see style skills)

## Mechanical Animation

- Use constraints over bone deformation
- Hinge: Limit Rotation constraint
- Pistons: Stretch-to or Copy Location
- Gears: Driver for synchronized rotation
- Doors: Empty pivot + rotation keyframes

## Graph Editor & Loop Range Workflow

```
1. Block stepped keys (Constant interpolation)
2. Splining: Bezier with auto handles
3. Ease: Weighted handles for acceleration
4. Cycle authoring: Copy frame_start pose to frame_N (e.g. frame 1 -> frame 25 for a 24-frame walk)
   ONLY to compute clean Bezier tangents, then set playback/export `scene.frame_end = frame_N - 1`
   (e.g. 1..24) so the closing frame ends on the pose JUST BEFORE frame 1 — NEVER include identical
   first and last frames in the playback range (causes a 2-frame duplicate hitch every loop).
5. Clean: Remove redundant keys
```

## NLA for Game Export

```
1. Action created and named per convention
2. Push down to NLA strip
3. Strip set to Repeat for cycles
4. Single strip active for export
5. Scale: 1.0; no NLA time remapping unless intentional
```

## Camera Animation

- Smooth Bezier interpolation always
- Avoid sudden direction changes
- Match focal length to subject scale
- Camera shake: noise modifier on location (subtle)

## MCP Integration

1. Insert keyframes via MCP if supported
2. Query action names and frame ranges
3. Validate bone/object animation data exists pre-export
4. Set frame range via MCP
5. Export animation with rig via export-pipeline

## Game-Ready Requirements

- [ ] Pre-keyframe gait metrics locked (cadence, stride length, torso lean)
- [ ] Anatomical `LIMIT_ROTATION` constraints active on wrists, elbows, knees, neck, spine
- [ ] Root motion decision documented (in-place vs root motion)
- [ ] Loop playback range ends 1 frame before duplicate wrap pose (`frame_end = last_key - 1`)
- [ ] `audit_animation_clip(arm_obj, cyclic=True)` passes (0 foot slide, 0 joint snap, 0 duplicate end frame)
- [ ] Front + 3/4-front slow-mo (`0.25x` / `render_front_motion_strip()`) reviewed — zero arm-through-torso clipping
- [ ] No bone scale keyframes (engine issues)
- [ ] Animation length matches engine state machine
- [ ] Facial animation on separate action layer if needed
- [ ] Frame rate: 30fps default (confirm project spec)

## Constraints

### MUST DO
- Define locomotion biomechanics and numerical gait metrics before keyframing
- Apply real anatomical joint rotation limits before animating
- Separate stance contact (floor-locked IK) from swing recovery (pelvis-driven FK)
- Include pelvis/torso counter-rotation, horizontal head stabilization, and shoulder→elbow→wrist time offset
- End discrete loop playback range 1 frame before the copied wrap pose (`frame_end = last_key - 1`)
- Inspect animated previews from **Front and 3/4-Front at 0.25x speed** (`render_front_motion_strip`), not just side profile
- Run `audit_animation_clip()` and iterate until foot sliding, joint snapping, and loop continuity pass
- Name actions `AN_` prefix

### MUST NOT DO
- Keyframe locomotion from vague prompts without locked numerical metrics and joint limits
- Include identical first and last poses in the discrete playback range (causes a hard 2-frame stutter)
- Certify a walk/run cycle from side-profile views alone (hides arm-through-torso clipping)
- Linear interpolation on organic motion
- Scale keyframes on rig bones
- Over-animate idle (subtle is better)
- Export without action assigned to NLA
- Skip root motion documentation

## Reference Guide

| Topic | Reference | Load When |
|-------|-----------|-----------|
| Walk cycle breakdown | `references/walk-cycle.md` | Locomotion |
| Combat timing | `references/combat-animation.md` | Action games |
