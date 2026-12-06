---
description: "Executor & Verifier Workflow: Implements a single task, tests it, and auto-corrects on failure up to N times."
---

# Executor Workflow

## Goal
To rapidly implement a technical task and automatically verify it without distracting the user with intermediate failures. 

## Prerequisites
- A singular, well-defined task (from the Architect workflow or `task.md`).
- SeikoClaw CLI (`seikoclaw.py`) and Openbrain initialized.

## Steps

0. **Recall Context & Pre-flight**
   - Query Openbrain for similar past tasks: `python seikoclaw.py memory --query "[task description]"`
   - **Token Pre-flight**: If the task involves modifying files > 1000 lines, use `token_estimator.py` to check current size.
   - **Chunking Rule**: Prefer `multi_replace_file_content` for specific lines over full-file rewrites to keep output < 24,000 tokens per implementation step.

1. **Implementation**
   - Write the required code adjustments using `replace_file_content` or `multi_replace_file_content`.
   - Write the automated test harness for the change if one doesn't exist.

2. **Automated Verification & Real-User Surface Check (Rules 01 & 02)**
   // turbo-all
   Run the test command associated with the code and capture runtime proof (`--evidence` or `--verify-cmd`).
   - Example Python `run_command`: `pytest test_file.py`
   - Example Node `run_command`: `npm test -- -t "component_name"`
   - **Real-User Verification (Rule 02)**: For user-facing UI, CLI, or game changes, drive the real surface via project-local `/verify` or `[E2E_CONTRACT]` (non-headless / real inputs) before handoff.

3. **Correction & Retry (The Micro-Loop)**
   If the command fails:
   - Read the error log from the command output.
   - Formulate a fix, apply it.
   - Rerun the verification.
   - **Self-correct up to a maximum of 3 times**. 
   - **Context Check**: Use `python seikoclaw.py loop` logic to ensure we aren't exceeding the token budget during retries.
   - **Correction-to-Check Promotion (Rule 05)**: If a failure or user correction revealed a repeatable error class, promote it via `scripts/promote_correction_check.py` (regression test or guard pattern) before closing.

4. **Independent QA Handoff & Capture (Rule 03)**
   - If passes:
     - Update `task.md` to `[x]`, commit changes.
     - **Transition to Independent QA**: Never self-mark gated work `"Done"`. Hand off to an independent grader (`seikojin-qa` or `/interrogate`, `author != reviewer`) with runtime proof (`--evidence` or `--verify-cmd`):
       `python seikoclaw.py kanban --task [ID] --status "In QA"`
     - **Auto-Capture & Visual Recap**: Run `python auto_capture.py` to save session state/new skills to Openbrain and automatically generate a visual recap (`python seikoclaw.py recap`).
     - Display the local bridge URL for the visual recap and QA handoff evidence to the user.
   - If fails 3 times: 
     - **Update Kanban**: `python seikoclaw.py kanban --task [ID] --status "Blocked"`
     - Stop and generate an "Error Report" outlining the final failure trace, alerting the user for manual review.
