---
name: game-forge
description: Autonomous framework for end-to-end game creation. Orchestrates design critique, GDD authoring, micro-slicing, HTML5 prototyping, asset generation, Visual Bar parity loops, and engine builds.
author: Saikojin (SeikoClaw - Game Forge)
---

# Game Forge: Master Autonomous Game Creation Framework

The **Game Forge** framework is an end-to-end game creation orchestrator. It unifies modular game design, prototyping, asset generation, developer tooling, visual parity critic loops, and execution skills into an automated, sequential pipeline with strict Human-in-the-Loop (HITL) checkpoints and Stage-Gated Visual Parity validation.

Integrated with **[`game-router`](../game-router/SKILL.md)** and the 78-skill gamedev catalog (`gamedev-*`), Game Forge automatically discovers the project engine, binds genre mechanics, and coordinates specialized tools without manual intervention.

```
[Pitch / Idea] ──► (Stage A: Auto-Route, Brief & Locked Refs) ──► (Stage B: 30s Foundation Prototype)
                                    │                                              │
                                    ▼                                              ▼
                          [HITL Gate 1: GDD Review]                      [Gate B: Playable Loop Check]
                                                                                   │
                                                                                   ▼
[Shipped Game] ◄── (Stage E: Engine Build & Ship) ◄── (Stage D: SxS Visual Bar) ◄── (Stage C: Assets & Workbenches)
                                                             │
                                                             ▼
                                                    [Gate D*: Stuck Diagnoser]
```

---

## 1. Project Manifest & State Tracking

Game Forge maintains a single canonical manifest at `docs/design/game_manifest.json` (or `.scratch/<project>/game_manifest.json`):

```json
{
  "project_name": "GameTitle",
  "current_stage": "STAGE_A_BRIEF_AND_REFS",
  "active_hypothesis": "Parrying telegraphed attacks creates high-risk tension in 30s encounters",
  "core_verbs": ["move", "parry", "strike"],
  "target_engine": "godot",
  "bound_skills": [
    "game-router",
    "gamedev-godot-2d-movement",
    "gamedev-platformer",
    "gamedev-game-feel",
    "gamedev-save-systems"
  ],
  "artifacts": {
    "brief": "docs/design/BRIEF.md",
    "gdd": "docs/design/GDD.md",
    "refs_locked": "refs-locked/SOURCES.md",
    "visual_bar": "art/BAR.md",
    "vertical_slice": "docs/design/VERTICAL_SLICE_SPEC.md",
    "prototype_html": "prototypes/prototype.html",
    "balance_json": "docs/design/balance.json",
    "balance_simulator": "docs/design/balance_simulator.html",
    "tooling_architecture": "docs/design/GAME_TOOLING_ARCHITECTURE.md",
    "rounds_log": "captures/rounds.log",
    "task_list": "task.md"
  },
  "stage_history": []
}
```

---

## 1.5 Scope Proportionality & Phase-Gated Loading

Scale ceremony to the user's request—never force a full 5-stage pipeline onto a narrow fix:
- **Full Game / Broad Upgrade ("build a game", "premium", "AAA", "release-ready")**: Run Stage A–E sequentially, loading specialist skills and their `references/` only when entering each phase (never dump every reference upfront). Track continuity, active constraints, completed assets, and pending local/cloud job IDs in `artifacts/game-progress.md`.
- **Small Arcade / Quick Slice**: Prove the playable loop cleanly with core mechanics and real-input verification without over-scoping unnecessary meta-systems or asset quotas.
- **Narrow Edit (e.g., "fix HUD spacing", "upgrade explosion VFX", "debug black canvas")**: Load only the affected specialist skill(s) and run targeted verification on the changed viewport/state—preserve unrelated systems and completed assets.

---

## 2. The 5-Stage Autonomous Pipeline

### Stage A: Brief, Locked References & Deep Plan (Autonomous $\rightarrow$ HITL Gate 1)
1. **Intake Pitch & One-Call Skill Binding**: 
   - Execute **[`game-router`](../game-router/SKILL.md)** to fingerprint the project engine and bind the corresponding genre template (`gamedev-platformer`, `gamedev-roguelike`, `gamedev-card-game`, etc.) and discipline playbooks (`gamedev-game-feel`, `gamedev-save-systems`, `gamedev-game-ai`).
   - Store bound skills into `docs/design/game_manifest.json`.
2. **Execute `game-design-critic` & `gameplay-atlas` (Phase 1: Mechanics)**:
   - Query [`gameplay-atlas`](../gameplay-atlas/SKILL.md) (`python scripts/gameplay_atlas.py search "<verbs>" --json`) to discover 4-stage loops, player dilemmas, and shipped reference game cases.
   - Run Socratic inquiry utilizing the genre-specific stress-test matrix from [`game-design-critic`](../game-design-critic/SKILL.md).
   - Evaluate the **10-second loop** (moment-to-moment verb satisfaction).
   - Evaluate the **30-second loop** (encounter tactics and risk/reward).
   - Evaluate the **5-minute loop** (session hook & reward).
   - Check for degenerate strategies (spamming 1 move, corner camping).
3. **Execute `genre-competitor-analysis` & Lock References**:
   - Identify 3–5 shipped reference games in the target genre/visual tier.
   - Save high-res screenshots to `refs-locked/` with provenance documented in `refs-locked/SOURCES.md`.
   - Author `art/BAR.md` defining the non-negotiable **Visual Bar** (Silhouette, Value Hierarchy, Palette Harmony, Resolution Density, Motion Polish).
4. **Execute `gdd-generator`, `json-canvas` & Author Foundations Matrix**:
   - Compile findings into `docs/design/GDD.md`, `docs/design/BRIEF.md`, and generate visual verb loops/quest trees into `docs/design/quest_graph.canvas`.
   - Read [`GAME_FOUNDATIONS_BASELINE.md`](GAME_FOUNDATIONS_BASELINE.md) and construct the **16-Pillar Foundations Baseline Matrix** with proposed defaults tailored to the target genre and explicit user override options.
5. **HITL Gate 1 Checkpoint (Interactive Proposal & Foundations Callout)**:
   - Present GDD summary, locked refs, Visual Bar (`art/BAR.md`), and the **Proposed Foundations Baseline Matrix**.
   - Explicitly prompt the user with the Foundations Callout: *"Review the proposed 16 baseline options. If your design requires modifications (e.g. permadeath instead of restart, timer instead of HP, or mouse-only controls), call out your overrides now before prototyping begins!"*
   - Record approved baseline parameters into `docs/design/game_manifest.json` under `foundations_config`.

---

### Stage B: Scope Carving & Playable Foundation (Autonomous $\rightarrow$ Gate B)
*Triggered immediately upon GDD approval.*

1. **Execute `scope-surgeon` & `gameplay-atlas` Prototyping Grounding**:
   - Query `python scripts/gameplay_atlas.py prototype-recipe <mechanic-id>` to ingest the micro-slice `firstStep` into the slice objective, `pitfall` into non-goals, and `test` directly into the playable verification checklist.
   - Strip non-essential meta-systems; isolate 1 arena, 1–2 verbs, and 1 enemy into `docs/design/VERTICAL_SLICE_SPEC.md`.
2. **Execute `game-prototype-builder` & Rapid Greybox Protocols**:
   - Apply [`gamedev-prototype-fast`](../../skill-packs/gamedev/gamedev-prototype-fast/SKILL.md), [`gamedev-physics-tuning`](../../skill-packs/gamedev/gamedev-physics-tuning/SKILL.md), and [`gamedev-input-systems`](../../skill-packs/gamedev/gamedev-input-systems/SKILL.md).
   - Build a self-contained, zero-dependency `prototypes/prototype.html` (HTML5 Canvas + Web Audio synth).
   - Use clean geometric placeholders with a **Whitebox Semantic-Color Legend** (distinct functional colors + non-color cues; separate functional tint, faction ring, and status outline; never leak hidden state) to focus purely on core loop feel.
   - Embed an on-screen Debug HUD and **Live Parameter Tuning Sliders** (e.g. `Speed`, `Cooldown`, `ParryWindow`).
   - *3D Prototyping Option*: For 3D titles, trigger `blender-developer` to generate blockout arenas, collision geometry, and export `.glb` to `prototypes/assets/`. Must pass `[GATE: BLENDER_VALIDATION]` (0 non-manifold edges, applied scale, min Z=0).
3. **Execute `game-systems-modeler` & `obsidian-bases`**:
   - Seed baseline variables with atlas parameters (`python scripts/gameplay_atlas.py get <mechanic-id> --json`).
   - Write `docs/design/balance.json` (canonical baseline curves), `docs/design/balance_simulator.html`, and dynamic property database `docs/design/balance.base`.
4. **Gate B (Loop Validation)**:
   - Critic verifies mechanics loop with strict verdict: `"B-PASS (loop only, NOT A VISUAL WIN)"`.
   - Prompt user for playtest feel feedback.

---

### Stage C: Staged Art Pipeline & Authoring Workbenches (Autonomous $\rightarrow$ HITL Gate 3)
*Triggered upon loop sign-off.*

1. **Execute `playtest-feedback-loop`**: Map qualitative feedback into parameter changes.
2. **Enforce Local-First & Gemini-First Asset Routing & Recovery**:
   - Follow [`references/asset-recovery-and-routing.md`](../../../references/asset-recovery-and-routing.md) as the default asset sourcing and job-recovery policy:
     - **Zero-Extra-Key Default**: Use local **`llmworkbench`** (`expand_game_prompt_local`) for prompt contracts, **Gemini** (`image-generator`) for 2D concepts/textures/skies/UI art, local **Effigy GPU Foundry** (`effigy-asset-pipeline`) / **Blender MCP** / **Poly Haven CC0** for 3D models & rigs, and procedural **Web Audio** (+ optional Sorceress MCP) for SFX/music.
     - **Optional Cloud Connectors**: Run `python scripts/probe_asset_credentials.py --check-local` before assuming any local service or optional key (`GEMINI_API_KEY`, `TRIPO_API_KEY`, `ELEVENLABS_API_KEY`) is missing. Classify failures before falling back; never silently downgrade hero art on a single transient error, and inspect outputs between stages (`concept → model → rig → anim`).
2.5. **Optional Studio Fan-Out (Parallel Specialist Lanes for Broad Builds)**:
   - For full-game or multi-discipline Stage C builds, avoid running every asset category serially in one agent context. Split production across **4 partitioned specialist subagents** (recorded in [`seikoclaw-operating-map`](../seikoclaw-operating-map/SKILL.md) so zero files collide):
     - **Characters Lane** (`assets/characters/`): Hero/enemy concepts, Effigy/Blender sculpt-retopo-bake, Rigify/Foot IK/Spring Bones, animations.
     - **Environments Lane** (`assets/environments/`): Procedural Blender SDF/Geometry Nodes, modular tiles, terrain, lighting/HDRIs.
     - **Props Lane** (`assets/props/`): Rigid assemblies, static prop decimate+bake (`bpy_recipes.md` Sec 16), weathered PBR materials, destructible pieces.
     - **Audio Lane** (`assets/audio/`): Multi-take SFX variations, `scripts/prep_audio_assets.py` (`ffmpeg` trim/LUFS/mono), spatial reverb/occlusion maps.
   - The **Main Coordinator** owns `docs/design/game_manifest.json`, `C5` Asset Ledger validation (`validate_blender_asset.py --check-pbr-variation`, `optimize_gltf_assets.py --budget-mb`), and scene integration.
3. **Execute Staged Art Pipeline (C0..C5)**:
   - `C0 - Palettes & Shading`: Generate color ramps and lighting models using [`gamedev-shader-programming`](../../skill-packs/gamedev/gamedev-shader-programming/SKILL.md).
   - `C1 - Environment & Terrain`: Modular tilesets / backdrops into `assets/`. For 3D or isometric environments, use `blender-developer` to query [`polyhaven-assets`](../polyhaven-assets/SKILL.md) for CC0 textures/HDRIs or generate procedural blockouts and props (protected by `[GATE: BLENDER_VALIDATION]`).
      - *Parametric Top-Down Architecture Foundry (CPU-Ready, Zero-GPU)*: For 2D top-down, isometric, and HD-2D environments (villages, castles, pagodas, steampunk factories, dungeons), invoke [`topdown-pixel-architecture`](../topdown-pixel-architecture/SKILL.md) (`scripts/topdown_architecture.py`). Generates 1/2/4/8-direction building sprites and Godot `.tscn` prefabs with ground collision and roof occlusion in 0.3s.
   - `C2 - Hero & Enemy Sprites/Models`: Route 3D assets by topology (`composed` → procedural spec/Blender, `nested` → hybrid host + attachments, `surface` → Effigy/neural 3D per `references/asset-recovery-and-routing.md`) via [`gamedev-create-game-assets`](../../skill-packs/gamedev/gamedev-create-game-assets/SKILL.md).
      - *Local Neural Foundry Option (GPU-Ready)*: For workstation hosts with NVIDIA GPUs, execute [`effigy-asset-pipeline`](../effigy-asset-pipeline/SKILL.md) paired with `llmworkbench` prompt expansion (`expand_game_prompt_local` mode `3d_character_rigging`). Effigy synthesizes textured 3D meshes (TRELLIS.2 / Pixal3D), heals topology, bakes PBR maps, auto-fits 52-joint or creature skeletons, applies skinning, and retargets CC0 or Kimodo motion clips. For 2D titles, Effigy projects animated 3D meshes into pixel-art sprite sheets (`sprites` ➔ `pixelize` ➔ Godot `SpriteFrames` / Unreal `Paper2D`).
      - *Deterministic CPU Rigging & Motion (Any Morphology)*: Invoke [`vibe-motion`](../vibe-motion/SKILL.md) (`scripts/vibe_motion.py`) for quadrupeds, winged creatures, mechanical chains, or precision-timed multi-phase actions requiring BVH/animated GLB + `vibe_report.json` verification with zero GPU.
     - *For 3D Games*: Generate a `/refboard` multi-angle turnaround sheet (`asset-generator`) first for hero characters/creatures. Use `blender-developer` enforcing the **Two-Avenue Modeling Gate** (hard-surface/composed primitives vs. organic **High-Poly Sculpt → Rig-Aware Retopo + Bake → Pose-Stress Rigging** via `bpy_recipes.md` Sec 8–10), Poly Pizza/BlendSwap imports, and `.glb` exports. Every imported/generated mesh must pass **5-View Axis-Labelled Orientation Review** (`forward_axis`, `scale_hint_metres`, `verified_by: "agent_vision"` in `assets/metadata/<asset>.json`) and `[GATE: BLENDER_VALIDATION]` (winding, chirality, and `--rigged` quad/weight checks + `run_pose_stress_audit()` for skinned characters).
      - *For 2D Games*: Use `blender-developer` to render 8-directional isometric sprite sheets from 3D models at locked pixel resolutions and palette specs, or [`asset-generator`](../asset-generator/SKILL.md) for 2D paperdoll layers.
   - `C3 - VFX, Cutscenes & Particles`: Impact sparks, hit trails, screen shake shaders via [`gamedev-game-feel`](../../skill-packs/gamedev/gamedev-game-feel/SKILL.md) and [`gamedev-camera-systems`](../../skill-packs/gamedev/gamedev-camera-systems/SKILL.md) (`camera-view.schema.json`). For opening/cutscene/ultimate/promo CG clips, generate validated directing envelopes via [`game-cg-director`](../game-cg-director/SKILL.md).
   - `C4 - Audio & UI HUD`: Procedural SFX, theme music, tactile HUD styling via [`gamedev-audio-design`](../../skill-packs/gamedev/gamedev-audio-design/SKILL.md) and [`gamedev-game-ui-ux`](../../skill-packs/gamedev/gamedev-game-ui-ux/SKILL.md).
   - `C5 - Asset Ledger`: Verify all assets match `art/BAR.md` resolution and palette specs, tracking deliverables in `docs/design/assets.base`. No asset may be entered without certified validation report.
3. **Execute `game-developer` (Tooling Architecture)**:
   - Build schema validators (`validate_data.py`) and browser workbenches (e.g. `tools/map_painter.html`, `tools/sound_workbench.html`).
   - *For TTRPG & Tactical Titles*: Execute `obsidian-atlas-vtt` to author `.atlasmap` test scenes, emit `.atlas-collection.zip` bundles, or ingest `.uvtt` maps for instant in-vault playtesting.
4. **HITL Gate 3 Checkpoint**: Verify authoring workbenches and asset ledger.

---

### Stage D: Side-by-Side (SxS) Visual Bar Parity Loop (Autonomous $\rightarrow$ Critic WIN)
*Triggered upon asset delivery.*

1. **The Parity Cycle (`Capture -> Critic -> Punch List -> Builder -> Re-capture`)**:
   - **Capture**: Automated headless browser / screen capture generates in-game stills (`captures/R<n>_frame.png`).
      - *For 3D in Blender / Effigy*: invoke `look(mode="angles")` or Effigy's `look()` tool for props/scenes, and `render_6panel_character_sheet()` (`bpy_recipes.md` Sec 10: 3 full-body views + 3 face/hand/joint close-ups) across Sculpt, Bake Parity, and Pose-Stress Rig gates for hero characters. Use `scripts/fetch_asset_references.py` to acquire web ground-truth reference images matching the asset description.
     - *For Obsidian / Atlas VTT*: invoke `obsidian dev:screenshot path=captures/R<n>_frame.png` for automated headless capture of the active vault canvas.
   - **SxS Composite**: Pair capture side-by-side with matched reference using `scripts/fetch_asset_references.py composite`.
   - **Execute `game-design-critic` (Phase 2: Visual Parity)**: Run critique against `art/BAR.md`.
     - *If FAIL*: Generate structured defect punch items (`[Still | Matched Ref | Region | Observed Defect | Ref Target | Done-When | BPY Fix]`).
     - *Builder Round*: Implement targeted visual fixes for punch items using in-scene BPY recipes.
     - *Re-capture & Re-score*: Log delta in `captures/rounds.log`.
2. **Stuck-Loop Diagnoser ($D^*$ Protocol)**:
   - Track bounded revision stop reasons (`repeating`, `oscillating`, `no_progress`). If 3 consecutive rounds fail the hard gate or hit a stop reason without visual convergence, pause Builder punches immediately.
   - Spin up a Diagnoser subagent to inspect render traces, shader code, and draw order before resuming.
3. **Post-WIN Harsh Visual Read ($D^{**}$ Gate)**:
   - After Critic returns `WIN`, Orchestrator independently reviews full-res stills and SxS composites.
   - If visual cohesion, proportions, or perspective fail, void the WIN and continue iteration.

---

### Stage E: Autonomous Engine Build, Verification & Handoff
1. **Execute `architect` / `seikoclaw-architect`**: Decompose full engine implementation into `task.md` with explicit `[GATE: VISUAL_CRITIC]` and `[GATE: QA]` contracts. Enforce the unidirectional `UI → Mechanic → runtime framework` boundary via [`references/mechanic-contract.md`](../../../references/mechanic-contract.md) — finalize and headlessly test `mechanic_contract.json` (`state`, `events`, `commands`) before binding UI or presentation feedback.
2. **Execute `implement` / `seikoclaw-executor` + Engine Skills Loop**:
   - Automatically dispatches the detected engine skills resolved by `game-router`:
     - **Godot**: [`gamedev-godot-gdscript`](../../skill-packs/gamedev/gamedev-godot-gdscript/SKILL.md), [`gamedev-godot-nodes-scenes`](../../skill-packs/gamedev/gamedev-godot-nodes-scenes/SKILL.md), [`gamedev-godot-tilemap`](../../skill-packs/gamedev/gamedev-godot-tilemap/SKILL.md), [`gamedev-godot-gdscript-headless-testing`](../../skill-packs/gamedev/gamedev-godot-gdscript-headless-testing/SKILL.md), [`godot-developer`](../godot-developer/SKILL.md).
     - **Unity**: [`gamedev-unity-csharp-scripting`](../../skill-packs/gamedev/gamedev-unity-csharp-scripting/SKILL.md), [`gamedev-unity-input-system`](../../skill-packs/gamedev/gamedev-unity-input-system/SKILL.md), [`gamedev-unity-scriptableobjects`](../../skill-packs/gamedev/gamedev-unity-scriptableobjects/SKILL.md), [`unity-developer`](../unity-developer/SKILL.md).
     - **Unreal**: [`gamedev-unreal-blueprints`](../../skill-packs/gamedev/gamedev-unreal-blueprints/SKILL.md), [`gamedev-unreal-cpp-gameplay`](../../skill-packs/gamedev/gamedev-unreal-cpp-gameplay/SKILL.md), [`gamedev-unreal-niagara`](../../skill-packs/gamedev/gamedev-unreal-niagara/SKILL.md), [`unreal-developer`](../unreal-developer/SKILL.md).
     - **Rust / Bevy**: [`gamedev-bevy-ecs`](../../skill-packs/gamedev/gamedev-bevy-ecs/SKILL.md).
     - **Go / Ebitengine**: [`gamedev-ebitengine-game`](../../skill-packs/gamedev/gamedev-ebitengine-game/SKILL.md).
     - **Web Engines**: [`gamedev-phaser-core`](../../skill-packs/gamedev/gamedev-phaser-core/SKILL.md), [`gamedev-pixijs-rendering`](../../skill-packs/gamedev/gamedev-pixijs-rendering/SKILL.md), [`gamedev-threejs-scene-setup`](../../skill-packs/gamedev/gamedev-threejs-scene-setup/SKILL.md), [`gamedev-threejs-gameplay`](../../skill-packs/gamedev/gamedev-threejs-gameplay/SKILL.md), [`gamedev-threejs-graphics`](../../skill-packs/gamedev/gamedev-threejs-graphics/SKILL.md), [`gamedev-threejs-vfx`](../../skill-packs/gamedev/gamedev-threejs-vfx/SKILL.md), [`gamedev-threejs-debug`](../../skill-packs/gamedev/gamedev-threejs-debug/SKILL.md).
3. **Execute `seikojin-qa`**: Run full automated regression suites and visual defect certifications (for web/Three.js games: declare `artifacts/evidence.json` and run `scripts/inspect_web_canvas.mjs --manifest` + `scripts/check_evidence.py` + `templates/bot-playtest.template.ts`).
4. **Publish / Handoff**: Deploy to platform via [`gamedev-steam-publish`](../../skill-packs/gamedev/gamedev-steam-publish/SKILL.md) or [`gamedev-itch-publish`](../../skill-packs/gamedev/gamedev-itch-publish/SKILL.md), delivering verified game build, source tree, locked assets, and `rounds.log`.

---

## 3. Invocation Triggers

Use any of the following to start or resume Game Forge:
- `/game-forge`
- `/game-router`
- *"Let's build a video game about [idea]"*
- *"Run game-forge on [project]"*
- *"Resume game-forge stage"*
