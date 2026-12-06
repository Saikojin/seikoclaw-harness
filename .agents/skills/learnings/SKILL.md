---
name: learnings
description: Captures session-specific technical insights, mistakes, and patterns
  into memory.
author: Saikojin (SeikoClaw)
---

# Learnings Skill

## Goal
To crystallize technical "gotchas," architectural patterns, and process improvements discovered during a session into permanent agent memory.

## Workflow
1. **Distill**: Analyze the session and identify pitfalls, dependency solutions, or structural rules.
2. **Tag & Mark**:
   - **Runtime provenance tags**: `runtime:agy`, `runtime:claude`, `runtime:codex`, `runtime:cli` (plus role/swarm tags when running in a swarm).
   - **Explicit reflection markers**: Emit `[SEIKOCLAW:LEARN]`, `[SEIKOCLAW:EVOLVE skill=<name>]`, or `[SEIKOCLAW:REFLECT skill=<name>]` to trigger targeted capture or skill evolution.
   - **Structural triggers**: Completed Swarm runs or verified Plan/Execute error-recovery runs automatically qualify for capture.
3. **Promote Mechanical Corrections to Checks (Rule 05)**:
   - Classify any user correction via `python scripts/promote_correction_check.py --kind classify --correction "<text>" --json`.
   - Emit `[SEIKOCLAW:CHECK]` when a correction should become a guard pattern (`--kind guard`), pytest regression (`--kind pytest`), or linter check rather than an OpenBrain note alone.
4. **Update**: Create/Update Knowledge Items (KIs) in `.master_wiki/`.
5. **Sync & Capture**:
   - Automatic via AGY/Claude `Stop` hooks, or manually via:
     `python seikoclaw.py capture --runtime <platform> [--transcript ... | --decisions decisions.tsv | --summary "..."] [--reflect]`
   - For trajectory-based reflection: `python seikoclaw.py reflect --trajectory <file>`
   - Staged skill updates are written to `.agents/skills/.candidates/` and reviewed with `seikoclaw skill --diff` / `seikoclaw skill --promote`.

## Boundaries
- Keep learnings specific, actionable, and grounded in observed tool output or code.
- Never promote staged candidates from `.agents/skills/.candidates/` without reviewing `seikoclaw skill --diff`.

## Checklists
- [ ] Learnings are specific and actionable.
- [ ] `.master_wiki/` is updated with relevant standards.
- [ ] Openbrain memory is updated.
