---
name: vibe-motion
description: Deterministic CPU agentic rigging, skinning, and parametric motion generation for 3D assets (humanoid, multiped, winged, axial, mechanical), compiling JSON motion programs to BVH/GLB with QA reports.
author: OpenDCAI / 3AGameFactory-Motion (adapted for SeikoClaw)
license: Apache-2.0
triggers:
- vibe motion
- parametric motion
- procedural animation
- rig non-humanoid
- animate creature mesh
- generate bvh
- kinematic motion program
---

# Vibe Motion: Deterministic Parametric Rigging & Motion Engine

Describe a skeleton/rig and motion in compact JSON and let the deterministic kinematic solver (`sidecars/vibe-motion/vibe_motion_utils`) compile it into a **BVH**, optional skinned animated **GLB**, and diagnostic QA reports (`vibe_report.json`, `skin_report.json`) — **100% offline on CPU (Python + NumPy + SciPy)** with zero GPU or cloud API keys.

Use this skill alongside [`effigy-asset-pipeline`](../effigy-asset-pipeline/SKILL.md): Effigy excels at neural humanoid/preset meshes on GPU, while **`vibe-motion`** excels at arbitrary morphologies (humanoids, quadrupeds/multipeds, winged creatures, axial bodies, mechanical chains) and precision-timed multi-phase actions (angles, repetitions, foot plants, airborne tucks, springs).

---

## 1. Workflow (Edit Config, Never Engine Code)

1. **Inspect reference examples**:
   ```bash
   python scripts/vibe_motion.py --list-examples
   ```
   Bundled fixtures live in `sidecars/vibe-motion/examples/`:
   - `male02_landing.json` (complete humanoid)
   - `turn_jump_chop.json` (multi-phase combat combo)
   - `fox_crouch_tail_spring.json` (quadruped + inertia spring tail)
   - `horse_gallop_stop_kick.json` (quadruped locomotion + kick)
   - `synthetic_chain.json` (mechanical / axial chain)
   - `rigging_example.json` (raw mesh skeleton fitting)
   The complete parameter reference is documented in the header of `sidecars/vibe-motion/vibe_motion_utils/motion_utils/program.py`.

2. **Prepare the skeleton**:
   - Supply `skeleton` directly (`name`, `names`, `parents`, world-space `rest`), **or**
   - Pass `--mesh <model.glb>` with `skeleton: null` plus `rigging`, `rig_quality`, and `export` blocks so the executor fits a skeleton automatically (add `skinning` + `skin_quality` + `export.glb` to skin and emit an animated `.glb`).

3. **Author the JSON motion program** (three core blocks):
   - **`rhythm`**: `duration`, `fps`, `events` (named timestamps, may be `{}`), optional `time_unit` (`"fraction"` default, or `"seconds"`), `phases`, `beats`.
   - **`style`**: `turn_degrees`, `travel_ratio`, `jump_ratio`, `crouch_ratio`, `arm_reach`, `arm_clearance`. Curves may reference style parameters as `"$turn_degrees"`.
   - **`program`**: `action`, `forward`, `root` (`curves` in mean leg lengths or `ballistic`), `parts` (one operator per limb/chain), and `refine` (`iterations`, `foot_margin_ratio`, `residual_weight`, `ground_weight`, optional `body_ground`, `collision`, `smooth`).

4. **Execute via CLI (with automated biomechanical QA)**:
   ```bash
   python scripts/vibe_motion.py \
     --config path/to/motion.json \
     --out-dir artifacts/motion/hero_walk \
     --task-id hero_walk \
     --cyclic --strict-qa --trim-loop-frame
   # Add --mesh path/to/hero.glb when rigging/skinning a mesh into an animated GLB
   # Omit --cyclic / --trim-loop-frame for one-shot actions (jumps, attacks, landings)
   ```

5. **Inspect QA reports before visual preview**:
   - Open `vibe_report.json`: **`metrics.failures` MUST be empty** (with `--strict-qa`, this automatically gates `foot_sliding`, `joint_snapping`, `arm_limit_violation`, `limb_torso_clipping`, and—when `--cyclic`—`loop_discontinuity`). Check `metrics.qa_summary`, `metrics.ik_unreachable_parts`, and `warnings`.
   - **Discrete vs. Continuous Loop Frames**: `Rhythm.sample()` outputs `N + 1` frames covering `[0, duration]` inclusive. Keep the closing wrap frame for continuous glTF curves (`[0, T)`), but pass `--trim-loop-frame` (or `qa.trim_loop_frame: true`) for discrete BVH / Blender timeline / sprite-sheet playback so frame `N` does not duplicate frame `0` (eliminating the 2-frame loop hitch).
   - With a mesh, inspect `skin_report.json` and `rig_report.json`.
   - Render/preview the resulting `.glb` **from the Front and 3/4-Front at 0.25x speed** (`render_front_motion_strip()` in Blender `bpy_recipes.md` Sec 13, not just side profile) so arm-through-torso clipping and armpit/hip tearing surface immediately; iterate on the JSON config if needed.

---

## 2. Motion Operators Reference

Pick one operator per body part (`category`: `head`, `trunk`, `upper_limb`, `lower_limb`, `tail`). Timestamps accept fractions (`0.5`), event names, `phase.start` / `phase.end`, or `"1.25s"` with offsets like `"jump.end-0.1s"`.

| Goal | Operator | Key Parameters |
| :--- | :--- | :--- |
| Hold rest pose | `rest` | — |
| Turn trunk, head, or tail by angle | `rotation` | `pitch` / `twist` / `roll` curves |
| Point bone along direction or target | `aim` | Target direction / aim point |
| Swing or raise an arm | `arm_arc` | Arc trajectory, shoulder/elbow limits |
| Plant, step, or coil a 3+ joint limb | `effector` | `keys` / `plants` / `gait`, `pole`, `pole_frame` |
| Cloaks, hair, tails with inertia | `spring` | Damping / stiffness follow-through |
| Carry a prop or direct placement | `translate` | Position trajectory |

**Critical Kinematic & Biomechanical Rules (Apply Before Authoring Curves):**
- **Lock numeric gait metrics first**: Before writing locomotion curves, pin cadence (`rhythm.beats`), stride length in leg lengths (`travel_ratio`), stance duty factor, and forward torso lean (`Walk`: 105–132 SPM, 1.35–1.70 L stride, 55–62% stance, 3–9° lean; `Jog`: 155–170 SPM, 1.9–2.3 L, 38–44% stance, 10–14° lean; `Sprint`: 190–220 SPM, 2.6–3.2 L, 25–32% stance, 18–26° lean).
- **Anatomical limits on wrists & limbs**: Keep `arm_arc.limits` within human ranges (`elbow_flexion` `[0, 145]`) and add `"clamp": [-70, 70]` (pitch) / `[-20, 35]` (roll) / `[-20, 20]` (twist) on `wrist` curves so hands never twist past anatomical bounds.
- **Floor-locked stance vs. pelvis-driven swing**: Lock stance contacts with `plants` + `"plant_orient": "lock"` so `contact_foot_max_speed == 0`. During leg recovery/swing (and airborne jumps/flips), author mid-swing `keys` in `"frame": "body"` so the leg moves relative to the pelvis rather than dragging along the floor or triggering `ik_residual`.
- **Pelvis/torso counter-rotation & horizontal head stabilization**: Drive opposite `twist` curves on `pelvis`/`root` (±6–10°) vs. `trunk`/`chest` (∓8–12°), and set the `head` rotation part to `"space": "heading"` so the head automatically stays level regardless of torso pitch/roll/twist.
- **Shoulder → elbow → wrist follow-through lag**: Stagger `phase_degrees` across the arm chain (`swivel` / elbow lagging shoulder by +25–35°, `wrist` lagging by +50–70°) and maintain lateral `arm_clearance` so arms never swing like rigid logs or clip the ribcage.
- **Inverted bodies (flips/rolls)**: Set `"pole_frame": "body"` on `effector` parts so knee/elbow bend directions rotate with the body instead of locking to the root heading.

---

## 3. Troubleshooting Table (Driven by `vibe_report.json`)

| Symptom / Metric | Remediation in JSON Config |
| :--- | :--- |
| `failures` has `non_finite_motion` or `bone_length` | Verify `skeleton` hierarchy/rest coordinates and remove NaN/extreme curve values. |
| `failures` has `ik_residual` / large `ik_max_residual` | Target is unreachable: add airborne `keys` (`"frame": "body"`), reduce amplitude, widen `flexion`/`limits`, or resolve conflicts between `plants` and `root` motion. |
| High `contact_foot_max_speed` | Foot sliding during stance: tighten `plants` / `gait` contact windows. |
| Ground penetration | Raise `root.y` or enable `refine.body_ground` (requires `--mesh`). |
| Limb passes through torso | Enable `refine.collision` (requires `--mesh`) and increase `refine.iterations`. |
| Joint pops / angular spikes | Add `despike_degrees` and `sigma_frames` under `refine.smooth`. |
| Joint bends backwards | Point `pole` toward the natural bend side (`"rest"` uses bind pose) and keep `flexion` positive; use `"pole_frame": "body"` during flips/rolls. |
| Mesh part follows wrong bone / tears | Constrain via `skinning.part_bones` or `skinning.regions`; enable `"component_rigid": true` with `"component_max_fraction": 0.1` for rigid accessories. |

---

## 4. Physical Plausibility Checklist

1. **Landings & hover**: Include physical knee/hip cushioning on landing impact; give hovering bodies subtle vertical bobbing.
2. **Power strikes**: Make punches/chops explosive with trunk twist coupled to the striking limb.
3. **Flight postures**: Align diving bodies near-parallel to ground and hovering bodies upright facing forward.
4. **Recoil**: Add explicit recoil kickback/recovery on firing or heavy impacts.
5. **Long limbs / tails**: Plan smooth flow lines before authoring multi-phase spirals.
