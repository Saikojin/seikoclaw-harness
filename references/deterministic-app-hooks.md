# Deterministic App & Game Test Hooks (`__APP_TEST_HOOKS__` / `__GAME_TEST_HOOKS__`)

Non-determinism turns agent verification into guesswork. Seeds, virtual clocks, offline fixtures, fixed timesteps, and offline audio let an agent reproduce any bug from a single seed + input trace and assert exact outcomes without wall-clock `sleep()` flakiness.

---

## 1. General Application Hook Contract (`window.__APP_TEST_HOOKS__`)

Any non-trivial web app, desktop WebView (Tauri/Electron), or standalone HTML feature prototype exposes `window.__APP_TEST_HOOKS__` and `window.__APP_DIAGNOSTICS__` in dev/test builds:

```ts
export interface AppTestHooks {
  /** Seed deterministic PRNG and generated IDs/UUIDs. */
  seed: (value: number) => void;

  /** Pin or advance virtual clock (Date.now / timers) in UTC epoch ms or ISO-8601. */
  setClock?: (isoOrMs: string | number) => void;
  advanceTime?: (ms: number) => Promise<void> | void;

  /** Jump directly to a named app/UI state declared in app_contract.json. Throws on unknown state. */
  setState: (name: string, payload?: unknown) => Promise<{ state: string }> | { state: string };

  /** Load deterministic offline API / storage / file fixtures (e.g. 'standard', 'worst', 'empty'). */
  setFixtures?: (presetOrData: string | Record<string, unknown>) => Promise<void> | void;

  /** Freeze ambient transitions/spinners for deterministic visual baselines. */
  setReducedMotion?: (enabled: boolean) => void;

  /** Return live diagnostics snapshot for play.eval / app_probe.mjs assertions. */
  getDiagnostics?: () => {
    state: string;
    pendingRequests?: number;
    renderMs?: number;
    errors?: string[];
    custom?: Record<string, unknown>;
  };
}
```

### Non-Negotiable Rules for General Apps
1. **Zero Wall-Clock Flake**: Never rely on `new Date()` or `Math.random()` inside domain logic without an injectable clock/RNG boundary.
2. **Named State Parity**: Every state in `app_contract.json` (`ui_states`: `loading`, `empty`, `active`, `error`, `worst_case`) must be reachable via `setState(name)`.
3. **Offline Fixtures by Default**: Browser probes and E2E suites must run deterministically against seeded local fixtures or recorded API responses—never live third-party endpoints.
4. **Dev/Test Gating**: Gate hook registration behind `import.meta.env.DEV` / `NODE_ENV !== 'production'` (or an explicit test flag) so internal state setters never ship to production users.

---

## 2. Extended Game Simulation Hooks (`window.__GAME_TEST_HOOKS__`)

Games extend the base contract in [references/evidence-manifest.md](evidence-manifest.md) with **frame-indexed stepping** and **offline audio rendering**:

```ts
export interface GameTestHooks {
  seed: (value: number) => void;
  setState: (name: string) => { state: string };
  setPausedForScreenshot: (paused: boolean) => void;
  setReducedMotion?: (enabled: boolean) => void;
  hideDebugUi?: (hidden: boolean) => void;

  /**
   * Advance the fixed-timestep simulation by exactly `frames` ticks with the
   * given active inputs (e.g. ['KeyW', 'Space']). Eliminates wall-clock drift.
   */
  stepFrames?: (frames: number, activeInputs?: string[]) => {
    frame: number;
    simTimeMs: number;
    state?: string;
  };

  /**
   * Render `durationMs` of Web Audio synth/mix via OfflineAudioContext and
   * return deterministic energy/clipping metrics for automated audio assertions.
   */
  renderOfflineAudio?: (durationMs: number, triggerEvent?: string) => Promise<{
    sampleRate: number;
    durationMs: number;
    rms: number;
    peak: number;
    silent: boolean;
    clipped: boolean;
  }>;
}
```

### Why Frame-Indexed Stepping Matters
* **Wall-clock input (`waitForTimeout(1000)`)** runs 60 frames on a fast desktop GPU and 14 frames on a busy CI box—making position/score assertions flaky.
* **Frame-indexed input (`stepFrames(60, ['KeyD'])`)** executes the exact same 60 fixed-timestep updates everywhere, turning every playtest into a reproducible regression test.

---

## 3. Running Deterministic Probes

Pair these hooks with SeikoClaw's interactive probe (`scripts/app_probe.mjs`) and bot playtest (`templates/bot-playtest.template.ts`):

```bash
# Probe any web app or standalone HTML prototype with deterministic seed + scripted actions
node scripts/app_probe.mjs --url http://127.0.0.1:5173 --seed 42 --script probe.json --out artifacts/probe
```
