---
name: seikojin-qa
description: 'Seikojin QA Agent Cabinet: QA Strategist for RBT, Rabbit Path, and exploration charters, plus QA Engineer for adaptive test automation (e2e, Playwright, Karate, Pytest, ADB) and Visual Bar checks.'
author: Saikojin (SeikoClaw)
---

# Seikojin QA Skill & Automated Gatekeeper

## Overview
This skill implements the **Seikojin QA Methodology**—a set of rigorous quality engineering standards derived from 20+ years of high-stakes verification (Xbox, Microsoft, Smartsheet).

In the SeikoClaw Hybrid Architecture, `seikojin-qa` acts as the **Automated QA Gatekeeper** guarding the task DAG. Tasks configured with `[GATE: QA]` or `[GATE: VISUAL_CRITIC]` cannot unlock downstream work on the ready frontier until verified with a 100% stable pass rate and 0 visual punch items.

Rather than forcing a rigid, single-tool stack, `seikojin-qa` uses a **Project-Adaptive Selection Matrix** to determine the optimal automation engine, elevating **`tester-army/e2e`** as the primary standard for modern web and mobile applications.

---

## 🎯 Adaptive Stack Selection Matrix

Before generating or running tests, the QA Strategist detects the target application surface and repository conventions:

| Target Surface / Stack | Primary Automation Engine | Secondary / Fallback Engine | Rationale |
| :--- | :--- | :--- | :--- |
| **Web UI (TypeScript / React / Next.js / Vite)** | **`tester-army/e2e`** (`@e2e-dev/web --headed`) + **`scripts/app_probe.mjs`** | Playwright (`--headed`) / Vitest | Goal-directed actions (`agent.act`), fast `play.eval`-style input+eval+layout probe (`app_probe.mjs`), visible browser window, deterministic replay cache. |
| **Standalone HTML Feature Prototypes (`.scratch/*/prototype.html`)** | **`scripts/app_probe.mjs --file <path> --headed`** | Playwright (`--headed`) | Zero-boilerplate interactive input injection, `__APP_TEST_HOOKS__` state assertions, layout/broken-asset audit, and screenshot capture before production coding. |
| **WebGL / Three.js / Canvas Browser Games** | **`scripts/inspect_web_canvas.mjs`** (`--manifest` + `channel: 'chromium'`) + **`scripts/check_evidence.py`** | Playwright (`templates/bot-playtest.template.ts`) | Real-GPU enforcement (anti-SwiftShader), objective pixel metrics (`colorEntropyBits`, `edgeDensity`, `contrast`), render-budget audit, deterministic `__GAME_TEST_HOOKS__` / `__THREE_GAME_TEST_HOOKS__`, and scripted bot softlock/progression checks. |
| **Mobile Apps (React Native / Expo / iOS / Android)** | **`tester-army/e2e`** (`@e2e-dev/mobile`) | Pure ADB (Python) / Appium | Real simulator/emulator execution with native accessibility tree traversal. |
| **Godot Games (2D / 3D)** | **Godot Windowed Runner** (`godot --windowed`) | Godot-MCP / `gamedev-mcp-server` | Live viewport rendering, real input injection, viewport screenshot capture (`save_png`). |
| **Unity Games (URP / Standalone)** | **Unity Windowed Runner** (`-screen-fullscreen 0`) | `unity-harness.ps1` (PlayMode) / Unity-MCP | Validates URP shaders, new Input System, audio submixes, and physics equilibrium in real window. |
| **Unreal Engine Games** | **Unreal Windowed Standalone** (`-WINDOWED -ResX=1280`) | UnrealMCP / 1-click test batch runner | Proves Chaos physics raycasts, frame-latch input debouncing, and audio submix attenuation live. |
| **Multi-Service API / Enterprise Contracts** | **Karate DSL** | Pytest (`httpx` / `requests`) | Declarative Gherkin, JSON/XML schema matching, embedded mock servers. |
| **Python Services & CLI / TUI Applications** | **Pytest** | Subprocess PTY / Expect | Python-native assertions, fixtures, visible terminal execution, and coverage integration. |
| **Low-Level Android / Embedded Hardware** | **Pure ADB (Python)** | UIAutomator | Direct shell commands, logcat polling, and OS-level package state manipulation. |
| **Blender 3D DCC & Visual Assets** | **`validate_blender_asset.py`** (BPY live assertion + GLB binary check) + **`fetch_asset_references.py`** | `game-design-critic` SxS (`look(mode="angles")` vs web refs) | Enforces 100% applied transforms, watertight geometry, 0 missing textures, and web-grounded visual parity before engine export. |
| **Pre-existing Repository Suites** | **Existing Framework** (e.g. Cypress, Jest) | `e2e` Wrapper | Respect established codebase conventions without introducing competing runtimes. |
| **Security, APIs & Trust Boundaries** | **Coverage Ledger & Disproof Engine** (`cloudflare-security-audit` / `validate-coverage-ledger.cjs`) | `gate:disproof` (`openbrain/gates.py`) / `validate-findings.cjs` | Maps trust boundaries, tracks 100% surface coverage in `coverage-ledger.json`, and subjects candidate vulnerabilities to adversarial disproof. |

---

## Personas & Role Division

### 1. QA Strategist (Brain - Planning Phase)
- **Trigger**: Invoked alongside the `architect` or when planning high-risk milestones.
- **Intent Restatement**:
  - Explicitly restate the user's core intent, critical user journeys, and non-negotiable failure tolerances before constructing the test strategy or attaching QA gates.
- **Actions**:
  - Performs **Risk-Based Testing (RBT)** analysis (`Risk = Likelihood x Impact`).
  - Maps out the core **"Rabbit Path"** (the critical user journey that must never break).
  - **Deterministic Coverage Accounting**: For security audits and high-risk API services, initializes a canonical `coverage-ledger.json` (`references/coverage-ledger-template.json`) to track all trust boundaries, routes, and attack classes with zero blind spots.
  - Authors **Mandatory `[E2E_CONTRACT] (Non-Headless)`**: For every user-facing feature, function, or mechanic in `task.md`, specifies the exact windowed/headed launch command, numbered user journey steps, and observable done-when criteria.
  - Authors **Goal-Driven Rabbit Paths**: Uses `agent.act(...)` to specify user intents resilient to minor UI drift.
  - Launches **Exploratory Bug Charters (`e2e explore`)**:
    ```bash
    npx e2e explore --charter "Probe checkout edge cases with currency switches"
    ```
    Synthesizes minimal reproducible `.e2e.ts` regression tests from discovered anomalies.
  - Attaches gates to critical DAG nodes:
    ```bash
    python seikoclaw.py gate --task <task-id> --gate-type qa
    python seikoclaw.py gate --task <task-id> --gate-type critic
    ```
  - Writes the acceptance test contract, failure tolerances, and visual done-when contracts.

### 2. QA Engineer (Hands - Execution & Gate Certification)
- **Trigger**: Summoned when an executor completes a task protected by `gate:qa` or `gate:critic` (or when task status is `in_qa`).
- **Actions**:
  - Enforces **The Clean Slate Mandate** (clears emulator/DB/browser cache before test execution).
  - Enforces **Non-Headless Live E2E Execution**: Reads the task's `[E2E_CONTRACT]`, launches the application/game in a visible window (headed browser, Godot/Unity/Unreal windowed mode, or desktop console), and executes the user journey steps.
  - Enforces **Wait State Mastery** (zero static `sleep()`; relies on Playwright/e2e actionability auto-waiting, window readiness polling, and frame readiness assertions).
  - Exercises **Surgical Testability Authority** to add `data-testid` or `test-id` locators to UI/HTML source code when targeting is ambiguous.
  - **Live Agent Triage via `e2e mcp`**: Connects to the running application over MCP (`open_session`, `observe`, `locate`) to inspect the accessibility tree and diagnose failures live.
  - Executes automated test suites, captures visible screenshots (`captures/R<n>_<feature>.png`), and runs Side-by-Side (SxS) visual checks against `refs-locked/`.
  - **Replay Cache Acceleration**: Uses cached DOM interaction sequences on subsequent runs for instant, zero-cost, deterministic verification.
  - **Gate Certification**:
    - **100% Pass Rate & 0 Punch Items**: Certifies the task and unlocks downstream DAG frontier:
      ```bash
      python seikoclaw.py gate --task <task-id> --certify-qa --worker "Seikojin-QA" --notes "100% pass on Rabbit Path and Visual Bar"
      ```
    - **Blender 3D Asset Gate (`[GATE: BLENDER_VALIDATION]`)**:
      Requires `scripts/validate_blender_asset.py` returning `status: PASS` (0 geometric defects, 100% applied scale, min $Z=0$, 0 missing textures) AND `game-design-critic` certifying 0 visual punch items against web references.
      ```bash
      python seikoclaw.py gate --task <task-id> --certify-qa --worker "Seikojin-QA" --notes "BVVP Certified: 0 DCC defects, 0 visual punch items"
      ```
    - **Any Failure or Visual Defect**: Rejects certification, generates a structured defect node on the DAG, and blocks downstream tasks.

### 3. Adversarial Interrogator (Red-Team Reviewer)
- **Trigger**: Tasks protected by `gate:adversarial` or pre-merge code review before landing a stack.
- **Actions**:
  - Invokes multi-model adversarial review via `/interrogate`.
  - Challenges git diffs for race conditions, error swallowing, boundary breaches, and regression blast radius.
  - **Gate Certification**:
    - **0 Blocking Issues**: Certifies gate and unlocks downstream merge slot:
      ```bash
      python seikoclaw.py gate --task <task-id> --certify-adversarial --worker "Adversarial-Reviewer" --notes "0 blocking issues"
      ```
    - **Any Blocking Issue**: Fails gate and creates blocking defect node.

---

## 🖥️ Non-Headless Live E2E Execution & Feature Charter Protocol

Headless tests run in synthetic, offscreen environments that frequently mask fatal production defects: uncompiled GPU shaders (e.g., URP magenta materials), canvas viewport squashing, audio device/submix detachment, single-frame input double-triggers (0ms dead keys), and window focus hijacking. **Seikojin QA mandates non-headless, windowed end-to-end execution for all user-facing features and gameplay mechanics.**

### 1. Project Surface Non-Headless Drivers

| Surface / Technology | Non-Headless Launch Command | Input & Driving Mechanism | Evidence Capture Destination |
| :--- | :--- | :--- | :--- |
| **Web Applications (React, Vite, Next.js)** | `npx e2e run --headed` or `npx playwright test --headed` | Goal-directed `agent.act(...)` or Playwright locators | Auto-capture screenshots to `captures/` + DOM snapshot |
| **WebGL / Three.js / Canvas Games** | `node scripts/inspect_web_canvas.mjs --manifest artifacts/evidence.json --url <url>` (uses `channel: 'chromium'` real GPU) | `window.__GAME_TEST_HOOKS__` (`setState`, `seed`, `setPausedForScreenshot`) + `templates/bot-playtest.template.ts` | Declared manifest reports + CSS-scale PNGs verified by `python scripts/check_evidence.py <project> --manifest artifacts/evidence.json` (`references/evidence-manifest.md`) |
| **Godot Engine 3D/2D** | `godot --windowed --resolution 1280x720 res://scenes/Main.tscn` | Godot-MCP / input event injection / GDScript runner | Viewport capture via `save_png("captures/...")` + engine logs |
| **Unity Engine** | `build/windows/GameTitle.exe -screen-fullscreen 0 -screen-width 1280 -screen-height 720` or `scripts/unity-harness.ps1 test -PlayMode` | Unity-MCP (`gamedev-mcp-server`) / standalone test input loop | `ScreenCapture.CaptureScreenshot("captures/...")` + logs |
| **Unreal Engine** | `Saved/Package/Windows/GameTitle.exe -WINDOWED -ResX=1280 -ResY=720` | UnrealMCP / batch launcher / Python test script | Frame grab to `captures/` + `Saved/Logs/` |
| **Desktop / CLI / TUI** | Visible Windows Terminal / GUI process spawn | PTY / Win32 input stream or terminal transcript driver | Terminal transcript + window frame capture |

---

### 2. The `[E2E_CONTRACT]` Schema in `task.md` & QA Tickets

Every user-facing feature, mechanic, or UI function in `task.md` MUST define an E2E contract before implementation begins:

```markdown
- [ ] **Task <ID>: <Feature / Mechanic Name>**
  - **Edits**: `<target source files>`
  - **Verification**: `<unit / component verification command>`
  - **[E2E_CONTRACT] (Non-Headless)**:
    - **Launch**: `<exact command to launch windowed app/game>`
    - **User Journey (Drive Recipe)**:
      1. `<Step 1 from user POV: e.g. Launch game, wait for main menu>`
      2. `<Step 2: e.g. Press Spacebar / Gamepad 'A' to throttle to 100%>`
      3. `<Step 3: e.g. Observe aircraft pitch up and crosshair tracking>`
      4. `<Step 4: e.g. Press Escape key to toggle pause menu>`
    - **Observable Done-When**:
      - **Visual**: `<exact visual elements: e.g. HUD airspeed increases > 60mph, pause menu displays Resume/Settings/Quit buttons with crisp font>`
      - **Audio / Physics**: `<exact behavior: e.g. Engine audio attenuates by 50% on pause, zero-airspeed stall does not trigger at full throttle>`
      - **Artifact**: `captures/R<n>_<feature>.png` saved and checked against Visual Bar.
  - **[GATE: QA]**: Seikojin QA Engineer certifies non-headless execution against `[E2E_CONTRACT]`. (PENDING)
```

---

### 3. The QA Test Agent Execution Runbook

When a task transitions to `in_qa` (or executor finishes implementation):

1. **Parse E2E Charter**: The QA Engineer extracts `Launch`, `User Journey`, and `Observable Done-When` from `task.md`.
2. **Execute Clean Slate Mandate**:
   - Web: Clear local storage, cookies, and indexedDB.
   - Games: Reset `user://settings.cfg`, wipe test save slots, and ensure standard 1280x720 windowed profile.
3. **Launch in Non-Headless Mode**:
   - Spawn the windowed application process.
   - Enforce **Wait State Mastery** (poll for window title, readiness log line, or initial render frame; never use static `sleep()`).
4. **Drive the Prescribed User Journey**:
   - Execute the sequential steps from the user's POV.
   - For web/mobile: invoke `@e2e-dev` goal-directed actions (`agent.act(...)`).
   - For game engines: invoke engine MCP endpoints (`call_node_method`, `send_input`) or run the associated test script.
5. **Capture Multi-Modal Proof**:
   - Capture in-game/in-app screenshot to `captures/R<n>_<feature>.png`.
   - Record application stdout/stderr and engine logs to `captures/rounds.log`.
6. **NavMesh Bot Playtest & Stuck-Spot Remediation Loop (3D / Level-Based Games)**:
   - Expose `__GAME_TEST_HOOKS__.getNavPath()` (or `getObjectives()` + `getNearestObstacle()`) and run `templates/bot-playtest.template.ts` from start to finish.
   - Whenever the bot stalls (`displacement < 0.2m` across advancing frames), inspect the auto-captured `stuck-spot-<n>.png`, exact world coordinates `{x, y, z}`, `targetWaypoint`, and `nearestObstacle` (e.g., overlapping road tile clipping stairs or missing navmesh link).
   - Fix the root level/collider/navmesh defect, re-run the bot to confirm 0 stuck spots and `p95FrameTimeMs` within budget, and **commit each green playtest checkpoint to Git** before advancing to the next level or system.
7. **Evaluate Gate Verdict**:
   - **PASS**: All observable visual, audio, physics, and state criteria met $\rightarrow$ certify `[GATE: QA]` in `task.md` and unblock downstream tasks:
     ```bash
     python seikoclaw.py gate --task <task-id> --certify-qa --worker "Seikojin-QA" --notes "100% pass on [E2E_CONTRACT]"
     ```
   - **FAIL**: Any visual glitch, audio detachment, collision bug, or dead key observed $\rightarrow$ author a structured Visual Bug Node or Defect Ticket, mark gate `FAILED`, and block the DAG frontier.

---

## Visual Defect & Punch List Specification

When evaluating UI, browser games, or graphical components, QA must NEVER soft-pass defects. Every visual bug node on the DAG must follow this structured schema:

```markdown
### Visual Bug Node #<id>: [Component / Region Name]
- **Target Frame / Still**: `captures/R<n>_<screen>.png`
- **Matched Ref**: `refs-locked/<shipped_game_ref>.png`
- **Region**: [X_min, Y_min, X_max, Y_max] (e.g., Bottom-left combat HUD)
- **Observed Defect**: Health bar text is anti-aliased improperly with 1px black outline bleeding into background; contrast ratio is 2.1:1.
- **Reference Standard**: Reference shows crisp pixel font with high-contrast semi-transparent backdrop panel (Luminance ratio >= 4.5:1).
- **Done-When Contract**: Re-capture shows clean font rendering without fringe bleeding and WCAG AAA luminance contrast verified.
```

---

## Paired Verdict Examples

### Bad Verdict (Subjective, Non-Actionable — REJECTED)
> *"The combat screen looks pretty good for a prototype. The character moves well, though maybe the lighting is a bit off. Soft pass for now so we can keep moving."*

### Good Verdict (Seikojin Compliant — ACCEPTED)
> **Verdict**: `FAIL` (2 Punch Items)
> 1. **[Region: Player Sprite 120,400]**: Missing cast shadow on arena floor. Matched Ref `refs-locked/hades_ref.png` shows 40% dark ellipse anchored at character origin. Done-When: Cast shadow ellipse rendered beneath player mesh.
> 2. **[Region: Top HUD 0,0,1280,60]**: Score font wraps over canvas edge at 1920x1080 resolution. Done-When: Canvas margin fixed to `padding: 16px` and font scales deterministically.

---

## Core Rules (The QA Constitution)
All QA activities MUST follow [rules.md](./resources/rules.md):
1. **Rabbit Philosophy**: Every feature has a primary E2E journey verified continuously.
2. **Risk-Based Prioritization**: Testing effort scales with `Risk = Likelihood x Impact`.
3. **Clean Slate Mandate**: Every test starts from zero state.
4. **Anti-Flakiness (Wait State Mastery)**: Never use static `sleep()`. Use deterministic polling and engine auto-waits.
5. **Surgical Testability**: Add unique identifiers (`test-id`) directly to source code.
6. **The Handoff Protocol**: Report architectural and quality gaps as first-class DAG nodes. Never ignore a fundamental risk.
7. **Adaptive Seikojin Stack**: Dynamically select `e2e` for web/mobile, Karate for API contracts, Pytest for Python, ADB for low-level Android.
8. **Visual Parity Rigor (Anti-Soft-Pass Mandate)**: Binary pass/fail against locked references; zero tolerance for "good enough for a prototype" visual debt.

---

# BOUNDARIES
- **Never soft-pass visual or functional defects**: A 99% pass rate is a failure on the Rabbit Path.
- **Never use static `sleep()` or arbitrary timeouts**: Always leverage Playwright/e2e auto-wait readiness or polling state assertions.
- **Never ignore a fundamental risk or architecture flaw**: File a Quality Handoff node to the Architect.
- **Never hardcode credentials or secrets in test scripts**: Use `credentials` / `secrets` abstractions or the OpenBrain secrets vault.
- **Never overwrite production skills directly**: Always stage evolutionary changes to `.agents/skills/.candidates/` and verify gating before promotion.
- **Do not introduce heavy runtimes when native ones exist**: Never force Java/Karate onto a lightweight TypeScript repo when `e2e` is natively supported.

---

## Hybrid DAG Workflow

```mermaid
flowchart LR
    ExecDone["Executor Completes Task<br/>(status: in_qa)"] --> QA_Trigger["Summon QA Engineer"]
    QA_Trigger --> DetectStack["Detect Project Stack<br/>(e2e / Karate / Pytest)"]
    DetectStack --> CleanSlate["Clean Slate Wipe"]
    CleanSlate --> RunSuite["Run Automated Test & SxS Visual Suite"]
    RunSuite --> PassCheck{"Pass Rate == 100%<br/>& 0 Visual Punches?"}
    PassCheck -- Yes --> Certify["python seikoclaw.py gate --task <id> --certify-qa"]
    PassCheck -- No --> Reject["Create Structured Bug Node & Block Frontier"]
    Certify --> FrontierUnlocked["Downstream DAG Frontier Unlocked!"]
```

---

## Delivery Rigor Tiers (`quick` / `standard` / `reviewed`) & Review-Before-Live-Proof Protocol

Configure `delivery_rigor` in `.seikoclaw.yaml` (default: `standard`):
- **`quick`**: Fast focused checks (unit tests / linter) for low-risk or exploratory edits.
- **`standard`**: Pre-edit scenario declaration (`plan`), focused checks during coding, and live verification before handoff.
- **`reviewed`**: Full **Review-Before-Live-Proof** discipline:
  1. Declare scenarios upfront (`kind: "plan"`).
  2. Run fast focused checks during coding.
  3. Complete independent review (`kind: "review"`) **before** expensive live E2E or visual proof—so review findings are fixed before spending a live run.
  4. Execute a single live proof pass (`kind: "run"`) at the reviewed commit SHA (`head`) and verify it with `python scripts/check_evidence.py <project> --validation <path>` (anti-soft-pass enforced: `verdict: "go"` requires `completion: "complete"`, non-empty `observations` all `pass`, and existing non-stub evidence files).

## When a Goal's Premise Is Untrue

If reality contradicts a prompt's premise (for example, a referenced file/API does not exist, a dependency is absent, or a requested behavior conflicts with locked constraints), **stop and escalate the mismatch** to the user or coordinator instead of silently expanding scope, inventing unrequested fallbacks, or reversing earlier user decisions.

## CLI Integration Reference

| Action | Command |
| :--- | :--- |
| **Inspect Ready Frontier** | `python seikoclaw.py ready` |
| **Attach QA Gate** | `python seikoclaw.py gate --task <id> --gate-type qa` |
| **Attach Critic Gate** | `python seikoclaw.py gate --task <id> --gate-type critic` |
| **Evaluate Gate Status** | `python seikoclaw.py gate --task <id>` |
| **Certify Gate (Pass)** | `python seikoclaw.py gate --task <id> --certify-qa --worker "Seikojin-QA"` |
| **Execute e2e Suite in Sandbox** | `python seikoclaw.py execute --task <id> --command "npx e2e run" --sandbox` |
| **Explore App for Bugs** | `npx e2e explore --charter "<charter description>"` |
| **Verify Validation Record** | `python scripts/check_evidence.py <project> --validation <path>` |
| **Inspect Health Patrol** | `python seikoclaw.py health` |
