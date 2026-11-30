# Current-Run Evidence Manifest Contract

The evidence manifest (`artifacts/evidence.json`) declares the exact viewport/state captures and files a verification pass must produce. `scripts/check_evidence.py` validates coverage, run freshness (`runId`), non-blank canvas pixels, and zero console/page errors—preventing stale screenshots or hallucinated paths from passing `[GATE: QA]` or `[GATE: VISUAL_CRITIC]`.

> Note: Manifest verification proves **artifact coverage and technical capture integrity**, not aesthetic quality or gameplay fun. Always pair it with visual inspection (SxS / Scorecard) and real-input playtests.

## 1. Declare the Capture Set

Write `artifacts/evidence.json` in the target web game project before capturing:

```json
{
  "version": 1,
  "runId": "pass-1",
  "captures": [
    {
      "mode": "desktop",
      "state": "active-play",
      "report": "artifacts/pass-1/desktop-active-play.json"
    },
    {
      "mode": "mobile",
      "state": "active-play",
      "report": "artifacts/pass-1/mobile-active-play.json"
    }
  ],
  "artifacts": [
    "assets/models/hero.glb",
    "artifacts/pass-1/locomotion.webm"
  ]
}
```

- `captures`: Non-empty list of unique `(mode, state)` pairs and unique `.json` report paths.
- `mode`: `"desktop"` (`1280x720`) or `"mobile"` (`iPhone 13` CSS viewport).
- `state`: Exact test-hook state name (e.g. `"active-play"`, `"boss"`, `"game-over"`), or `null` for an uncontrolled current-view capture. Never drop a failing slot to make the manifest pass.
- `runId`: Fresh identifier per verification pass when code or assets change.
- `artifacts` *(optional)*: Extra files required for this pass (e.g., generated GLBs, unpaused motion clips).

## 2. Deterministic Test-Hook Contract

Web/Three.js games expose `window.__GAME_TEST_HOOKS__` (or `window.__THREE_GAME_TEST_HOOKS__`) and `window.__GAME_DIAGNOSTICS__` (or `window.__THREE_GAME_DIAGNOSTICS__`). For general web/desktop apps, see [references/deterministic-app-hooks.md](deterministic-app-hooks.md) (`window.__APP_TEST_HOOKS__`).

```ts
window.__GAME_TEST_HOOKS__ = {
  seed: (value: number) => void,                     // deterministic seeded RNG
  setState: (name: string) => { state: string },     // throws on unknown state; returns { state: name }
  setPausedForScreenshot: (paused: boolean) => void, // freezes sim immediately while keeping rendering alive
  stepFrames?: (count: number, heldKeys?: string[]) => { frame: number; dt: number }, // fixed-timestep stepping (no wall-clock drift)
  renderOfflineAudio?: (durationMs: number, triggerEvent?: string) => Promise<{ rms: number; peak: number; clipped: boolean }>,
  setReducedMotion?: (enabled: boolean) => void,     // stabilizes ambient motion for baselines
  hideDebugUi?: (hidden: boolean) => void,           // hides lil-gui / FPS overlay during capture
};
```

Named state captures call `setPausedForScreenshot(false)` → `seed(n)` → `setState(name)` (asserting `{ state: name }`) → `setPausedForScreenshot(true)` → wait for fonts + 2 animation frames → capture.

## 3. Capture and Verify

From the game project directory (with `@playwright/test`, `pngjs`, and `npx playwright install --no-shell chromium` installed):

```bash
node <harness>/scripts/inspect_web_canvas.mjs \
  --manifest artifacts/evidence.json --url http://127.0.0.1:5188 --seed 42

python <harness>/scripts/check_evidence.py . --manifest artifacts/evidence.json
```

`inspect_web_canvas.mjs` runs full Chromium (`channel: 'chromium'`) to engage the real GPU, flags SwiftShader software fallbacks via `WEBGL_debug_renderer_info`, and writes one summary line per capture including `entropy`, `edges`, `contrast`, `dominant`, render-budget overruns, and error counts.
