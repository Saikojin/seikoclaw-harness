---
description: "Workflow to synchronize local DevWorkspace context state with the SpacetimeDB Openbrain database."
---

# Sync to Openbrain Workflow

## Overview
This workflow connects the DevWorkspace local agent to the user's SpacetimeDB Openbrain backend to synchronize knowledge.

## Prerequisites
- The SpacetimeDB CLI (`spacetime`) must be installed.
- The `openbrain` module must be accessible on SpacetimeDB.

## Steps

1. **Automatic Hooks (`SessionStart` & `Stop`)**
   - **`SessionStart` recall hook**: Automatically queries Openbrain at session start to surface relevant memories, past mistakes, and project context.
   - **`Stop` hook**: Automatically captures session learnings and triggers reflection when a session or swarm completes.

2. **Portable CLI Capture & History Sync**
   - Capture a session manually:
     `python seikoclaw.py capture --runtime <platform> [--transcript ... | --decisions decisions.tsv | --summary "..."] [--reflect]`
   - Backfill or sync historical transcripts:
     `python seikoclaw.py sync-history`

3. **Direct SpacetimeDB Fallback**
   If needed, invoke SpacetimeDB directly via `run_command`:
   - Insert: `spacetime call openbrain insert_memory '{"content": "...", "tier": "Shortterm"}'`
   - Verify: `spacetime sql openbrain "SELECT * FROM memories ORDER BY created_at DESC LIMIT 1"`
