# Walk & Locomotion Cycle Biomechanics Reference

Lock these numerical gait parameters **before** setting any keyframes (or writing `vibe-motion` JSON curves).

## 1. Numerical Gait Metrics by Action (30 fps Reference)

| Action | Cadence (steps/min) | Cycle Length (30 fps) | Stride Length (leg lengths) | Stance Duty Factor | Forward Torso Lean | Pelvis Yaw / Chest Counter-Twist | Vertical COM Bounce |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Sneak / Creep** | 75–90 SPM | 40–48 frames | 0.9–1.1 | 70–75% (long double support) | 12–18° | ±4° / ∓5° | Low (0.02–0.03 L) |
| **Relaxed Walk** | 105–115 SPM | 30–34 frames | 1.35–1.50 | 60–62% (10–12% double support) | 3–6° | ±6–8° / ∓8–10° | 0.04–0.05 L |
| **Brisk Walk** | 120–132 SPM | 26–30 frames | 1.55–1.70 | 55–58% | 6–9° | ±8–10° / ∓10–12° | 0.05–0.06 L |
| **Jog** | 155–170 SPM | 20–24 frames | 1.9–2.3 | 38–44% (flight phase begins) | 10–14° | ±10–12° / ∓12–15° | 0.08–0.10 L |
| **Sprint** | 190–220 SPM | 16–18 frames | 2.6–3.2 | 25–32% (long flight) | 18–26° | ±12–15° / ∓15–18° | 0.07–0.09 L |

*(Stride length = 2 steps, full L+R cycle. `L` = hip-to-ankle leg length.)*

---

## 2. Phase Architecture: Stance IK vs. Pelvis-Driven FK

| Phase | Control Mode | Mechanical Goal |
| :--- | :--- | :--- |
| **Stance (Heel Strike → Flat → Push-off)** | **World-Locked IK** (`IK influence = 1.0`) | Pin foot world position + floor height so `contact_foot_max_speed == 0` (zero foot sliding). |
| **Swing / Recovery (Toe-off → Passing → Reach)** | **Pelvis-Driven FK** (or body-frame swing arc) | Let thigh/knee inertia lead naturally from hip rotation rather than linearly dragging a foot IK target across the floor. |

---

## 3. Secondary Mechanics (Anti-Robotic Rules)

1. **Pelvis / Torso Counter-Rotation**: When the left leg steps forward, pelvis yaws slightly right (+6–8° toward trailing hip) while upper torso/shoulders counter-twist left (−8–10°). Add 2–4° lateral pelvic drop toward the swinging leg during Passing.
2. **Horizontal Head Stabilization**: Counter-rotate neck/head against spine pitch, roll, and yaw (in `vibe-motion`, set `head` part `"space": "heading"`; in Blender, damp-track or counter-key in world space) so eyes remain level and forward.
3. **Arm Chain Phase Lag (Follow-Through)**:
   - **Shoulder** swings opposite to same-side leg (`0°` phase reference).
   - **Elbow** flexion/extension lags shoulder by **+25–35° (~2 frames @ 30fps)**.
   - **Wrist** lags elbow by another **+25–35° (~2 frames @ 30fps; +50–70° total behind shoulder)**.
   - Maintain lateral elbow clearance (`arm_clearance` / abduction ≥ 8–12°) so hands never clip the ribcage or hips from the front view.

---

## 4. Key Poses (24-Frame Brisk Cycle @ 30 fps)

- **Contact (Frame 1 / 13)**: Heel strike on lead foot (IK locked), trailing toe push-off, hips near neutral height, opposite arm forward, max pelvis/chest counter-twist.
- **Down / Recoil (Frame 4 / 16)**: Lead knee absorbs weight (15–20° flex), hips at lowest Y, trailing foot lifts into pelvis-driven FK recovery, arm swing reaches max excursion (lagged wrist peaks 2 frames later).
- **Passing (Frame 7 / 19)**: Stance leg straightens under COM, recovery knee leads forward/upward, hips rising + slight lateral pelvic drop on swing side, arms pass near torso with verified lateral clearance.
- **Up / High Point (Frame 10 / 22)**: Stance ankle plantarflexes for push-off, hips at highest Y, recovery shin extends forward preparing heel strike.

---

## 5. Loop Playback Range Pitfall (Critical)

- Author Bezier tangents using **Frames `1..25`** where Frame `25` mirrors Frame `1`.
- Set **playback / discrete export range to `1..24`** (`scene.frame_end = last_key - 1`).
- Never leave Frame `25` inside the playback range—playing Frame `25` followed by Frame `1` duplicates the exact same pose for 2 consecutive frames and creates a visible stutter every cycle.
- **Visual Verification**: Always inspect the loop from the **Front and 3/4-Front at 0.25x speed** (`render_front_motion_strip()` in `bpy_recipes.md` Sec 13), not only from the side profile, to catch arm-through-torso clipping.
