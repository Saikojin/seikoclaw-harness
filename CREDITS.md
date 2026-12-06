# Credits & Upstream Attribution

SeikoClaw Harness is built upon and inspired by pioneering work from the AI agent and developer tooling community. We gratefully acknowledge the creators and maintainers of upstream skills, patterns, and architectures.

---

## 🎖️ Upstream Creators & Maintainers

### 1. Matt Pocock ([@mattpocockuk](https://github.com/mattpocock))
Many core developer workflows, spec pipelines, and prompt ergonomics in SeikoClaw were adapted from Matt Pocock's foundational agent skill work:
- **Spec & Planning**: `before-building`, `to-spec` (incorporating `to-prd`), `to-tickets` (incorporating `to-issues`), `wayfinder`, `wizard`, `research`
- **Execution & Feedback**: `implement` (incorporating `implement-spec`), `tdd`, `prototype`, `diagnosing-bugs`, `resolving-merge-conflicts`, `triage`, `pr`
- **Agent Authoring**: `agent-authoring` (incorporating `writing-for-agents`, `writing-great-skills`, `writing-beats`, `writing-fragments`, `writing-shape`)

### 2. David Andrej ([@davidandrej](https://github.com/davidandrej))
Key architectural decision-making, domain design, and multi-perspective review workflows were adapted from David Andrej's agent blueprints:
- **Architecture & Modeling**: `codebase-design` (domain modeling, design-it-twice, context mapping), `adr` (Architecture Decision Records)
- **Deep Alignment**: `grill-me` (stress-testing against domain models, ContextContent, and design-it-twice principles)
- **Review & Handoff**: `code-review` (parallel Spec & Standards reviewer agents), `handoff`

### 3. Lauren Tan ([@poteto](https://github.com/poteto)) & Cursor Team
High-rigor engineering playbooks, anti-slop code hygiene, and verification disciplines from Cursor's official `pstack` plugin:
- **Engineering Principles**: 24 First-Principle Engineering Directives (`laziness-protocol`, `fix-root-causes`, `boundary-discipline`, `prove-it-works`, `foundational-thinking`, `attack-the-premise`, etc.).
- **Anti-Slop & Quality**: `no-comments` (Comment Sicko), `unslop`, `deslop`, `blast-radius`, `benchmark-checklist`, `explain-the-number`.
- **Multi-Agent & Review**: `interrogate` (multi-model adversarial red team), `arena` (competitive multi-candidate synthesis), `swarm` (fan-out parallel workers).
- **Workflows & Decision Trails**: `show-me-your-work` (TSV decision trails), `how`, `why`, `teach`, `create-verification-skill`, `maintain-verification-skill`, `figure-it-out`.

### 4. Michael Denyer ([@michael-denyer](https://github.com/michael-denyer))
Cross-harness translation layer, multi-environment hooks, and open standard packaging from `pstack-claude`:
- **Cross-Harness Translation**: SessionStart routing hooks (`session-start.sh` / `session-start.ps1`), cross-platform skill symlinking, and multi-model effort matrix conventions.

### 5. Addy Osmani ([@addyosmani](https://github.com/addyosmani))
Production-grade software engineering lifecycles, evaluation suites, and performance standards from `addyosmani/agent-skills`:
- **Evaluation Discipline**: Tier 2 deterministic skill routing evaluation, description vocabulary collision detection (`scripts/eval_skill_routing.py`), and automated trigger verification (`evals/routing/`).
- **Engineering References**: Universal Definition of Done (`references/definition-of-done.md`), Core Web Vitals targets (`references/performance-checklist.md`), WCAG 2.1 AA standards (`references/accessibility-checklist.md`), and testing patterns (`references/testing-patterns.md`).
- **Google SWE Culture**: Hyrum's Law, Beyoncé Rule, test pyramid (80/15/5), DAMP over DRY, and trunk-based deployment principles embedded into review and testing workflows.

### 6. Saikojin / SeikoClaw ([@Saikojin](https://github.com/Saikojin))
The autonomous infrastructure sidecar, QA test automation suites, multi-agent coordination, and Game Forge pipeline:
- **OpenBrain Sidecar**: SQLite + ChromaDB memory engines, Task Graph DAG with deterministic gating and declarative playbooks, Health Patrol watchdog, AES-GCM secrets vault, conversation history sync, persistent decision trails.
- **Autonomous Infrastructure**: `seikoclaw-harness`, `seikojin-qa` (RBT, adversarial gating & QA engineer cabinet), `seikoclaw-red-team`, `seikoclaw-operating-map`, `seikoclaw-shipper`, `seikoclaw-skill-extractor`, `seikoclaw-test-memory`, `seikoclaw-frontend-taste`, `seikoclaw-goal-prompter`, `seikoclaw-ingestor`, `seikoclaw-browser-qa-workflow`, `agent-guardrails`, `agent-self-scheduling`, `distribute-skills`, `architect`, `coverage-loop`, `sweep-loop`, `status`, `learnings`, `modernize`, `interviewer`, `youtube-transcript`.
- **Game Forge Suite**: `game-forge`, `game-router`, `game-design-critic`, `scope-surgeon`, `gdd-generator`, `game-systems-modeler`, `game-prototype-builder`, `mood-board-curator`, `asset-generator`, `game-developer`, `genre-competitor-analysis`, `playtest-feedback-loop`.

### 7. Poly Haven ([polyhaven.com](https://polyhaven.com/))
Open public library for CC0 3D assets, PBR textures, and environment HDRIs, founded by Greg Zaal and Rob Tuytel:
- **CC0 Asset Infrastructure**: Powers the `polyhaven-assets` skill and `scripts/polyhaven.py` pipeline.
- **PBR Realism & Visual Parity**: Supplies photorealistic environment lighting, ground textures, and 3D props that anchor Game Forge's visual parity critique against locked shipped-game references without paywalls or restrictive licensing.
- **Licensing**: All Poly Haven content is released under the [Creative Commons 0 (CC0)](https://creativecommons.org/publicdomain/zero/1.0/) public domain dedication. Support their work on [Patreon](https://www.patreon.com/polyhaven).

### 8. Abhishek Barali & the `awesome-gamedev-agent-skills` Contributors ([gamedev-skills/awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills))
The comprehensive, 77-skill catalog for game engines, genres, disciplines, and workflow automation:
- **Engine Coverage**: Portable SKILL.md playbooks for Godot 4.7, Unity 6.3 LTS, Unreal Engine 5.8, Ebitengine, Web engines (Phaser 4, PixiJS 8, Three.js), Bevy, Defold, LÖVE, Pygame, and Roblox Luau.
- **Game Design & Disciplines**: Cross-engine foundations for AI behavior trees, Utility AI, save systems, audio mixing/ducking, procedural generation, camera systems, and physics feel tuning.
- **Genre Templates & Workflows**: Platformer, roguelike, RPG, card game/deckbuilder, survival crafting, tower defense, visual novel, FPS, puzzle, game jam, and store publishing (`itch-publish`, `steam-publish`).
- **Licensing**: Licensed under the [Apache License, Version 2.0](https://www.apache.org/licenses/LICENSE-2.0). All imported skills in SeikoClaw are isolated under the `gamedev-*` namespace and dispatched via `game-router`.

### 9. Gameplay Atlas by Loopyhop ([gameplayatlas.loopyhop.com](https://gameplayatlas.loopyhop.com/))
The definitive field guide to game mechanics created by Loopyhop:
- **Mechanics Catalog**: 280 structured game mechanics across 28 systems (combat, movement, deckbuilding, progression, survival, automation, building, cooking, gathering, matching, narrative, projectiles, command, farming, fishing, inventory, puzzles, relationships, cooperation, defense, ecology, allocation, driving, rhythm, exploration) and 16 tags (`planning`, `risk`, `spatial`, `optimization`, etc.).
- **Rich Design Breakdown**: Every entry provides 4-stage core player loops, player dilemmas and trade-offs, tunable parameters with documented psychological and pacing effects, real shipped game implementation cases with official wiki citations and reference images (e.g. Factorio, Satisfactory, Celeste, Hades, Elden Ring, Dark Souls III, Stardew Valley), cross-system combinations, and concrete micro-slice rapid prototyping recipes (`firstStep`, `pitfall`, `test`).
- **Integration in SeikoClaw**: Offline SQLite FTS5 database (`data/gameplay_atlas.db`), automated sync scraper (`scripts/sync_gameplay_atlas.py`), high-performance CLI query lever (`scripts/gameplay_atlas.py`), agent skill (`gameplay-atlas`), and deep integration into Game Forge (Stage A GDD loops, Stage B micro-slice specs & test criteria, Stage C parameter tuning) and `game-router`.
- **Source & Attribution**: Content and source provenance available at [gameplayatlas.loopyhop.com/about/](https://gameplayatlas.loopyhop.com/about/).

### 10. Dave Rensin, Jim Quinn, Elise Ewing & The Google Elephant-Goldfish Model Contributors ([google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model))
Spec-Driven Development (SDD) principles, isolated zero-context reviewer subagents (Goldfish), and 5-stage document evaluation rubrics:
- **Spec-Driven Architecture**: The Elephant (deep context) vs. Goldfish (zero context) model combating conversational bias, hallucination cascades, and premature implementation ("weeds syndrome").
- **Review Rubrics & Standards**: Upstream standards adapted into `references/standards/`: `zoom-out-standard.md` (high-altitude YAGNI & simplicity), `comprehension-standard.md` (naive reader clarity & self-containment), `feature-spec-standard.md` (mandatory alternatives rule & domain state completeness), and `implementation-readiness-standard.md` (zero-decision rule & concrete task slicing).
- **Integration in SeikoClaw**: Enforced via the `spec-review` skill, `spec-driven` declarative engineering playbook, and the blocking `spec_review` gate in OpenBrain.
- **Licensing**: Open-source under the Apache License, Version 2.0.

### 11. Arjun ([@arjun988](https://github.com/arjun988)) & the blender-skills Contributors ([arjun988/blender-skills](https://github.com/arjun988/blender-skills))
The comprehensive 94-skill catalog and 175+ reference library for Blender 3D artists and technical directors:
- **Discipline Coverage**: 94 specialized skills across modeling (hard surface, prop, vehicle, environment, vegetation, character, creature, archetypes), production workflows (sculpting, retopology, UV unwrapping, PBR materials, texturing, hair grooming, cloth simulation, lookdev), technical art (geometry nodes, cinematography, lighting, rendering, compositing, animation, rigging, VFX, physics), pipeline export (optimization, LODs, collision proxies, Godot/Unity/Unreal export), and 40+ artistic style packs (horror, retro 8/16-bit, anime, PSX, Brutalism, HD-2D, etc.).
- **Reference Standards**: 175+ production references including asset pipelines, naming conventions, polycount budgets, reference photo matching, and validation checklists.
- **Integration in SeikoClaw**: Ingested under the `bld-*` namespace with shared reference standards in `.agents/skills/references/`. Dispatched dynamically through blender-developer as the master orchestrator, pairing artistic instructions with SeikoClaw's live Blender MCP execution, BlendSwap ingestion, deterministic validate_blender_asset.py topological gating, and Seikojin-QA visual bar certification.
- **Licensing**: Open-source under the [MIT License](https://github.com/arjun988/blender-skills/blob/main/LICENSE).

### 12. Cloudflare ([@cloudflare](https://github.com/cloudflare)) & the `security-audit-skill` Contributors ([cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill))
The multi-phase defensive security audit methodology, coverage ledger accounting, and adversarial disproof verification protocol:
- **Adversarial Disproof Protocol**: Fresh-agent falsification engine that explicitly attempts to disprove candidate vulnerabilities before acceptance, mathematically eliminating speculative/hallucinated security alerts.
- **Deterministic Coverage Accounting**: Author of `coverage-ledger.json` and zero-dependency Node validation engines (`validate-coverage-ledger.cjs`, `validate-findings.cjs`), enforcing exhaustive trust boundary accounting and strict 3-tier finding categorization (`confirmed`, `needs_validation`, `rejected`).
- **Attack Class Taxonomies**: 10 specialized attack-class guidance modules covering AI/LLM & MCP trust boundaries, memory safety/binary, HTTP & authentication, client-side, cloud deployment, and protocol messaging.
- **Integration in SeikoClaw**: Ingested under `.agents/skills/cloudflare-security-audit/`, integrated into OpenBrain via the `gate:disproof` gate (`openbrain/gates.py`), the declarative `security-audit` playbook (`openbrain/playbooks.py`), and standardized coverage ledger templates (`references/coverage-ledger-template.json`, `references/standards/security-audit-standard.md`).
- **Cross-Platform Adaptations**: Hardened with cross-platform Windows/POSIX safe input inspection (`fs.lstatSync().isSymbolicLink()`) to enable seamless execution across OS environments.
- **Licensing**: Open-source under the [MIT License](https://github.com/cloudflare/security-audit-skill/blob/main/LICENSE).

### 13. Steph Ango ([@kepano](https://github.com/kepano)) & the Obsidian Team ([kepano/obsidian-skills](https://github.com/kepano/obsidian-skills))
The reference-grade Agent Skills for local-first knowledge management, vault automation, and open document standards:
- **Core Obsidian Specifications**: Author of foundational skills defining Obsidian Flavored Markdown (`obsidian-markdown`), Obsidian Bases dynamic database views (`obsidian-bases`), JSON Canvas 1.0 open visual graph mapping (`json-canvas`), and live desktop application IPC (`obsidian-cli`).
- **Context Protection & Templating Tools**: Author of `defuddle` (CLI tool to strip web page clutter/ads to guard agent context windows) and `knap` (high-performance CLI Markdown templating and batch note generation engine).
- **Integration in SeikoClaw**: Ingested under `.agents/skills/` (`obsidian-markdown`, `obsidian-bases`, `json-canvas`, `obsidian-cli`, `defuddle`, `knap`), indexed in `seikoclaw-harness` Section 5, and extended via SeikoClaw's `obsidian-atlas-vtt` bridge for Virtual Tabletop campaign integration.
- **Licensing**: Open-source under the [MIT License](https://github.com/kepano/obsidian-skills/blob/main/LICENSE).

### 14. SifuInTheShell & the Effigy Contributors ([SifuInTheShell/Effigy](https://github.com/SifuInTheShell/Effigy))
The open-source, fully offline local 2D/3D game asset generation foundry:
- **Offline Neural 2D/3D Foundry**: Takes text briefs or reference images and synthesizes game-ready 3D models, PBR texture maps, rigged characters, animations, and 2D pixel-art sprite sheets on a single 16 GB NVIDIA GPU without cloud dependencies, API subscriptions, or external uploads.
- **Architectural Rigor & Non-Destructive Versioning**: Pioneer of the append-only versioned asset library (`library/<asset>/<NNN_step>/`), resident GPU worker scheduler (LRU-1), headless pinned Blender 5.2.2 LTS integration, and live MCP tool interface (`mcp/effigy_server.py`).
- **Commercial-Clean Open Pipeline**: Multi-engine mesh synthesis (TRELLIS.2 / Pixal3D), automated UV unwrapping and neural PBR volume baking (`ovoxel.npz`), 52-joint humanoid and 8-creature template auto-fitting, neural skinning (SkinTokens / Blender bone heat), motion retargeting (CC0 Mesh2Motion, Kimodo text-to-motion, GEM-X mocap), and 2D sprite sheet projection (PICO-8 palette quantization, Aseprite JSON, Godot SpriteFrames, Unreal Paper2D).
- **Integration in SeikoClaw**: Ingested as the canonical `effigy-asset-pipeline` skill, wired into Game Forge Stage C (Staged Art Pipeline) and Stage D (SxS Visual Bar Parity Loop), and orchestrated upstream via LLMWorkbench prompt expansion (`expand_game_prompt_local`).
- **Licensing**: Open-source under the [MIT License](https://github.com/SifuInTheShell/Effigy/blob/main/LICENSE) (with `blender_ops/` GPL-3.0-or-later running strictly in an isolated subprocess).

### 15. Zengkailin & the `parametric-topdown-pixel-architecture` Contributors ([Zengkailin/parametric-topdown-pixel-architecture](https://github.com/Zengkailin/parametric-topdown-pixel-architecture))
The open-source, zero-dependency procedural 3D-to-2D top-down and HD-2D architectural studio:
- **Procedural 3D Mesh Generation & Pixel Rasterization**: Author of the parametric building geometry kernel (10 architectural styles, 46 building types) ported from the Godot addon `addons/hd2d_scene_tools`, software-rasterizing multi-directional sprites and sheets in ~0.3s on CPU with zero GPU dependencies.
- **Embedded PNG Metadata Architecture**: Pioneer of self-describing PNG assets embedding full recipe JSON and generator versioning inside `tEXt`/`iTXt` chunks, enabling byte-for-byte exact visual reconstruction (`inspect` and `rec apply`).
- **Native Godot 2D Prefab Pipeline**: Direct generation of `.tscn` prefabs with ground-projected `CollisionPolygon2D` foundation boundaries and upper-story `Area2D` occlusion masks.
- **Integration in SeikoClaw**: Ingested as the `topdown-pixel-architecture` skill and `sidecars/parametric-topdown-pixel-architecture/` sidecar, wrapped via `scripts/topdown_architecture.py`, integrated into `godot-developer` and `game-forge` Stage C1/C2, and bridged to Blender procedural material baking via `scripts/bake_topdown_atlas.py`.
- **Licensing**: Open-source under the [MIT License](https://github.com/Zengkailin/parametric-topdown-pixel-architecture/blob/master/LICENSE).

### 16. Majid Manzarpour ([@majidmanzarpour](https://github.com/majidmanzarpour)) & the `threejs-game-skills` Contributors ([majidmanzarpour/threejs-game-skills](https://github.com/majidmanzarpour/threejs-game-skills))
The self-contained Three.js browser-game skill pack, real-time AAA VFX starter kit, and deterministic WebGL QA verification suite:
- **Three.js Production Vertical & AAA VFX Starter Kit**: Authored the Vite + TypeScript + Three.js game scaffold (`create_threejs_game.py`, deterministic `__THREE_GAME_TEST_HOOKS__`, seeded RNG, Rapier physics guide), the `onBeforeCompile` + `RoomEnvironment` IBL + `HalfFloatType` HDR bloom shader cookbook, the calibrated 10-category visual scorecard with anchor screenshots (`scene-1..3.jpg`), the WebGL triage playbook, and the drop-in ~60 KB strict-TypeScript `vfx-kit/` (`VfxTimeline.ts`, `ProceduralVfxTextures.ts`, `VfxGeometry.ts`, `VfxShaders.ts`, `ImpactPostPass.ts`) enforcing 5-beat choreography, anti-circle 3D topologies, 2-pass `DepthTexture` soft particles, and NaN-safe GLSL.
- **Deterministic WebGL / Canvas QA & Evidence Verification**: Created the real-GPU Playwright canvas inspector (`channel: 'chromium'` + `WEBGL_debug_renderer_info` SwiftShader detection, coarse-grid pixel metrics `colorEntropyBits` / `edgeDensity` / `luminance.contrast`, desktop/mobile render-budget audits), current-run evidence manifest validation (`check_evidence.py`), softlock-detecting Playwright bot playtests, and fenced-code-aware skill link validation.
- **Asset Recovery & Scope-Proportionality Discipline**: Pioneered failure-classified asset job recovery, inspect-between-stages checkpoints, and phase-gated skill loading.
- **Integration in SeikoClaw**: Adapted into `gamedev-threejs-gameplay`, `gamedev-threejs-graphics`, `gamedev-threejs-vfx`, and `gamedev-threejs-debug` (paired with our existing r186 `gamedev-threejs-*` skills), generalized into `scripts/inspect_web_canvas.mjs`, `scripts/check_evidence.py`, `references/evidence-manifest.md`, `templates/bot-playtest.template.ts`, and `scripts/eval_skill_routing.py --check-links`, and tailored to SeikoClaw's local-first (`llmworkbench` + Effigy + Blender + Poly Haven) and Gemini-first asset pipeline in `references/asset-recovery-and-routing.md` and `scripts/probe_asset_credentials.py`.
- **Licensing**: Open-source under the [MIT License](https://github.com/majidmanzarpour/threejs-game-skills/blob/main/LICENSE).

### 17. OpenDCAI & the `GameFactory-3A` (`3AGameFactory` / `3AGameFactory-Motion`) Contributors ([OpenDCAI/GameFactory-3A](https://github.com/OpenDCAI/GameFactory-3A))
The open-source 3A game-generation skill, asset QA, and agentic motion framework (including *3AGameFactory-Motion: Agentic Rigging and Reliable Complex Motion Generation for Diverse 3D Assets*, Zeng et al., arXiv `2611.30013`):
- **Agentic Rigging & Parametric Motion Engine (`vibe_motion_utils`)**: Pure Python + NumPy/SciPy deterministic kinematic solver compiling compact JSON skeleton/rigging/motion programs (`rhythm`, `style`, `program` with `rest`, `rotation`, `aim`, `arm_arc`, `effector`, `spring`, `translate`) into BVH and animated GLB assets with structured `vibe_report.json` and `skin_report.json` diagnostics across humanoid, multiped, axial, winged, mixed-limb, and mechanical morphologies.
- **Game CG Director (`game-cg-director`)**: Decoupled, schema-validated CG video directing framework supporting `T2VA`, `I2VA`, `FL2VA`, and `Ref2VA` modes across `opening`, `cutscene`, `ultimate`, and `promo` templates with deterministic zero-LLM JSON validation (`output.schema.json` + `validate_output.py`).
- **3D Asset QA, Orientation & Topology Routing**: 5-view axis-labelled orthographic orientation review (`forward_axis`, `scale_hint_metres`, `verified_by`), pre-render geometry gates (face winding / signed volume and left/right mirror chirality), 3-way 3D topology routing (`composed` vs `nested` vs `surface`), bounded revision stop-reasons (`repeating`/`oscillating`/`no_progress`), and explicit paid-cloud spend confirmation gating.
- **Game Design, Camera & Cross-Engine Contracts**: Unidirectional `UI → Mechanic → runtime framework` contract separation (`mechanic_contract.v1`), whitebox semantic-color legends, chronological chapter/item-by-item traceability, genre JSON layout templates (`action_rpg.json`, `rts.json`), Camera View 2.0 JSON Schema (`camera-view.schema.json`) with target-framing inspection, audio code-driven duration QA, 3D scene strategy decision trees, and UE5/Unity stylized VFX layer & dry-run action-socket binding contracts.
- **Integration in SeikoClaw**: Vendored `vibe_motion_utils` under `sidecars/vibe-motion/` wrapped via `scripts/vibe_motion.py` and `.agents/skills/vibe-motion/`; ported `game-cg-director` under `.agents/skills/game-cg-director/` extended with a Gemini/Veo (`models/veo.md`) profile; upgraded `scripts/validate_blender_asset.py` (winding, chirality, orientation-meta gates), `scripts/inspect_web_canvas.mjs` (optional `cameraFraming` hook), `references/mechanic-contract.md`, `references/asset-recovery-and-routing.md`, and Game Forge / Blender / UI / Audio / Environment / Camera / UE5 / Unity skills.
- **Licensing**: Open-source under the [Apache License, Version 2.0](https://github.com/OpenDCAI/GameFactory-3A/blob/main/LICENSE).

### 18. Hayden Smith ([@haydenschmitty](https://github.com/haydenschmitty)) & the `floorplan` Contributors ([haydenschmitty/floorplan](https://github.com/haydenschmitty/floorplan))
The zero-dependency, offline-first interactive codebase architecture mapper, pre-code PRD Blueprint visualizer, precision static health checker, and supply-chain verification framework:
- **Interactive Architecture & Blueprint Mapping (`floorplan`)**: Pure Node.js (zero npm dependencies, bundled `elkjs@0.9.3` & fonts) skill that scans single repos, monorepos, or multi-repo workspaces, matches cross-repo frontend HTTP calls to backend endpoints, traces "Start from a Screen" vertical slices, highlights "Recent work" diff boards, and draws pre-code dashed Blueprints from PRDs with automatic Design Review checks and interactive local Ask/Change Q&A.
- **Precision Secret Scrubbing & Zero-Token Pre-Flight Health**: High-precision secret scanner & `maskSecrets` scrubber (26+ provider formats, DB/ADO connection strings, JWTs, Shannon entropy + ULID/bcrypt/argon2/dotenvx/sops/Ansible Vault/placeholder exclusions) paired with static checks for client-exposed secrets (`NEXT_PUBLIC_`/`VITE_`), Supabase RLS, Firebase rules, unverified Stripe webhooks, wildcard CORS + credentials, oversized files, and explicit "What Was Checked" loud gap ledgers.
- **Supply-Chain Tripwires & Release Checksums**: Self-policing supply-chain verification pattern (`tests/supply-chain.test.mjs`), pinned upstream vendored asset SHA-256 checks, and `CHECKSUMS.txt` integrity manifests (`tools/checksums.mjs`).
- **Integration in SeikoClaw**: Ingested `.agents/skills/floorplan/` (with MIT `LICENSE`) indexed in `seikoclaw-harness`; ported secret detection & boundary scrubbing into `openbrain/secret_scrubber.py` wired directly into `openbrain/memory_engine.py`; generalized the static pre-flight lever into `scripts/preflight_health.py` (`seikoclaw.py preflight`); and implemented `scripts/supply_chain_audit.py`, `scripts/checksums.py`, `CHECKSUMS.txt`, hardened `import-skills`, `seikoclaw.py doctor --verify-checksums`, and `tests/test_supply_chain.py`.
- **Licensing**: Open-source under the [MIT License](https://github.com/haydenschmitty/floorplan/blob/main/LICENSE).

### 19. Infinitary Labs, Inc. ([infinitary-labs/infinitary-apps](https://github.com/infinitary-labs/infinitary-apps))
Agent-harness verification runbooks, delivery rigor protocols, executable skill adherence lints, and asymmetric tool-repetition detection from Infinitary:
- **Formal Verification Ladder (`formal-verification`)**: 6-category invariant classification, plain-language pre-code specification, 4-rung verification ladder (Proof → Spec/Model Check → Bounded Exhaustive Check → Fixed-Seed Property Test), mandatory break checks, and strict anti-overclaiming rules (`rules.schema.json`).
- **Delivery Rigor & Validation-Shape Contracts (`careful-change`)**: Three-tier rigor (`quick`/`standard`/`reviewed`), review-before-live-proof discipline, pre-edit scenario locking (`validation-shape.schema.json`), and "When a Goal's Premise Is Untrue" scope boundaries.
- **Batch Integration Repair (`batch-repair`)**: Complete failure-accounting across merged parallel worktree commits before re-running checks, fix-forward vs. send-back rules, and flake ownership discipline.
- **Executable UI Adherence & Asymmetric Repetition Detection**: Single-source-of-truth adherence rulesets (`adherence.rules.json` + flat ESLint config) and asymmetric interleaved tool-repetition detection (3 identical failed completions vs. 10 identical succeeded completions with canonical JSON hashing).
- **Integration in SeikoClaw**: Ported `.agents/skills/formal-verification/`, `references/validation-shape.schema.json` + `scripts/check_evidence.py --validation`, `.agents/skills/implement-spec/references/batch-repair.md`, `.agents/skills/seikoclaw-frontend-taste/references/adherence.*` + `scripts/check_ui_adherence.py`, and upgraded `openbrain/watchdog.py` (`HealthPatrol`) + `scripts/check_tool_repetition.py`.
- **Licensing**: Open-source under the [MIT License](https://github.com/infinitary-labs/infinitary-apps/blob/main/LICENSE).

---

## 📜 License & Usage
All adapted skills maintain compliance with their respective open licenses (MIT / Apache 2.0 / CC0). Derivative improvements, security guardrails, candidate skill staging, and sidecar tooling are provided under the MIT License. Poly Haven assets remain under Creative Commons 0 (CC0). Imported `gamedev-*` skills remain under the Apache License 2.0 (with the Three.js production vertical `gamedev-threejs-gameplay`, `gamedev-threejs-graphics`, `gamedev-threejs-vfx`, `gamedev-threejs-debug`, and WebGL/canvas QA tooling adapted under the MIT License from Majid Manzarpour's [majidmanzarpour/threejs-game-skills](https://github.com/majidmanzarpour/threejs-game-skills)). Vendored `vibe-motion` (`sidecars/vibe-motion/`), `game-cg-director`, genre UI layout templates, and `camera-view.schema.json` adapted from OpenDCAI's [OpenDCAI/GameFactory-3A](https://github.com/OpenDCAI/GameFactory-3A) remain under the Apache License 2.0. Interactive architecture mapping (`floorplan`), secret scrubbing (`openbrain/secret_scrubber.py`), pre-flight health checks (`scripts/preflight_health.py`), and supply-chain checksum tooling adapted from Hayden Smith's [haydenschmitty/floorplan](https://github.com/haydenschmitty/floorplan) remain under the MIT License. Gameplay Atlas mechanics taxonomy and reference metadata are attributed to Loopyhop ([gameplayatlas.loopyhop.com](https://gameplayatlas.loopyhop.com/)). Cloudflare security audit methodology and validation tools are attributed to Cloudflare ([cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill)). Obsidian Agent Skills (`obsidian-*`, `json-canvas`, `defuddle`, `knap`) are attributed to Steph Ango and the Obsidian team ([kepano/obsidian-skills](https://github.com/kepano/obsidian-skills)). Effigy local asset generation tooling and MCP protocols are attributed to SifuInTheShell ([SifuInTheShell/Effigy](https://github.com/SifuInTheShell/Effigy)). Parametric top-down pixel architecture tooling is attributed to Zengkailin ([Zengkailin/parametric-topdown-pixel-architecture](https://github.com/Zengkailin/parametric-topdown-pixel-architecture)).
