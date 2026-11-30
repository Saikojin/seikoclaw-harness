---
name: coverage-loop
description: Iteratively writes behavioral tests and runs spec-coverage guards plus line/branch coverage tools until 100% contract coverage and target thresholds are met.
author: Saikojin (SeikoClaw)
aliases:
- coverage_loop
---

# Coverage Loop Skill ("Make Tests the Specification")

## Goal
Turn *"did you cover everything?"* from a manual checklist into an executable test that fails and names exactly what is missing—combining **Spec Coverage Guards** (every contract command, error state, event, endpoint status, and UI state) with **Line/Branch Coverage** until target thresholds are met.

## Workflow
1. **Target Identification**: Locate the project's `app_contract.json` (or `mechanic_contract.json`), `task.md`, and target test suite / coverage threshold (e.g., 100% spec-contract coverage + 90% branch coverage).
2. **Layer 1 — Spec Coverage Guard Loop**:
   - Run the spec coverage guard:
     ```bash
     python scripts/check_spec_coverage.py --contract app_contract.json --tests tests/
     ```
     *(Use `--strict-tags` when enforcing explicit `@spec-covers <id>` / `# covers: <id>` annotations.)*
   - For each missing item named by the guard (e.g. `command:cancel_order:error:already_shipped`, `endpoint:create_order:status:401`, `ui_state:worst_case`), write a **behavioral test** asserting real public-interface outcomes—never dummy mock returns.
   - Re-run until `check_spec_coverage.py` exits `0` with 0 missing items.
3. **Layer 2 — Line & Branch Coverage Loop**:
   - Run the language coverage tool (`pytest --cov`, `vitest --coverage`, `jest --coverage`).
   - Parse uncovered branches and error paths; write targeted behavioral tests for the highest-risk gaps.
   - Re-run the full suite; never leave failing or skipped tests.
4. **Completion**: Record both the `check_spec_coverage.py --json` summary and the line/branch coverage report in `task.md`.
