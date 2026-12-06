---
name: gamedev-threejs-gameplay
description: "Build playable Three.js browser games with a Vite/TypeScript starter scaffold, deterministic test hooks, seeded RNG, Rapier/cannon-es physics integration, kinesthetic game feel (hitstop, trauma shake, FOV punch), and responsive desktop/mobile touch HUD layouts."
author: Saikojin (SeikoClaw - adapted from threejs-game-skills MIT)
---

# Three.js Gameplay Systems & Starter Scaffold

Create or evolve a playable Three.js browser game loop with clear module ownership, deterministic test hooks, responsive desktop + mobile controls, and fixed-timestep physics.

## References

Load each reference only when entering that sub-task:

| File | Read it when |
| :--- | :--- |
| `references/physics-engine-selection.md` | choosing between custom arcade collision, `@dimforge/rapier3d-compat`, `cannon-es`, or Jolt; configuring fixed timesteps, CCD, or Rapier sensors |
| `references/game-feel.md` | tuning hitstop, trauma screenshake, FOV punch, anticipation/recovery, and kinesthetic impact feedback |
| `references/genre-design.md` | designing arenas, tracks, waves, encounters, or difficulty escalation curves |
| `references/ui-patterns.md` | designing genre-specific HUD clusters, overlays, pause/fail/retry flows, safe-area padding, and mobile touch controls |

## Starter Scaffold

Bootstrap a new Vite + TypeScript + Three.js game with pre-wired `InputController` (desktop + mobile touch), `Loop`, `Renderer`, `CameraRig`, `AudioSystem`, `DebugTools` (`lil-gui`), seeded RNG, `window.__THREE_GAME_TEST_HOOKS__`, `window.__THREE_GAME_DIAGNOSTICS__`, and Playwright test templates:

```bash
python <this-skill-dir>/scripts/create_threejs_game.py ./my-threejs-game
```

Pass `--force` to scaffold into a non-empty directory without deleting unrelated files.

## Core Loop & Architecture Contract

For broad builds, establish three short artifacts before expanding content:
1. **Design Brief**: Player fantasy, primary/secondary verbs, 5–30s loop, 1–5m escalation, lose/learn/restart flow, non-goals.
2. **Core Loop Contract**: `Player does [verb] to achieve [objective] while [pressure] creates risk; success gives [reward], failure causes [cost/retry].` Prove every clause in code with real input.
3. **Level / Encounter Plan**: Camera framing, first decision/threat/reward, landmarks, telegraphing, modular/parameterized pieces.

Architecture rules:
- Keep small ownership boundaries: `core`, `game`, `entities`, `systems`, `assets`, `ui`, `tests`.
- Route all gameplay randomness through the seeded RNG (`src/utils/random.ts`)—never bare `Math.random()`—so visual baselines and Playwright bot playtests stay deterministic.
- Emit typed gameplay events (`cast`, `impact`, `pickup`, `boost`, `hit`, `fail`) so `gamedev-threejs-vfx` and Web Audio stay decoupled from simulation rules.
- Keep resize handling, DPR capping (`<= 2` desktop, `1.5–2` mobile), and mobile touch intents in the initial build path when mobile is in scope.
- Expose real `window.__THREE_GAME_TEST_HOOKS__` (`seed`, `setState`, `setPausedForScreenshot`, `setReducedMotion`, `hideDebugUi`) and `window.__THREE_GAME_DIAGNOSTICS__` (`frame`, `score`, `complete`, `player`, `renderer`, `canvas`) so `scripts/inspect_web_canvas.mjs`, `scripts/check_evidence.py`, and `templates/bot-playtest.template.ts` can verify the build end-to-end.

## Related Skills

- `gamedev-threejs-scene-setup` — r186 `Timer`, `setAnimationLoop`, `WebGPURenderer` opt-in.
- `gamedev-threejs-graphics` — production materials, shaders, render budgets, and visual scorecard.
- `gamedev-threejs-vfx` — 5-beat combat/ability VFX and strict-TS `vfx-kit/`.
- `gamedev-threejs-debug` — WebGL/Three.js triage and performance profiling.
- `seikojin-qa` — real-GPU canvas inspection, evidence manifest gate, and bot playtests.
