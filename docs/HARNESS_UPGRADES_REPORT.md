# SeikoClaw Harness Upgrade Report: Six Lessons for Building Software with Agents

**Date:** 2026-11-30  
**Scope:** Expanding six high-leverage game-engineering agent lessons into universal software development guardrails across SeikoClaw's contracts, coverage guards, deterministic hooks, interactive browser probes, fresh-context gates, and standalone HTML feature prototypes.

---

## Executive Summary

Lessons originally forged while building deterministic games with coding agents (*write the contract before the code, make tests the specification, make everything deterministic, give agents eyes and hands, review with a fresh context, build real slices early*) apply just as sharply to web applications, APIs, desktop suites, and CLI tools.

This upgrade wave operationalizes all six lessons as executable, testable harness primitives—not passive prompt advice—and documents the concrete engineering lessons surfaced during implementation.

---

## The Six Upgrades Delivered

| # | Lesson | What We Built | Verification |
| :--- | :--- | :--- | :--- |
| **01** | **Write the contract before the code** | Universal [`references/app-contract.md`](../references/app-contract.md) (`seikoclaw.app_contract.v1`), executable same-commit validator [`scripts/check_contract_sync.py`](../scripts/check_contract_sync.py), and contract-freeze step in [`implement-spec/SKILL.md`](../.agents/skills/implement-spec/SKILL.md). | Blocks commits modifying `public_api_paths` without updating `app_contract.json`; passes when co-updated or when only internal files change. |
| **02** | **Make tests the specification** | Executable Spec Coverage Guard [`scripts/check_spec_coverage.py`](../scripts/check_spec_coverage.py) + upgraded two-layer [`coverage-loop/SKILL.md`](../.agents/skills/coverage-loop/SKILL.md). | Fails with exit code 1 and names every uncovered contract command, error state, endpoint HTTP status, event, and UI state. |
| **03** | **Make everything deterministic** | General-app [`references/deterministic-app-hooks.md`](../references/deterministic-app-hooks.md) (`window.__APP_TEST_HOOKS__`), updated [`references/evidence-manifest.md`](../references/evidence-manifest.md), and frame-indexed `stepFrames()` + offline audio support in [`templates/bot-playtest.template.ts`](../templates/bot-playtest.template.ts). | Replaces wall-clock `waitForTimeout(ms)` drift with fixed-timestep frame stepping and virtual clocks/fixtures. |
| **04** | **Give agents eyes and hands** | Universal interactive probe runner [`scripts/app_probe.mjs`](../scripts/app_probe.mjs) (`play.eval` / `app.eval` for any URL or local `.html` prototype) wired into [`seikojin-qa/SKILL.md`](../.agents/skills/seikojin-qa/SKILL.md). | Runs scripted clicks/fills/keystrokes, live JS `eval` assertions, DOM overflow/overlap/broken-image audits, and screenshots in one command. |
| **05** | **Review with a fresh context** | Structural `author_id != reviewer` enforcement in [`openbrain/task_graph.py`](../openbrain/task_graph.py) & [`openbrain/gates.py`](../openbrain/gates.py) across QA, Adversarial, Spec Review, and Disproof gates + **"Failure Scenario or Drop It"** rule in [`code-review/SKILL.md`](../.agents/skills/code-review/SKILL.md) and [`interrogate/SKILL.md`](../.agents/skills/interrogate/SKILL.md). | Rejects author self-approval; `require_failure_scenarios=True` downgrades speculative blocking noise while preserving concrete failure scenarios. |
| **06** | **Build real slices early** | Standalone single-file HTML Feature Prototype branch [`SANDBOX.md`](../.agents/skills/prototype/SANDBOX.md) added to [`prototype/SKILL.md`](../.agents/skills/prototype/SKILL.md) and wired into the `feature` and `spec-driven` playbooks in [`openbrain/playbooks.py`](../openbrain/playbooks.py). | Lets humans and agents test `Happy`, `Empty`, `Error`, `break-ui Worst-Case`, and `10× Scale Stress` in `.scratch/<feature>/prototype.html` before production integration. |

---

## Lessons Learned During Implementation

1. **Structural gates beat polite conventions.**
   Previously, *"the author shouldn't approve its own work"* lived only in skill prose. Adding `author_id` to `task_nodes` (with an idempotent SQLite `ALTER TABLE` migration) and checking `_check_independent_reviewer()` inside `GateEngine` made self-approval mathematically impossible across all four certification methods—with zero breaking changes to existing databases.

2. **Flag-name drift between docs and scripts happens fast.**
   While updating `implement-spec/SKILL.md` and `scripts/check_contract_sync.py`, a single-word flag mismatch (`--git-range` vs. `--git-diff`) crept in immediately. Supporting `--git-diff` with `--git-range` as a clean alias and verifying real CLI invocation via subprocess tests eliminated the drift before shipping.

3. **Backward-compatible playbook enrichment prevents test churn.**
   `tests/test_playbooks.py` pins exact DAG step counts (`bug-fix`: 6, `spec-driven`: 7, `security-audit`: 6). Enriching `feature` (5 steps) and `spec-driven` (7 steps) in place—wiring in `app_contract.json`, `.scratch/<feature>/prototype.html`, `check_spec_coverage.py`, and `app_probe.mjs`—kept every existing DAG test green without fragile compatibility shims.

4. **Release checksum manifests immediately catch forgotten surface updates.**
   Adding `scripts/check_contract_sync.py`, `scripts/check_spec_coverage.py`, and `scripts/app_probe.mjs` and modifying `openbrain/gates.py`, `openbrain/task_graph.py`, and `openbrain/playbooks.py` expanded the tracked core execution surface to **55 files**. Running `python scripts/checksums.py && python scripts/checksums.py --check` caught a pre-existing drift in `scripts/build_agy_plugin.py` and brought `CHECKSUMS.txt` back to 100% integrity.

5. **Standalone HTML prototypes unify game dev and general app dev.**
   `game-prototype-builder` already proved how fast single-file `.html` sandboxes uncover feel and scaling defects. Promoting that exact pattern into `prototype/SANDBOX.md`—complete with `break-ui` worst-case presets, `10× Scale Stress`, live `performance.now()` readouts, `window.__APP_TEST_HOOKS__`, and one-click decision export—turns early dogfooding into a first-class workflow for *every* application feature.

---

## Verification Proof

- **New behavioral test suite:** `tests/test_six_lessons_upgrades.py` (5 end-to-end tests exercising CLI subprocesses for `check_contract_sync.py`, `check_spec_coverage.py`, `app_probe.mjs --validate-script`, OpenBrain `author_id != reviewer` and `require_failure_scenarios=True` gates, and `feature` playbook wiring).
- **Release integrity:** `python scripts/checksums.py --check` passed across all 55 core harness files.
- **Cross-platform vendored bundle integrity:** Added `.gitattributes` (`-text` on `.agents/skills/*/assets/vendor/**` and `*.bundled.js`) and restored exact upstream LF bytes for `elk.bundled.js` so Windows `core.autocrlf=true` no longer corrupts SHA-256 pinned upstream bundles (`135/135` tests passing).
