# Local-First & Gemini-First Asset Routing, Recovery & Optional Cloud Connectors

SeikoClaw Game Forge defaults to **zero-extra-key local models (`llmworkbench` + local GPU/DCC pipelines) and the user's Gemini subscription**, with optional cloud service connectors documented for opt-in use. Never block a build or silently downgrade hero visuals to primitive boxes because an optional third-party API key is absent.

---

## 1. Default Zero-Extra-Key Asset Routing Matrix

Always start with this default stack unless the user explicitly configures an external cloud connector:

| Asset Need | Primary Default (Zero Extra Keys) | Supporting Local / Free Tools | Notes |
| :--- | :--- | :--- | :--- |
| **Prompt Expansion & Style Contracts** | **Local `llmworkbench` MCP** (`expand_game_prompt_local` / `query_local_model`) | `list_game_prompt_modes`, `get_game_prompt_preset` | Free, local, zero API key. Modes include `3d_character_rigging`, `pbr_material_gen`, `parallax_4layer`, `sfx_sound_design`, `music_boost_style`, `speech_dialogue_script`. |
| **2D Concepts, Textures, Skies, Icons, UI Art, Image-to-3D Inputs** | **Gemini Subscription** (`image-generator` subagent / native Gemini image gen) | `asset-generator` post-processing (`clean_sprite_transparency.py`, `make_seamless_tile.py`), `gamedev-create-game-assets` raster QA | Use `llmworkbench` to tighten the prompt first, then generate via Gemini. Inspect outputs before feeding into 3D generation. |
| **3D Hero Models, PBR Textures, Auto-Rigging & Motion** | **Local Effigy GPU Foundry** (`effigy-asset-pipeline`: TRELLIS.2 / Pixal3D + 52-joint/creature rig + CC0/Kimodo motion) | **Blender MCP** (`blender-developer` + `bld-*`), **Poly Haven CC0** (`polyhaven-assets`), **Top-Down Pixel Architecture** (`topdown-pixel-architecture`) | Feed `llmworkbench` (`3d_character_rigging`) + Gemini concept images into Effigy (`import_file` → `trellis2` → `clean` → `remesh` → `bake` → `rig_fit` → `anim`). Use procedural Three.js / `InstancedMesh` for repeated props & collision proxies. |
| **Audio (SFX, Ambience, Music, UI Cues)** | **Local Web Audio API Procedural Synthesis** + CC0 local sound packs | `llmworkbench` (`sfx_sound_design`, `music_boost_style`) to author synth recipes & audio matrices; optional **Sorceress MCP** when signed in | Align discrete SFX events (anticipation, impact, aftermath) to gameplay/VFX timeline beats. |
| **3D Parametric Rigging & Motion (Arbitrary Morphologies)** | **Local `vibe-motion` Sidecar** (`scripts/vibe_motion.py`, CPU-only NumPy/SciPy) | **Effigy GPU Foundry** (`rig_fit`/`anim` for humanoid/6 creature presets) | Ideal for multipeds, winged, axial, mechanical, or precision-timed kinematics where GPU neural models fail; outputs BVH + animated GLB + `vibe_report.json`. |

### 1.5 3D Asset Topology Decision Router (Cheapest Reliable Route Wins)

Before dispatching any 3D asset to neural mesh generation or hand-modeling, classify **how the subject assembles** (adapted from OpenDCAI `GameFactory-3A`):

| Topology | Definition | Primary Route | Why |
| :--- | :--- | :--- | :--- |
| **`composed`** (Rigid Assembly) | Parts sit beside each other with exact dimensions or moving sub-nodes (crate, rifle, wheel, car, railing, furniture, mechanical prop) | **Procedural Spec / Blender MCP** (`blender-developer` + `bld-hard-surface` / `bld-prop-artist`) or **CC0 Asset Pack** (`polyhaven-assets`) | Preserves exact dimensions, real-world `height_metres`, known forward axis, and separable glTF child nodes (e.g. spinning wheels). Generated meshes fuse parts into one blob. |
| **`nested`** (Hybrid Host + Layers) | Layered attachments fit onto an organic host (armored knight, character holding removable weapon, vehicle with sculpted body + exact wheels) | **Hybrid**: Generate organic host (Effigy / neural 3D) + procedurally attach rigid layers/props parented to host nodes | Avoids spending 10+ rounds procedurally sculpting a human while guaranteeing exact alignment and separable attachments. |
| **`surface`** (Organic / Continuous Form) | One inseparable surface where silhouette/sculpt *is* the asset (character, face, creature, tree, monster, cloth) | **Local Effigy GPU Foundry** (`effigy-asset-pipeline`: TRELLIS.2 / Pixal3D) **OR Blender MCP Organic Sculpt-First Pipeline** (`blender-developer` + `bld-sculpting` -> `bld-retopology` -> `bld-texture-workflow` -> `bld-rigging`) | Neural image-to-3D excels for rapid organic synthesis, while Blender's high-poly sculpt -> rig-aware retopo + Cycles bake -> pose-stress rig loop (`bpy_recipes.md` Sec 8–10) excels for art-directed hero characters. **Never hard-surface box-model organic characters directly into final low-poly topology.** |

**Rule of thumb:** Never ask an image-to-3D model to produce a de-featured variant (e.g. *"car body with NO WHEELS"*) — generative models hallucinate the standard whole. Generate the organic part or host, and keep exact/separable sub-assemblies on the procedural side.

### Probing Available Local Services & Optional Keys Safely

Run the cross-platform probe before assuming any local backend or optional key is missing. It **never** prints key values:

```bash
python scripts/probe_asset_credentials.py --check-local
```

If local `llmworkbench` is unreachable, start it locally (e.g. `backend\main.py --model gemma-3-1B-it-QAT-Q4_0.gguf`) rather than falling back to unexpanded prompts.

---

## 2. Start Early, Inspect Between Stages, Track Continuity

1. **Scope from the design, not a fixed quota:** Only generate hero surfaces and high-value 2D/audio assets the design actually needs. Repeated props, collision proxies, decals, and VFX geometry stay procedural.
2. **Track pending work in `artifacts/game-progress.md`:** Record active intent, constraints, completed asset paths, pending local/cloud job IDs and checkpoints, open defects, and next actions. When the user adjusts requirements mid-build, update pending work and preserve valid completed assets instead of regenerating from scratch.
3. **Inspect between dependent stages:**
   - Inspect 2D concepts before launching image-to-3D.
   - Inspect raw/cleaned 3D meshes (`look()` / preview renders) before spending time or GPU/credits on rigging and animation retargeting.
   - Verify scale, pivot, silhouette, and motion in a **representative playable scene** before expanding into full enemy/prop families.
4. **Keep independent work moving:** Run gameplay, HUD, camera, and shader work in parallel while long local GPU (Effigy) or cloud jobs run.

---

## 3. Failure Classification & Recovery Policy

Classify every failure before deciding whether to retry, switch to a local alternative, or stop. A single transient error is never permission to silently downgrade art to placeholders.

| Evidence / Failure Class | Required Action |
| :--- | :--- |
| **Local backend down (`llmworkbench`, Effigy MCP, Blender MCP unreachable)** | Attempt documented local service startup or report the exact start command. Continue independent code/gameplay work meanwhile; do not silently ship primitive placeholders as final art. |
| **Optional cloud credentials missing after probe (`MISSING`)** | Stay cleanly on the **Local-First + Gemini-First default stack** above. Disclose any cloud-only limitation honestly; never invent credentials. |
| **Authentication / permission rejected (`401` / `403`)** | Verify the documented env variable name or plugin sign-in (`list_plugin_accounts`) without exposing secrets. Do not mislabel auth errors as quota/credit exhaustion. |
| **Credits / quota exhausted (`402` / `429` quota)** | Preserve all completed outputs and job IDs, halt further paid retries, route remaining assets to local Effigy / Blender / Poly Haven / procedural Web Audio, and mark only cloud-dependent work as blocked. |
| **Invalid input, unsupported model version, or unriggable pose (`400` / `422`)** | Fix the prompt, aspect ratio, or pose (symmetric T/A-pose, single fused mesh, no fused props) and retry that specific step. A rejected request is not proof the provider is unavailable. |
| **Transient timeout, rate limit (`429` burst), or network drop during status/download** | Retry **safe read/download operations** with bounded backoff (respecting `Retry-After`). Refresh expired download URLs from task status. Never submit a duplicate paid generation just because a poll timed out. |
| **Uncertain submission outcome (connection lost during paid POST)** | Reconcile local checkpoint or provider task history before issuing any new paid request. If no task ID can be recovered, report uncertainty to the user before risking a duplicate charge. |
| **Job succeeded but output is malformed (broken rig, bad alpha, wrong scale)** | Preserve the artifact, diagnose the exact stage (e.g., `fit_check` / `validate` / `validate_blender_asset.py` / `asset_report.py`), and retry only the failed stage within retry budget. |

---

## 4. Optional Cloud Service Connectors (Opt-In Only)

If you later choose to connect external cloud providers beyond your Gemini subscription and local models, configure only the keys you want as user environment variables (never commit keys or put them in browser-side game code).

### Mandatory Paid-Cloud Spend Confirmation Gate
Whenever a workflow routes to a **paid, metered third-party API** (e.g., Tripo, Meshy, ElevenLabs, Volcengine Ark / Seedream / Seedance, MiniMax), **stop and ask before the first billable call**:
1. **Pause:** Never silently submit a paid API job or reuse/guess an unapproved key.
2. **Quote in one message:** State the recommended provider and why, the API-key/pricing URL, and the **estimated batch cost** (`unit price × task count/duration`, plus retry allowance).
3. **Wait for explicit approval:** Spending is always the user's decision. If declined, stay cleanly on the **Local-First & Gemini-First** stack above and report any honest quality gap instead of silently shipping placeholders.
4. **Verify free checks first:** Run free local contract/smoke checks (e.g., `probe_asset_credentials.py`, `validate_blender_asset.py`, `rig-check`) before spending paid credits, and never write keys into JSONL tasks, logs, metadata, or git commits.

### A. Gemini API CLI (Optional Direct Scripting via `GEMINI_API_KEY`)
- **Env Var:** `GEMINI_API_KEY` (or `GOOGLE_API_KEY`).
- **GA Models (2026+):**
  - `gemini-3-pro-image` — hero concepts, crisp UI/title art, complex image-to-3D inputs (`1K`, `2K`, `4K`).
  - `gemini-3.1-flash-image` — fast textures, skies, multi-reference consistency, wide trim sheets/banners (`512px`–`4K`, supports `4:1` / `16:9`).
  - `gemini-3.1-flash-lite-image` — rapid draft icons and exploration (`512px`–`2K`).
- **Aspect ratios by role:** `1:1` textures/decals/icons/single-prop 3D inputs · `3:4` full-body T/A-pose character sheets · `16:9` / `21:9` skies & menu backdrops · `4:1` trim sheets & HUD banners.

### B. Sorceress GCS MCP (Already Wired in Antigravity MCP)
- **Tools:** `sorceress_generate_image`, `sorceress_generate_3d_model`, `sorceress_rig_3d_model`, `sorceress_generate_animation`, `sorceress_generate_material`, `sorceress_generate_sfx`, `sorceress_generate_music`, `sorceress_generate_speech`.
- **Use when:** You are signed into the Sorceress MCP plugin (`sorceress_ping`) and want cloud 2D/3D/audio without managing separate provider keys.

### C. Tripo OpenAPI v3 (Optional Cloud 3D + Rigging via `TRIPO_API_KEY`)
- **Env Var:** `TRIPO_API_KEY` (`https://openapi.tripo3d.ai/v3`).
- **Key production guardrails if enabled:**
  - Always inspect the generated mesh (`rendered_image` / preview) before spending rigging credits.
  - Run free `POST /v3/animations/rig-check` first; never force-rig when `riggable=false`.
  - Route humanoids to `v3.0-20260909` (supports `tripo`, `mixamo`, `unity`, `unreal`, `vrm` specs) and creatures to `v2.5-20260210`.
  - Validate the rig GLB before retargeting; avoid `--animate-in-place` (strip horizontal `Root.position` X/Z on import in Three.js instead).
  - Always checkpoint task IDs on disk and resume rather than resubmitting.

### D. ElevenLabs API (Optional Cloud SFX / Music / Voice via `ELEVENLABS_API_KEY`)
- **Env Var:** `ELEVENLABS_API_KEY`.
- **Key defaults if enabled:**
  - SFX: `eleven_text_to_sound_v3` (`0.1–30s`, `mp3_44100_128`, `--loop` for `8–30s` ambience beds).
  - Music: `music_v2_5` (`--instrumental` or chunked `composition_plan` JSON for seamless loops).
  - Voice: `eleven_v4` (inline tags `[whispers]`, `[shouts]`—omit legacy `--style` param); use speech-to-speech (`eleven_multilingual_sts_v2`) + audio isolation when timing/acting matters.

### Setting Optional Keys (Windows PowerShell — User Persistent)
```powershell
[Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "...", "User")
# Optional third-party connectors (only if desired):
# [Environment]::SetEnvironmentVariable("TRIPO_API_KEY", "...", "User")
# [Environment]::SetEnvironmentVariable("ELEVENLABS_API_KEY", "...", "User")
```
Restart the terminal / IDE after setting persistent variables, then verify with `python scripts/probe_asset_credentials.py --check-local`.
