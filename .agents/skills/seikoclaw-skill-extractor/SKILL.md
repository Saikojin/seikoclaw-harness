---
name: seikoclaw-skill-extractor
description: Actively generates reusable skills from completed sessions.
author: Saikojin (SeikoClaw)
---

# Seikoclaw Skill Extractor

## Goal
To capture repetitive, non-obvious, and codifiable procedures from a completed session and convert them into reusable `SKILL.md` files.

## Workflow
1. **Transcript & Trigger Review**: Analyze the session transcript, `decisions.tsv`, or summary for recurring workflows, completed Swarm runs, or verified Plan/Execute error-recovery runs.
2. **Candidate Evaluation**: Check if the workflow relies on non-obvious steps, specific prompts, or rigid rules that future agents would struggle to guess. Look for explicit markers (`[SEIKOCLAW:LEARN]`, `[SEIKOCLAW:EVOLVE skill=<name>]`, `[SEIKOCLAW:REFLECT skill=<name>]`) and runtime provenance tags (`runtime:agy`, `runtime:claude`, `runtime:codex`, `runtime:cli`, plus role/swarm tags).
3. **Skill Drafting & Reflection**: Draft or update a `SKILL.md` following the standard skill schema, or run:
   - `python seikoclaw.py capture --runtime <platform> [--transcript ... | --decisions decisions.tsv | --summary "..."] [--reflect]`
   - `python seikoclaw.py reflect --trajectory <file>`
4. **Staged Placement**: Stage candidate skills in `.agents/skills/.candidates/` first, then inspect and promote with `seikoclaw skill --diff` and `seikoclaw skill --promote` into `.agents/skills/`.

## Required Inputs
- The transcript or `walkthrough.md` of a completed session.

## Output Format
A valid `SKILL.md` with:
- `name` and `description` frontmatter.
- `# Goal`, `## Workflow`, `## Required Inputs`, `## Output Format`, `## Boundaries`.

## Boundaries
- Reject ordinary preferences (e.g., "always use black for formatting"). This is a rule, not a skill.
