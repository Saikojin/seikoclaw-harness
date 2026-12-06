---
name: gamedev-roblox
description: Roblox Studio and Luau game development hub. Routes Luau scripting, Studio workflow, characters, physics, networking, DataStores, UI, and simulator economy systems to specialist playbooks.
---

# Roblox Game Development Hub

Unified router for Roblox Studio and Luau game development. Dispatches to the 8 specialist playbooks under `.agents/skill-packs/gamedev/`.

## Signal -> Playbook Dispatch

| Signal / Task | Specialist Playbook |
|---|---|
| Luau types, ModuleScripts, Rojo/Wally, task library, events | [gamedev-roblox-luau](../../skill-packs/gamedev/gamedev-roblox-luau/SKILL.md) |
| Studio hierarchy, ReplicatedStorage, ServerScriptService, Rojo sync | [gamedev-roblox-studio-workflow](../../skill-packs/gamedev/gamedev-roblox-studio-workflow/SKILL.md) |
| Humanoid, rigs, animations, character controllers, accessories | [gamedev-roblox-characters](../../skill-packs/gamedev/gamedev-roblox-characters/SKILL.md) |
| Constraints, Raycast, AssemblyLinearVelocity, collision groups | [gamedev-roblox-physics](../../skill-packs/gamedev/gamedev-roblox-physics/SKILL.md) |
| RemoteEvent, RemoteFunction, client-server replication, anti-exploit | [gamedev-roblox-networking](../../skill-packs/gamedev/gamedev-roblox-networking/SKILL.md) |
| DataStoreService, ProfileStore/Session locking, OrderedDataStore | [gamedev-roblox-datastores](../../skill-packs/gamedev/gamedev-roblox-datastores/SKILL.md) |
| ScreenGui, BillboardGui, UIScale, TweenService, input bindings | [gamedev-roblox-ui](../../skill-packs/gamedev/gamedev-roblox-ui/SKILL.md) |
| Currencies, rebirths, pets/gacha, upgrades, monetization loops | [gamedev-roblox-simulator-economy](../../skill-packs/gamedev/gamedev-roblox-simulator-economy/SKILL.md) |

## Discovery Fallback

For additional game development or cross-cutting topics, search the full skill-pack index:

```bash
python seikoclaw.py skill --find "<topic>"
```
