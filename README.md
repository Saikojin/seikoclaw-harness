# SeikoClaw: Agentic Coding Harness

**SeikoClaw** is a modular framework for building AI-native development environments. It pairs a curated, high-signal library of developer and game-dev agent skills with **OpenBrain**, a lightweight Python sidecar that provides persistent memory, task dependency graphs with deterministic gating, declarative execution playbooks, execution security guardrails, and cross-project history synchronization.

---

## Live Showcase & A/B Case Study (`RawExerMart` vs. `ClawExerMart`)

Compare how an AI agent codes from the exact same prompt **without** vs. **with** the SeikoClaw Harness:

- **Interactive GitHub Pages Showcase & Split-Screen Sandbox**: [`https://saikojin.github.io/seikoclaw-harness/`](https://saikojin.github.io/seikoclaw-harness/) ([open in Story view](https://saikojin.github.io/seikoclaw-harness/?view=story) | [Executive view](https://saikojin.github.io/seikoclaw-harness/?view=executive))
- **The Harness Story Odyssey & Back of the Book**: [`docs/HARNESS_STORY.md`](docs/HARNESS_STORY.md) ([standalone reader](https://saikojin.github.io/seikoclaw-harness/story.html))
- **Executive Story (3-Minute C-Suite One-Pager)**: [`docs/EXECUTIVE_STORY.md`](docs/EXECUTIVE_STORY.md)
- **Play Live `ClawExerMart` (With SeikoClaw Harness)**: [`https://saikojin.github.io/seikoclaw-harness/demos/clawexermart/index.html`](https://saikojin.github.io/seikoclaw-harness/demos/clawexermart/index.html) ([launch in `break-ui` worst-case stress mode](https://saikojin.github.io/seikoclaw-harness/demos/clawexermart/index.html?data=worst))
- **Play Live `RawExerMart` (Control Group Without Harness)**: [`https://saikojin.github.io/seikoclaw-harness/demos/rawexermart/index.html`](https://saikojin.github.io/seikoclaw-harness/demos/rawexermart/index.html)
- **Full Forensic Report & 12-Dimension Chart**: [`docs/EXERMART_CASE_STUDY.md`](docs/EXERMART_CASE_STUDY.md)
- **Source Repositories**: [`Saikojin/ClawExerMart`](https://github.com/Saikojin/ClawExerMart) vs. [`Saikojin/RawExerMart`](https://github.com/Saikojin/RawExerMart)

---

## 🎯 Highlights

- **24 First-Principle Engineering Directives**: Enforces zero-slop code hygiene, minimal diffs, boundary discipline, root-cause debugging, and empirical verification (`.agents/rules/principles.md`).
- **Tier 2 Skill Routing, Collision & Link Integrity Evals**: Automated frontmatter linting, cross-skill reference/link integrity checks (`--check-links`), pairwise vocabulary collision detection, and canonical utterance routing benchmark (`evals/routing/`, `python seikoclaw.py eval-skills`, `scripts/eval_skill_routing.py`).
- **Production Reference Checklists & Spec Standards**: Industry-grade standards for Core Web Vitals (`performance-checklist`), WCAG 2.1 AA (`accessibility-checklist`), Definition of Done, testing patterns (`references/`), and 5-stage document evaluation rubrics (`references/standards/`).
- **Declarative Execution Playbooks**: Standard operating procedures (`bug-fix`, `feature`, `spec-driven`, `hillclimb`, `refactoring`, `visual-parity`, `shipping`) that auto-expand into sequential DAG wisps with blocking verification gates.
- **Spec-Driven Review & Adversarial QA Gating**: 5-stage isolated Goldfish spec review (`/spec-review`, `gate:spec_review`) and multi-model red-team review (`/interrogate`) paired with **Seikojin QA** Risk-Based Testing (100% stable pass mandate, zero visual punches).
- **Persistent Decision Trails & Vector Memory**: Ingests and vector-indexes structured TSV decision trails (`/show-me-your-work`) into SQLite and ChromaDB alongside conversation turns.
- **Cross-Harness Export & Namespace-Isolated Ingestion**: Export canonical skills to Claude, Codex, Pi, or Antigravity, or ingest external skill packs with namespace protection (`python seikoclaw.py import-skills`).
- **P0 Safety Guarantees**: Non-destructive defaults. Skill evolution stages candidates to `.agents/skills/.candidates/` instead of overwriting production files.
- **Pre-Execution Guardrails**: Cross-platform POSIX and PowerShell pre-exec safety hooks that intercept catastrophic shell commands (`rm -rf /`, `curl | bash`, forced git pushes) before execution.
- **Game Forge**: An autonomous end-to-end game creation pipeline from Socratic design critiques and GDDs to zero-install HTML5 Canvas playable prototypes.
- **Poly Haven CC0 Asset Pipeline**: Automated search, metadata inspection, and downloading of CC0 textures, HDRIs, and models with strict 2K resolution default gating and multi-engine adapters for Godot, Unity, Unreal, and Blender (`scripts/polyhaven.py`, `polyhaven-assets`).
- **Effigy Offline Neural Asset Foundry**: Local GPU 2D/3D asset creation pipeline bridging TRELLIS.2 / Pixal3D neural mesh synthesis, automated topology repair, PBR texture baking, 52-joint humanoid and creature rigging, neural skinning, motion retargeting (CC0 / Kimodo), and 2D pixel-art sprite sheet projection via Effigy MCP and LLMWorkbench prompt expansion.
- **Top-Down Pixel Architecture Studio**: Zero-dependency procedural 3D-to-2D architectural foundry (`topdown-pixel-architecture`, `scripts/topdown_architecture.py`) generating multi-directional pixel art building spritesheets, embedded metadata recipes, and native Godot 2D prefabs (`.tscn`) with foundation collision and roof occlusion in 0.3s on CPU, paired with Blender 4×4 atlas baking (`scripts/bake_topdown_atlas.py`).
- **Gameplay Atlas Offline Intelligence**: High-performance local SQLite FTS5 database and CLI query lever (`scripts/gameplay_atlas.py`, `gameplay-atlas`) indexing 280 structured game mechanics across 28 systems, complete with 4-stage core loops, player dilemmas, tunable parameters, shipped game cases, and Stage B micro-slice prototyping recipes.
- **Three.js Production Vertical & AAA VFX Starter Kit**: Full browser-3D production suite (`gamedev-threejs-gameplay`, `gamedev-threejs-graphics`, `gamedev-threejs-vfx`, `gamedev-threejs-debug`) featuring a Vite/TypeScript starter scaffold (`create_threejs_game.py`), Rapier physics selection guide, `onBeforeCompile` / `RoomEnvironment` / `HalfFloatType` bloom shader cookbook, calibrated 10-category visual scorecard with anchor screenshots, WebGL failure triage matrix, and a drop-in strict-TypeScript `vfx-kit/` (5-beat choreography, anti-circle 3D topologies, 2-pass `DepthTexture` soft particles, `ImpactPostPass`).
- **WebGL / Canvas Real-GPU QA & Evidence Manifest Gate**: Executable browser-game verification (`scripts/inspect_web_canvas.mjs`, `scripts/check_evidence.py`, `references/evidence-manifest.md`, `templates/bot-playtest.template.ts`) enforcing real Chromium GPU rendering (`channel: 'chromium'` + SwiftShader detection), objective pixel metrics (`colorEntropyBits`, `edgeDensity`, `luminance.contrast`), desktop/mobile render-budget audits, deterministic test hooks, and scripted Playwright softlock/progression bots.
- **Local-First & Gemini-First Asset Routing, 3D QA & Recovery**: Zero-extra-key asset routing (`references/asset-recovery-and-routing.md`, `scripts/probe_asset_credentials.py`) defaulting to local `llmworkbench` prompt expansion, local Effigy GPU / Blender MCP / Poly Haven CC0 3D pipelines, Gemini subscription 2D generation, and Web Audio synthesis — enhanced with 3-way 3D topology routing (`composed` / `nested` / `surface`), an 8-class failure-recovery matrix, explicit paid-cloud spend confirmation gating, 5-view axis-labelled 3D Orientation Review, and deterministic GLB/BPY winding & chirality validation (`scripts/validate_blender_asset.py`).
- **Vibe-Motion CPU Parametric Rigging & Motion Sidecar**: Offline zero-GPU kinematic solver (`sidecars/vibe-motion/`, `scripts/vibe_motion.py`, `vibe-motion` skill) compiling compact JSON motion programs into BVH and animated GLB clips with `vibe_report.json` / `skin_report.json` QA reports across humanoid, multiped, winged, axial, and mechanical morphologies.
- **Game CG Director, Mechanic Contracts & Camera/VFX Standards**: Schema-validated cutscene/trailer prompt director (`game-cg-director` supporting `veo`, `h3`, `seedance` across `T2VA`/`I2VA`/`FL2VA`/`Ref2VA`), unidirectional `UI → Mechanic` contract standard (`references/mechanic-contract.md`), genre JSON UI layout templates (`action_rpg.json`, `rts.json`), Camera View 2.0 schema (`camera-view.schema.json`) with optional canvas framing checks (`inspect_web_canvas.mjs`), and UE5/Unity stylized VFX layer & dry-run socket-binding guardrails.
- **Cloudflare Security Audit & Adversarial Disproof Engine**: Ingested defensive vulnerability hunting pipeline (`.agents/skills/cloudflare-security-audit/`), multi-phase declarative playbook (`security-audit`), deterministic coverage ledgers (`coverage-ledger.json`), and isolated falsification gating (`gate:disproof` in `openbrain/gates.py`) to mathematically eradicate hallucinated security alerts.
- **Floorplan Interactive Codebase Mapper & Pre-Code PRD Blueprints**: Ingested zero-dependency offline architecture mapper (`.agents/skills/floorplan/`) producing zoomable plain-English ELK maps (`floorplan/index.html`) with multi-repo HTTP request-to-endpoint tracing, Screen-to-DB vertical slices, Recent Work diff boards, and pre-code PRD Blueprints with automatic Design Review checks. Complements Graphify (agent AST index) and `/how` (chat walkthroughs).
- **OpenBrain Boundary Secret Scrubber & Zero-Token Pre-Flight Health**: High-precision secret scrubber (`openbrain/secret_scrubber.py`) automatically masks leaked credentials before SQLite/ChromaDB persistence in `MemoryEngine` (while excluding hashes, encrypted ciphertexts, ULIDs, and placeholders), paired with a fast zero-token static pre-flight check (`scripts/preflight_health.py`, `seikoclaw.py preflight`) covering secrets, `NEXT_PUBLIC_`/`VITE_` leaks, Supabase RLS, Firebase rules, unverified Stripe webhooks, wildcard CORS + credentials, oversized files, and explicit "What Was Checked" loud gap reporting.
- **Supply-Chain Tripwires & SHA-256 Release Checksums**: Deterministic supply-chain auditor (`scripts/supply_chain_audit.py`) wired into `import-skills` (blocking undeclared hooks/MCP manifests, pipe-to-shell commands, obfuscated base64 payloads, and unexpected binaries unless `--allow-unsafe` is passed), pinned vendored asset SHA-256 verification, and `CHECKSUMS.txt` release integrity checking (`scripts/checksums.py`, `seikoclaw.py doctor --verify-checksums`, `tests/test_supply_chain.py`).
- **Obsidian & Knowledge Vault Tooling**: Complete suite for local-first knowledge management and open standards (`.md`, `.canvas`, `.base`), desktop IPC (`obsidian-cli`), virtual tabletop (`obsidian-atlas-vtt`), and token-efficient web-to-note pipelines (`defuddle`, `knap`).

---

## 📂 Repository Structure

```text
.
├── .agents/
│   ├── hooks/             # Security pre-exec guards & session-start routing
│   ├── rules/             # 24 First Principles & Graphify rules
│   ├── skills/            # Modular capability definitions (286+ canonical, floorplan, gamedev, Three.js, VFX/CG, motion, and bld-* skills)
│   │   └── .candidates/   # Staged evolutionary skill candidates
│   └── workflows/         # Procedural guides (Architect, Shipper, etc.)
├── data/                  # Offline datasets & SQLite indexes (Gameplay Atlas DB & raw cache)
├── docs/                  # GitHub Pages Interactive Showcase & Architecture Docs
│   ├── index.html         # Interactive A/B Showcase (Executive Story + Engineering Audit)
│   ├── EXECUTIVE_STORY.md # 3-minute C-suite narrative one-pager
│   ├── demos/             # Embedded static builds of ClawExerMart & RawExerMart
│   └── assets/exermart/   # Non-headless visual verification captures (R1..R7)
├── evals/                 # Benchmark routing evaluation datasets
│   └── routing/           # Canonical utterance test suites
├── openbrain/             # Context Persistence & Sidecar Engine
│   ├── schema.sql         # Unified SQLite database schema
│   ├── memory_engine.py   # Tiered memory store, vector search, boundary secret scrubbing & decision trails
│   ├── secret_scrubber.py # Zero-dependency high-precision secret detector & mask_secrets() scrubber
│   ├── playbooks.py       # Declarative engineering playbooks
│   ├── task_graph.py      # Dependency DAG, playbook expansion & frontier
│   ├── gates.py           # QA, adversarial interrogation & human sign-off gates
│   ├── history_sync.py    # Per-conversation transcript synchronization
│   ├── vault.py           # Encrypted secrets store (AES-GCM)
│   └── watchdog.py        # Loop health patrol & circuit breaker
├── references/            # Production standards (CWV, a11y, DoD, Testing patterns, Evidence Manifest, Mechanic Contract, Local-First Asset Routing)
├── scripts/               # Eval runners, pre-flight health, supply-chain auditor, checksums, WebGL inspector, evidence verifier, 3D validator & skill exporters
├── sidecars/              # Local sidecars (`parametric-topdown-pixel-architecture`, `vibe-motion` CPU rigging/motion solver)
├── templates/             # Task, project vision & Playwright bot-playtest templates
├── tests/                 # Subsystem verification & supply-chain tripwire test suite
├── CHECKSUMS.txt          # SHA-256 integrity manifest of core harness execution surfaces
├── CREDITS.md             # Upstream authors & attribution
├── seikoclaw.py           # Management CLI & autonomous execution engine
└── .seikoclaw.yaml.example # Optional workspace configuration template
```

---

## 🩺 System Diagnostics (`seikoclaw doctor`)

Verify all sidecar subsystems, databases, and safety guards on your machine with a single command:
```bash
python seikoclaw.py doctor
```

---

## 🚀 Core CLI Commands

### 1. Declarative Task Creation with Playbooks
Create a task and auto-expand it into sequential DAG steps with blocking gates:
```bash
# Create bug-fix task (expands to: repro -> root cause -> fix -> verify -> blast radius -> deslop)
python seikoclaw.py task --title "Fix login session drift" --playbook bug-fix

# Create spec-driven development task (expands to: concept brief -> draft spec -> 5-stage review gate -> triage -> architect -> tdd -> qa)
python seikoclaw.py task --title "Multi-Tenant Storage Partitioning" --playbook spec-driven

# Create metric hillclimb optimization task
python seikoclaw.py task --title "Optimize vector query latency" --playbook hillclimb

# Create defensive security audit task (expands to: recon -> hunt -> disproof gate -> output validation -> record verification -> report)
python seikoclaw.py task --title "Audit Authentication & MCP Bridges" --playbook security-audit
```

### 2. Task Execution & Sandboxing
Execute commands within an isolated, git-backed sandbox branch. Review the branch directly, or pass `--auto-merge` to merge on success:
```bash
# Execute task in sandbox branch (leaves branch checked out for review)
python seikoclaw.py execute --task "sc-101" --command "pytest tests/" --sandbox

# Auto-merge sandbox branch back to main on verification success
python seikoclaw.py execute --task "sc-101" --command "pytest tests/" --verify "pytest tests/" --sandbox --auto-merge
```

### 3. QA & Adversarial Gate Certification
Certify gates to unlock downstream ready frontier tasks:
```bash
# Certify Seikojin QA gate (100% pass mandate on Rabbit Path)
python seikoclaw.py gate --task "sc-101.5" --certify-qa --worker "Seikojin-QA"

# Certify 5-stage isolated spec review gate (/spec-review)
python seikoclaw.py gate --task "sc-101.3" --certify-spec-review --spec "docs/designs/storage.md" --worker "Goldfish-Synthesizer"

# Certify Adversarial Interrogation gate (multi-model red team)
python seikoclaw.py gate --task "sc-101.6" --certify-adversarial --worker "Adversarial-Reviewer"

# Certify Adversarial Disproof gate (confirm candidate surviving active falsification)
python seikoclaw.py gate --task "sc-101.3" --certify-disproof --worker "Adversarial-Disproof-Verifier"
```

### 4. Cross-Harness Skill Export & Ingestion
Export and symlink skills for Claude Code, Codex, Pi, or Antigravity, or ingest external skill packs with namespace protection:
```bash
# Export skills to standard shared agents location
python seikoclaw.py export-skills --harness agents

# Symlink skills to Claude Code
python seikoclaw.py export-skills --harness claude --symlink

# Ingest external skill pack into SeikoClaw with namespace protection
python seikoclaw.py import-skills --source ../agent-skills --namespace addy

# Compile modular Antigravity (AGY) plugin suite into sibling SeikoAGY repo (keeps this repo platform-agnostic)
python seikoclaw.py build-agy-plugin --out ../SeikoAGY --init-git

# Optional: build unified single plugin or also install selected packs locally into ~/.gemini/config/plugins/
python seikoclaw.py build-agy-plugin --out ../SeikoAGY --install --packs core,gamedev
python seikoclaw.py build-agy-plugin --out ../SeikoAGY-Full --profile full
```

### 5. Deterministic Skill Routing, Link Integrity & Collision Evaluation
Validate frontmatter, check local/sibling reference links, detect vocabulary collisions, and run benchmark routing tests:
```bash
# Run deterministic Tier 2 skill catalog evaluation
python seikoclaw.py eval-skills

# Run frontmatter, broken-link, and vocabulary collision checks directly
python scripts/eval_skill_routing.py --check-lint --check-links --detect-collisions
```

### 6. Memory & Decision Trail Querying
Search across past developer actions, transcripts, and architectural decision trails:
```bash
python seikoclaw.py memory --query "why was sqlite chosen over postgres"
```

### 7. Gameplay Atlas Mechanics Lookup & Prototyping Recipes
Query the offline SQLite FTS5 database of 280 game mechanics across 28 systems:
```bash
# Full-text search with optional system or tag filtering
python scripts/gameplay_atlas.py search "stamina" --system combat

# Inspect complete mechanic card (rules, loop, dilemmas, parameters, shipped cases)
python scripts/gameplay_atlas.py get combat-stamina-budget

# Extract Stage B micro-slice rapid prototyping recipe (firstStep, pitfall, test criteria)
python scripts/gameplay_atlas.py prototype-recipe automation-belt-routing

# Explore cross-system mechanic combinations & shipped game references
python scripts/gameplay_atlas.py combine combat farming
python scripts/gameplay_atlas.py cases "Factorio"
```

### 8. WebGL / Canvas QA Inspection, Evidence Gate & Asset Environment Probe
Capture real-GPU desktop/mobile screenshots with pixel metrics, verify current-run evidence manifests, and safely probe local asset services and optional cloud keys:
```bash
# Capture all declared desktop/mobile states in artifacts/evidence.json on real Chromium GPU
node scripts/inspect_web_canvas.mjs --manifest artifacts/evidence.json --url http://127.0.0.1:5188 --seed 42

# Verify declared runId, non-blank canvases, zero browser errors, and non-stub artifacts
python scripts/check_evidence.py ./my-game --manifest artifacts/evidence.json

# Safely probe local services (LLMWorkbench/Effigy/Blender) & optional cloud keys (SET|MISSING, never prints secrets)
python scripts/probe_asset_credentials.py --check-local

# Generate deterministic CPU-only BVH/GLB motion clips & kinematic QA reports (humanoid, quadruped, mechanical)
python scripts/vibe_motion.py --example male02_landing --out-dir artifacts/motion/male02

# Validate GLB/Blender geometry (triangle budget, closed-mesh face winding, mirror chirality & orientation metadata)
python scripts/validate_blender_asset.py assets/models/character.glb --max-tris 15000 --orientation-meta assets/metadata/character.json

# Validate a Game CG Director prompt envelope (veo / h3 / seedance) with zero LLM calls
python .agents/skills/game-cg-director/scripts/validate_output.py artifacts/cg_video/opening_01.json
```

### 9. Zero-Token Pre-Flight Health, Supply-Chain Audit & Release Checksums
Run fast deterministic security pre-flight checks, verify SHA-256 core harness integrity, and audit external skill packs before ingestion:
```bash
# Run zero-token static pre-flight health check (secrets, client env leaks, Supabase RLS, Firebase rules, Stripe webhooks, CORS, oversized files + gap ledger)
python seikoclaw.py preflight --target .
python scripts/preflight_health.py ./my-app --json --fail-on-high

# Regenerate or verify core harness SHA-256 checksums & pinned vendored asset hashes
python scripts/checksums.py --check
python seikoclaw.py doctor --verify-checksums

# Import external skill pack with automatic supply-chain audit gating (blocks undeclared hooks/MCP, pipe-to-shell, obfuscated payloads, binaries)
python seikoclaw.py import-skills --source ../external-skills --namespace ext
```

---

## 🎖️ Attribution & Upstream Credits

SeikoClaw builds upon foundational work from:
- **Matt Pocock**: Core developer skills, spec pipelines (`before-building`, `to-spec`, `to-tickets`, `implement`, `tdd`, `prototype`, `diagnosing-bugs`, `agent-authoring`).
- **David Andrej**: Architecture modeling, ADR decision trees, multi-perspective reviews (`codebase-design`, `adr`, `code-review`, `grill-me`, `handoff`).
- **Lauren Tan (`@poteto`)**: Cursor `pstack` plugin, 24 First Principles, 23 Playbooks, anti-slop hygiene (`unslop`, `deslop`, `no-comments`), `/interrogate`, `/arena`, `/blast-radius`, `/show-me-your-work`.
- **Michael Denyer**: `pstack-claude` multi-harness translation, SessionStart hooks, and open standard packaging.
- **Addy Osmani**: Production-grade engineering lifecycles, Tier 2 skill routing evals, Google SWE culture, Core Web Vitals (`performance-checklist`), and WCAG accessibility standards.
- **Poly Haven ([polyhaven.com](https://polyhaven.com/))**: Greg Zaal, Rob Tuytel, and the Poly Haven community for the 100% free CC0 PBR textures, HDRIs, and 3D models integrated into our game development tooling and visual parity pipelines.
- **Abhishek Barali & Contributors ([`awesome-gamedev-agent-skills`](https://github.com/gamedev-skills/awesome-gamedev-agent-skills))**: The 77-skill gamedev catalog across 12 game engines, disciplines, genres, and publishing workflows integrated under the `gamedev-*` namespace and dispatched via `game-router`.
- **Gameplay Atlas ([`gameplayatlas.loopyhop.com`](https://gameplayatlas.loopyhop.com/)) by Loopyhop**: The curated field guide of 280 game mechanics across 28 systems, loops, player dilemmas, parameters, shipped game cases, and prototyping recipes powering `gameplay-atlas` and Game Forge.
- **Cloudflare ([@cloudflare](https://github.com/cloudflare)) & Contributors ([`security-audit-skill`](https://github.com/cloudflare/security-audit-skill))**: Defensive security audit methodology, deterministic coverage ledger accounting (`coverage-ledger.json`), and the fresh-agent adversarial disproof verification protocol.
- **Steph Ango ([@kepano](https://github.com/kepano)) & the Obsidian Team ([`kepano/obsidian-skills`](https://github.com/kepano/obsidian-skills))**: Reference-grade Agent Skills for local-first knowledge management (`obsidian-markdown`, `obsidian-bases`, `json-canvas`, `obsidian-cli`), token-efficient web extraction (`defuddle`), and Markdown template batch rendering (`knap`).
- **Majid Manzarpour ([@majidmanzarpour](https://github.com/majidmanzarpour)) & Contributors ([`majidmanzarpour/threejs-game-skills`](https://github.com/majidmanzarpour/threejs-game-skills))**: Three.js production vertical (`gamedev-threejs-gameplay`, `gamedev-threejs-graphics`, `gamedev-threejs-vfx`, `gamedev-threejs-debug`), Vite/TS scaffold, drop-in strict-TS `vfx-kit/`, calibrated 10-category visual scorecard, real-GPU canvas inspector (`inspect_web_canvas.mjs`), current-run evidence verifier (`check_evidence.py`), bot playtest template, and failure-classified asset recovery discipline (MIT).
- **OpenDCAI & Contributors ([`OpenDCAI/GameFactory-3A`](https://github.com/OpenDCAI/GameFactory-3A))**: `3AGameFactory-Motion` CPU parametric rigging/motion engine (`sidecars/vibe-motion/`, `scripts/vibe_motion.py`, `vibe-motion`), schema-validated `game-cg-director` (extended with Gemini/Veo profile), 5-view axis-labelled 3D orientation review, winding & chirality mesh gates, 3D topology routing, `UI → Mechanic` contract discipline (`references/mechanic-contract.md`), whitebox semantic-color legends, genre JSON UI layout templates, Camera View 2.0 schema (`camera-view.schema.json`), and UE5/Unity stylized VFX binding standards (Apache 2.0).
- **Hayden Smith ([@haydenschmitty](https://github.com/haydenschmitty)) & Contributors ([`haydenschmitty/floorplan`](https://github.com/haydenschmitty/floorplan))**: Zero-dependency interactive codebase & PRD Blueprint mapper (`.agents/skills/floorplan/`), high-precision secret scrubbing & false-positive filters (`openbrain/secret_scrubber.py`), zero-token static pre-flight health checks with explicit "What Was Checked" gap ledgers (`scripts/preflight_health.py`), supply-chain tripwire testing (`scripts/supply_chain_audit.py`, `tests/test_supply_chain.py`), and SHA-256 release checksums (`scripts/checksums.py`, `CHECKSUMS.txt`) (MIT).
- **Saikojin (SeikoClaw)**: OpenBrain sidecar, QA test automation (`seikojin-qa`), execution security guardrails, and the **Game Forge** creation suite.

See [`CREDITS.md`](CREDITS.md) for full details.

---

## 📜 License
MIT License.
