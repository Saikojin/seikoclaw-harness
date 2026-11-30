# Mechanic-to-UI Public Contract (`mechanic_contract.v1`)

> **General Applications:** `mechanic_contract.v1` is the game-specific profile of SeikoClaw's universal [Application Public Contract (`app_contract.v1`)](app-contract.md). Both schemas are validated—and checked for same-commit contract/code sync—by `scripts/check_contract_sync.py` and tracked for requirement coverage by `scripts/check_spec_coverage.py`.

Game Forge and SeikoClaw engine builds enforce a strict, unidirectional dependency boundary between simulation rules and presentation:

```text
UI / Camera / Game Feel  ──►  Mechanic (Public Runtime Adapter)  ──►  Engine Runtime Framework
```

The reverse dependency is forbidden. **Mechanic** must compile, execute, and pass headless native tests without any HUD, menu, widget, renderer, camera shake, or screenshot harness.

---

## 1. Layer Ownership Matrix

| Layer | Owns | Must NOT Own |
| :--- | :--- | :--- |
| **Mechanic** | Gameplay rules, simulation state, deterministic transitions, confirmed events, executable commands, public runtime adapter, headless native tests | HUD/menus, widgets, camera shake, haptics, DOM/CSS layout, screen styling, visual effects |
| **UI & Presentation** | Engine-native HUD/menus/overlays, camera presentation, hit-feel/VFX/audio cues, settings (including reduced-motion), bindings to published Mechanic signals | Gameplay math, damage/hit validation, duplicate gameplay state stores, casting to private Pawn/Controller internals |
| **Assembly / QA** | Project setup, asset orientation/scale manifests, build/package scripts, E2E & visual parity verification | Ad-hoc compensating rotations for broken meshes or hardcoded rule overrides |

---

## 2. Canonical Contract Schema (`mechanic_contract.json`)

Every non-trivial vertical slice or Stage E engine build publishes `mechanic_contract.json` at the workspace/slice root before UI or game-feel integration begins:

```json
{
  "schema": "seikoclaw.mechanic_contract.v1",
  "contract_version": 1,
  "gameplay_module": "ArenaCombatCore",
  "state": [
    { "name": "player_health", "type": "number", "range": [0, 100], "description": "Current player HP" },
    { "name": "player_max_health", "type": "number", "description": "Maximum player HP" },
    { "name": "match_phase", "type": "enum", "values": ["ready", "active", "paused", "victory", "defeat"] }
  ],
  "events": [
    { "name": "attack_confirmed_hit", "payload": { "attacker_id": "string", "target_id": "string", "damage": "number", "world_pos": "vec3" } },
    { "name": "player_defeated", "payload": { "cause": "string" } }
  ],
  "commands": [
    { "name": "request_attack", "params": { "slot": "integer" } },
    { "name": "toggle_pause", "params": {} },
    { "name": "restart_slice", "params": {} }
  ],
  "public_api_paths": [
    "src/gameplay/CombatAdapter.ts"
  ]
}
```

### Mandatory Fields

| Field | Requirement |
| :--- | :--- |
| `schema` | `"seikoclaw.mechanic_contract.v1"` |
| `contract_version` | Positive integer; increment on any breaking state/event/command change |
| `gameplay_module` | Exact generated game-owned module or namespace name |
| `state` | Non-empty list of observable values exposed to UI/HUD (read-only snapshots) |
| `events` | Non-empty list of **confirmed** gameplay transitions/notifications |
| `commands` | Non-empty list of actions UI or runtime inputs may invoke |
| `public_api_paths` | Non-empty workspace-relative paths to the public runtime adapter source |

---

## 3. Non-Negotiable Rules

1. **Confirmed Events Only**: Presentation (VFX, audio, camera shake, hitstop, damage numbers) must subscribe to **confirmed** Mechanic events (`attack_confirmed_hit`, `damaged`, `parry_succeeded`). A button press or swing animation is *not* a confirmed impact.
2. **Convert Presentation Requirements into Mechanic Signals**: During planning, translate UI specs directly into contract items (e.g., *"health bar"* → `player_health` + `player_max_health` state; *"victory banner"* → `victory` event; *"restart button"* → `restart_slice` command).
3. **No Invented Bindings or Duplicate State**: UI binds strictly to names published in `mechanic_contract.json`. Do not maintain a second HP/inventory counter in UI code or cast to private gameplay classes.
4. **Headless Mechanic Verification First**: Run the Mechanic's unit/simulation tests (with a mocked or absent UI) before generating or wiring UI screens.
5. **Mockable UI Fixtures**: UI tests should validate screen states (`loading`, `empty`, `active`, `disabled`, `error`, `defeat`, `victory`) against a lightweight mock implementing the exact `mechanic_contract.json` surface.

---

## Attribution
Adapted from the `UI -> Mechanic -> runtime framework` layering and `mechanic_contract.v1` pattern in OpenDCAI [`GameFactory-3A`](https://github.com/OpenDCAI/GameFactory-3A) (Apache 2.0).
