# Real Physics Destruction, Structural Support Rules & Dynamic NavMesh

Explosions that only paint a decal on an intact wall feel fake. Build destructible structures from separable pieces governed by **support-graph stability rules**, real rigid-body physics (Rapier / Jolt / Chaos), and **debounced NavMesh recalculation** so AI navigates through newly blasted breaches and around fallen rubble.

---

## 1. Authoring Destructible Assets (Blender Pre-Fracture)

1. **Modular or Pre-Fractured Pieces:** Split walls, pillars, and crates into discrete convex islands (Blender `Cell Fracture` / Voronoi fracture or modular bricks/blocks) rather than runtime boolean slicing.
2. **Interior Material Slot & UVs:** Assign a dedicated interior fracture material (`MAT_Stone_Broken` / `MAT_Wood_Splinter`) with box-projected UVs so broken cross-sections never stretch exterior textures.
3. **Convex Collision Proxies:** Export each piece with a simple convex hull or box collider (never concave triangle meshes for dynamic rubble).
4. **Export:** Export pieces as individual child nodes in a single `.glb` (for Three.js/Godot/Unity) or import into Unreal as a **Chaos `GeometryCollection`**.

---

## 2. Structural Support-Graph Collapse Rules (No Floating Walls)

Represent every destructible structure as an undirected **connectivity graph** $G = (V, E)$ where:
- Each structural piece $v \in V$ has a `hp` / fracture strain threshold, an `isAnchored` flag (true for foundation/ground-contact pieces), and a list of structural `neighbors` (touching or supporting pieces).
- Pieces start as **static/kinematic** (zero physics solver cost while intact).
- Whenever an explosion or impact destroys piece $u$:
  1. Remove $u$ from $G$ (swap intact piece for fractured debris chunks or apply radial impulse to $u$ as a dynamic body).
  2. Run a **BFS from all remaining `isAnchored` foundation pieces** over intact edges.
  3. Any intact piece **not visited by the BFS** has lost its load-bearing support: immediately wake it to a **dynamic rigid body** (`RigidBodyDesc.dynamic()` / `RigidBody3D.freeze = false` / `Rigidbody.isKinematic = false`) with a small destabilizing torque so the entire upper roof/wall collapses realistically under gravity.

```ts
// Engine-neutral TypeScript support-graph collapse solver (works with Rapier, Jolt, PhysX)
export interface StructuralPiece {
  id: string;
  anchored: boolean;
  intact: boolean;
  neighbors: string[];
  wakeToDynamic(impulse?: { x: number; y: number; z: number }): void;
}

export function applyDestruction(
  pieces: Map<string, StructuralPiece>,
  destroyedIds: string[],
  blastOrigin: { x: number; y: number; z: number },
  blastForce: number,
): string[] {
  for (const id of destroyedIds) {
    const p = pieces.get(id);
    if (!p || !p.intact) continue;
    p.intact = false;
    p.wakeToDynamic({ x: 0, y: blastForce * 0.4, z: 0 }); // replace with radial vector from blastOrigin
  }

  // BFS from all intact ground-anchored foundation pieces
  const supported = new Set<string>();
  const queue: string[] = [];
  for (const p of pieces.values()) {
    if (p.intact && p.anchored) {
      supported.add(p.id);
      queue.push(p.id);
    }
  }
  while (queue.length > 0) {
    const curr = pieces.get(queue.shift()!)!;
    for (const nextId of curr.neighbors) {
      const n = pieces.get(nextId);
      if (n && n.intact && !supported.has(nextId)) {
        supported.add(nextId);
        queue.push(nextId);
      }
    }
  }

  // Everything intact but unreachable from ground loses support and collapses
  const collapsed: string[] = [];
  for (const p of pieces.values()) {
    if (p.intact && !supported.has(p.id)) {
      p.intact = false;
      p.wakeToDynamic();
      collapsed.push(p.id);
    }
  }
  return collapsed;
}
```

---

## 3. Engine-Specific Physics & Chaos Setup

| Engine | Physics Solver | Destruction Wiring |
|---|---|---|
| **Three.js** | **Rapier** (`@dimforge/rapier3d-compat`) or **Jolt** | Keep intact pieces as `RigidBodyDesc.fixed()`; on break/collapse, replace or switch body type to `RAPIER.RigidBodyType.Dynamic`, apply `applyImpulseAtPoint`, enable sleeping, and cap live debris chunks (`<= 60` active bodies; fade/pool oldest rubble). |
| **Godot 4.7** | **Jolt Physics** (default 3D) | Spawn intact pieces as `RigidBody3D` with `freeze = true` and `freeze_mode = FREEZE_MODE_STATIC`. On collapse, set `freeze = false` and `apply_impulse(...)`. Put small rubble on a dedicated collision layer that collides with World but NOT Player/AI (prevents snagging). |
| **Unity 6.3 LTS** | **PhysX** (`Rigidbody`) | Intact pieces start `isKinematic = true`. On break/collapse, set `isKinematic = false`, call `AddExplosionForce(...)`, and route tiny debris to a non-blocking `Debris` physics layer. |
| **Unreal 5.5–5.8** | **Chaos Destruction** | Convert static mesh to a **`GeometryCollection`** (Fracture Mode → Voronoi/Uniform). Place a `FS_AnchorField` over foundation pieces, spawn `FS_MasterField` (Radial Falloff External Strain + Radial Vector velocity) at explosion impact, and tune `DamageThreshold` + sleep thresholds. |

---

## 4. Recalculating Navigation After Destruction (Debounced NavMesh Rebuild)

Never rebuild a NavMesh on every physics tick while rubble is still flying — wait until debris settles (e.g., `0.4–0.6s` debounce or max debris speed `< 0.15 m/s`), then update only the dirty area:

- **Godot 4.7:** Mark cleared walls/settled large rubble in the `NavigationRegion3D` source group and call `navigation_region.bake_navigation_mesh(true)` (runs asynchronously on a background thread so FPS stays at 60).
- **Unity 6.3 LTS:** For individual destructible doors/barricades, toggle/destroy a carving `NavMeshObstacle` (instant, zero rebake). For collapsed walls/floors creating new paths or rubble mounds, call `surface.UpdateNavMesh(surface.navMeshData)` asynchronously after debris settles.
- **Unreal Engine 5:** Set `Project Settings → Navigation Mesh → Runtime Generation = Dynamic` (or `Dynamic Modifiers Only` for simple breach portals) and enable `Can Ever Affect Navigation` on large persistent rubble while disabling it on tiny cosmetic fragments.
- **Three.js (Web):** Use `recast-navigation` (`TileCache` / `SoloNavMesh`): carve dynamic obstacles (`tileCache.addBoxObstacle` / `removeObstacle`) on intact destructible walls, and trigger `tileCache.update(navMesh)` once a wall breaks so bot/NPC paths immediately route through the opening.

---

## 5. Offline Blender Simulation & Bake (Cinematics Only)

For pre-rendered cutscenes (not runtime gameplay):
1. Pre-fracture (Cell Fracture / manual islands).
2. Passive/Deactivated rigid bodies until trigger frame.
3. Breakable constraints or animated activation.
4. Bake Rigid Body Cache to keyframes, clean interpenetrations, and export Alembic (`.abc`).
