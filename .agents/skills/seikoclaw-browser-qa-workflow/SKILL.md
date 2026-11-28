---
name: seikoclaw-browser-qa-workflow
description: Visual and E2E testing framework for browser screenshots, WebGL/canvas pixel metrics, GPU verification, and layout checks.
author: Saikojin (SeikoClaw)
---

# Seikoclaw Browser QA Workflow

## Goal
Verify frontend apps and WebGL/Canvas browser games through real-browser automation: catching console/page errors, verifying responsive desktop/mobile layouts, checking canvas rendering with real GPU metrics, and certifying current-run evidence manifests.

## Workflow
1. **Determine Tooling**:
   - **Web apps / SPAs**: Use workspace E2E framework (`@e2e-dev/web`, Playwright, Cypress).
   - **WebGL / Three.js / Canvas games**: Use SeikoClaw's packaged inspector `scripts/inspect_web_canvas.mjs` and verifier `scripts/check_evidence.py` (see `references/evidence-manifest.md`).
2. **Declare Current-Run Evidence Manifest (for Canvas/Games)**:
   - Write `artifacts/evidence.json` with a fresh `runId` and every required `(mode, state)` pair (`desktop` / `mobile`). Never drop a failing capture slot to make a manifest pass.
3. **Execute Real-GPU Inspection**:
   ```bash
   node scripts/inspect_web_canvas.mjs --manifest artifacts/evidence.json --url http://127.0.0.1:5188 --seed 42
   python scripts/check_evidence.py . --manifest artifacts/evidence.json
   ```
   - `inspect_web_canvas.mjs` launches full Chromium (`channel: 'chromium'`) to avoid Playwright's `chromium_headless_shell` SwiftShader fallback and records `gpu.softwareRendered` via `WEBGL_debug_renderer_info`. Never cite software-rendered FPS as performance evidence.
   - For gameplay progression and softlock checks, copy and adapt `templates/bot-playtest.template.ts`.
4. **Evidence Collection**:
   - Collect CSS-scale screenshots, `consoleErrors`, `pageErrors`, pixel metrics (`colorEntropyBits`, `edgeDensity`, `luminance.contrast`, `dominantColorShare`), and desktop/mobile render-budget tables (`calls`, `triangles`, `geometries`, `textures`).
   - For rigged characters or multi-phase VFX, include unpaused motion captures (`webm`/`mp4`) in manifest `artifacts`.
5. **Reporting**:
   - Produce a concise QA report linking verified artifact paths, metrics, and any over-budget rows or residual risks.

## Required Inputs
- Local server URL (dev or production preview) or live URL.
- Routes or test-hook states (`active-play`, `pause`, `game-over`, etc.) and target viewports.

## Boundaries
- Keep non-game frontend verification framework-agnostic; use existing repo test suites when present.
- Passing pixel checks and acknowledged test hooks prove technical capture coverage, not aesthetic quality or fun—pair with `game-design-critic` and real-input playtests.
