# Standalone HTML Feature Prototype (`SANDBOX.md`)

Build a **zero-install, single-file interactive HTML workbench** (`.scratch/<feature>/prototype.html`) that the user can double-click in any browser to iron out feature behavior, edge cases, UX friction, and performance cliffs **before** wiring code into the real application or game.

> **Why this branch exists (Lesson 06 — Build Real Slices Early):** Unit tests pass on polite assumptions while hiding 30 real interaction friction points and 4.7× rendering/compute cliffs. A single-file HTML sandbox lets humans and agents physically *use* a feature at realistic scale in minutes with zero build friction.

## When this is the right shape

- "Let's prototype this feature as a usable HTML page to iron out details before putting it in the real app/game."
- Complex interactive flows: multi-step checkout, calculators, filter/search explorers, schedulers, editors, inventory/crafting screens, audio/animation tuners, or game subsystems.
- Whenever you want to validate **both** interaction feel *and* state/edge-case rules before freezing `app_contract.json` or `mechanic_contract.json`.

*(If you only need visual layout variants embedded inside an existing app page, use [UI.md](UI.md). If you only need a headless state-machine CLI check, use [LOGIC.md](LOGIC.md).)*

## Output Location

Write a single, self-contained HTML file (inline CSS + vanilla ES6 JS, zero build step, zero required external CDN runtime):

```text
.scratch/<feature-slug>/prototype.html
```

## Mandatory Anatomy of a Feature HTML Sandbox

Every standalone feature prototype MUST include these four built-in harnesses so both humans and `scripts/app_probe.mjs` can exercise it immediately:

### 1. Scenario & Stress Bar (Top Strip)
One-click preset buttons that load real edge cases on demand:
- **`Happy Path`** — realistic baseline data.
- **`Empty`** — zero-item / first-run state.
- **`Loading / Slow`** — simulated async latency and disabled states.
- **`Error`** — API/validation failure and recovery path.
- **`Worst-Case (break-ui)`** — 145-character titles, broken image URLs, extreme numbers (e.g. `$129,999.99`), non-Latin text, zero/negative boundaries.
- **`10× Scale Stress`** — 10×–100× item count or entity load to expose rendering/compute cliffs early.

### 2. Live Parameter Panel + State & Perf HUD
- Collapsible side/bottom drawer with live sliders/toggles for tunable rules, thresholds, timing, or pricing/physics constants.
- Live **State Inspector** showing the current state snapshot and confirmed event log after every action.
- Live **Perf Meter** showing last-interaction compute/render duration in milliseconds (`performance.now()`), highlighting spikes (`> 16.6ms` for 60fps UI/games or `> 100ms` for interactive tools).

### 3. Deterministic Probe Hooks (`window.__APP_TEST_HOOKS__`)
Expose the standard hook surface (see `references/deterministic-app-hooks.md`) so agents can test the HTML file directly with `scripts/app_probe.mjs`:

```js
window.__APP_TEST_HOOKS__ = {
  seed: (n) => { /* reset PRNG & regenerate scenario */ },
  setState: (name) => { /* switch preset: happy|empty|loading|error|worst_case|stress_10x */ return { state: name }; },
  getDiagnostics: () => ({ state: currentPreset, lastRenderMs, eventCount, errors: [] }),
};
```

### 4. "Export Settled Decisions" Button
A one-click button that copies a structured JSON summary to the clipboard containing:
- Chosen parameter values and thresholds
- Settled state transitions and edge-case rules
- Observed perf timings (baseline vs. `10× Scale Stress`)
- Friction notes logged during playtesting

Paste or save this export directly into `app_contract.json` and `docs/designs/<feature>.md` before production implementation begins.

## Verification Before Handoff

Before handing the prototype to the user, verify it with `scripts/app_probe.mjs` (eyes and hands):

```bash
node scripts/app_probe.mjs --file .scratch/<feature-slug>/prototype.html --out artifacts/probe-<feature-slug>
```

Confirm zero console errors, zero page errors, zero broken images, and zero interactive overlaps across desktop (`1280x720`) and `--mobile` (`390x844`).

## Handoff & Cleanup

1. Give the user the clickable `file:///` path to `.scratch/<feature-slug>/prototype.html` and highlight the 2–3 open decisions the sandbox is designed to settle.
2. Once the user irons out the details, fold the settled rules into `app_contract.json` (or `mechanic_contract.json`) and implement production code cleanly under TDD—**never** copy-paste prototype shortcuts straight into production.
3. Keep the `.scratch/<feature-slug>/prototype.html` out of production `src/` (archive on a throwaway branch or keep in `.scratch/`).
