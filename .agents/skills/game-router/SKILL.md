---
name: game-router
description: Unified game development and design dispatcher for SeikoClaw. Fingerprints engines, classifies genres and mechanics, and routes to gamedev hubs and specialist playbooks in one call.
author: Saikojin (SeikoClaw - Game Forge)
---

# Unified Game Router — Game Dev Dispatcher & Intelligence Gateway

The single entry-point for all game design, architecture, mechanics, and engine implementation in SeikoClaw.

Instead of requiring designers or developers to memorize 77+ individual skills (`gamedev-godot-2d-movement`, `gamedev-roguelike`, `gamedev-save-systems`, etc.), **`game-router`** resolves your engine, genre, and disciplines automatically in a single call, then dispatches directly to [`game-design-critic`](../game-design-critic/SKILL.md) or [`game-forge`](../game-forge/SKILL.md).

---

## 🚀 When to Use

- When starting any new game project, pitch, or prototype.
- When asking any game design question ("How do I tune jump arc?", "Best save system structure?", "How to handle proc-gen seeds?").
- When implementing a gameplay feature in any engine (Godot, Unity, Unreal, Bevy, Ebitengine, Web engines, Roblox).
- Called automatically by **`game-forge`** at Stage A (Design) and Stage E (Engine Build).

---

## 🧠 One-Call Dispatch Algorithm

When a request arrives, `game-router` executes 4 steps:

### 1. Engine Fingerprinting (Exclusive: 1 Engine)
Scans the project tree for root entry points:

| Primary File Signal | Detected Engine | Pinned Engine Suite |
| :--- | :--- | :--- |
| `project.godot` | Godot 4.7 | [`godot-developer`](../godot-developer/SKILL.md) (hub) |
| `Assets/` + `ProjectSettings/` | Unity 6.3 LTS | [`unity-developer`](../unity-developer/SKILL.md) (hub) |
| `*.uproject` | Unreal Engine 5.8 | [`unreal-developer`](../unreal-developer/SKILL.md) (hub) |
| `go.mod` (with `ebiten/v2`) | Ebitengine v2.10 | [`gamedev-ebitengine-game`](../../skill-packs/gamedev/gamedev-ebitengine-game/SKILL.md) |
| `Cargo.toml` (with `bevy`) | Bevy 0.15 | [`gamedev-bevy-ecs`](../../skill-packs/gamedev/gamedev-bevy-ecs/SKILL.md) |
| `package.json` (`phaser`) | Phaser 4.2 | [`gamedev-phaser-core`](../../skill-packs/gamedev/gamedev-phaser-core/SKILL.md), [`gamedev-phaser-arcade-physics`](../../skill-packs/gamedev/gamedev-phaser-arcade-physics/SKILL.md) |
| `package.json` (`three`) | Three.js r186 | [`gamedev-threejs`](../gamedev-threejs/SKILL.md) (hub) |
| `package.json` (`pixi.js`) | PixiJS 8.22 | [`gamedev-pixijs-rendering`](../../skill-packs/gamedev/gamedev-pixijs-rendering/SKILL.md) |
| `game.project` | Defold | [`gamedev-defold-core`](../../skill-packs/gamedev/gamedev-defold-core/SKILL.md) |
| `main.lua` (`love.*`) | LÖVE 11.5 | [`gamedev-love2d-core`](../../skill-packs/gamedev/gamedev-love2d-core/SKILL.md) |
| `import pygame` | Pygame-ce | [`gamedev-pygame-core`](../../skill-packs/gamedev/gamedev-pygame-core/SKILL.md) |
| `*.rbxl` / `default.project.json` | Roblox Luau | [`gamedev-roblox`](../gamedev-roblox/SKILL.md) (hub) |

*If no engine fingerprint is found and none is specified, defaults to zero-install HTML5 Canvas for Stage B prototyping, or Godot 4.7 for full production.*

---

### 2. Genre Classification (Additive: at most 1 primary genre)
Identifies core mechanics taxonomy and maps to the dedicated playbook:

- **Platformer**: [`gamedev-platformer`](../../skill-packs/gamedev/gamedev-platformer/SKILL.md) (jump arc, coyote time, jump buffering, tile hazards)
- **Roguelike**: [`gamedev-roguelike`](../../skill-packs/gamedev/gamedev-roguelike/SKILL.md) (turn queues, FOV, permadeath, metaprogression, proc-gen)
- **RPG**: [`gamedev-rpg`](../../skill-packs/gamedev/gamedev-rpg/SKILL.md) (stat curves, inventory, quest state, dialogue trees)
- **FPS / Shooter**: [`gamedev-fps-shooter`](../../skill-packs/gamedev/gamedev-fps-shooter/SKILL.md) (mouselook, projectile vs hitscan, recoil decay)
- **Tower Defense**: [`gamedev-tower-defense`](../../skill-packs/gamedev/gamedev-tower-defense/SKILL.md) (waypoint grid, targeting priorities, creep economy)
- **Card Game / Deckbuilder**: [`gamedev-card-game`](../../skill-packs/gamedev/gamedev-card-game/SKILL.md) (draw/discard zones, card resolution stack, RNG mitigation)
- **Visual Novel**: [`gamedev-visual-novel`](../../skill-packs/gamedev/gamedev-visual-novel/SKILL.md) (dialogue branching, character portraits, choice history)
- **Survival / Crafting**: [`gamedev-survival-crafting`](../../skill-packs/gamedev/gamedev-survival-crafting/SKILL.md) (vital drain curves, recipe matrices, storage slots)
- **Puzzle**: [`gamedev-puzzle`](../../skill-packs/gamedev/gamedev-puzzle/SKILL.md) (grid state, deterministic rule checks, undo buffer)

---

### 3. Cross-Engine Disciplines (Additive: 1–3 skills)
Injects modular gameplay fundamentals:

- **Mechanic Intelligence & Loops**: [`gameplay-atlas`](../gameplay-atlas/SKILL.md) (280 proven mechanics across 28 systems, 4-stage loops, player dilemmas, parameters, shipped game cases, and Stage B prototyping recipes)
- **AI & Behavior**: [`gamedev-game-ai`](../../skill-packs/gamedev/gamedev-game-ai/SKILL.md), [`gamedev-ai-behavior-trees-utility-ai`](../../skill-packs/gamedev/gamedev-ai-behavior-trees-utility-ai/SKILL.md)
- **Game Feel & Juice**: [`gamedev-game-feel`](../../skill-packs/gamedev/gamedev-game-feel/SKILL.md), [`gamedev-physics-tuning`](../../skill-packs/gamedev/gamedev-physics-tuning/SKILL.md)
- **Cameras**: [`gamedev-camera-systems`](../../skill-packs/gamedev/gamedev-camera-systems/SKILL.md) (deadzones, look-ahead, screen shake)
- **State & Saves**: [`gamedev-save-systems`](../../skill-packs/gamedev/gamedev-save-systems/SKILL.md) (schema migrations, cloud/slot serialization)
- **Audio Design**: [`gamedev-audio-design`](../../skill-packs/gamedev/gamedev-audio-design/SKILL.md) (buses, ducking, adaptive layers)
- **Shaders & VFX**: [`gamedev-shader-programming`](../../skill-packs/gamedev/gamedev-shader-programming/SKILL.md), [`gamedev-threejs-vfx`](../../skill-packs/gamedev/gamedev-threejs-vfx/SKILL.md), [`gamedev-godot-shaders`](../../skill-packs/gamedev/gamedev-godot-shaders/SKILL.md) / [`gamedev-unreal-niagara`](../../skill-packs/gamedev/gamedev-unreal-niagara/SKILL.md)
- **Asset Production (Local-First + Gemini-First)**: [`gamedev-create-game-assets`](../../skill-packs/gamedev/gamedev-create-game-assets/SKILL.md) + [`effigy-asset-pipeline`](../effigy-asset-pipeline/SKILL.md) + [`vibe-motion`](../vibe-motion/SKILL.md) + [`polyhaven-assets`](../polyhaven-assets/SKILL.md) + [`blender-developer`](../blender-developer/SKILL.md) + [`game-cg-director`](../game-cg-director/SKILL.md) + `references/asset-recovery-and-routing.md`
- **WebGL / Canvas QA**: [`seikojin-qa`](../seikojin-qa/SKILL.md) (`scripts/inspect_web_canvas.mjs` + `scripts/check_evidence.py` + `templates/bot-playtest.template.ts`)
- **Discovery Fallback**: Run `python seikoclaw.py skill --find "<topic>"` to search all skill-pack leaves.

---

### 4. Direct Handoff & Pipeline Execution

Depending on the nature of the request, `game-router` directs execution cleanly:

1. **For Design Pitches & Socratic Questions**:
   Dispatches directly to **[`game-design-critic`](../game-design-critic/SKILL.md)** Mode 1 with the composed genre/discipline rules loaded as the critique context.
2. **For Full Game Creation Cycles**:
   Invokes **[`game-forge`](../game-forge/SKILL.md)** and populates `docs/design/game_manifest.json` with the detected engine and composed skill bindings.
3. **For Direct Implementation Tasks**:
   Provides the exact 2–3 skill links and syntax patterns directly to the developer or ready frontier task executor.

---

## 💬 Worked Example Dispatches

| User Request | Router Resolution | Handoff |
| :--- | :--- | :--- |
| *"I want to make a turn-based deckbuilder in Godot"* | `gamedev-godot-nodes-scenes` + `gamedev-card-game` + `gamedev-save-systems` | Passes to `game-forge` Stage A with deckbuilder questions |
| *"How should I balance jump arc and dash in my 2D game?"* | `gamedev-platformer` + `gamedev-game-feel` + `gamedev-physics-tuning` | Passes to `game-design-critic` Mode 1 |
| *"Implement an inventory system for my Unity project"* | `gamedev-unity-scriptableobjects` + `gamedev-rpg` + `gamedev-save-systems` | Dispatches C# ScriptableObject architecture |
| *"Add procedural dungeon generation to my Bevy game"* | `gamedev-bevy-ecs` + `gamedev-procedural-gen` + `gamedev-roguelike` | Dispatches Rust ECS query & grid generators |
