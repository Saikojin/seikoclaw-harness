"""
Declarative Execution Playbooks for SeikoClaw OpenBrain Engine.
Adapted from Lauren Tan's pstack playbooks for high-rigor, verified engineering.
"""

from typing import Dict, List, Any, Optional

PLAYBOOKS: Dict[str, Dict[str, Any]] = {
    "bug-fix": {
        "name": "bug-fix",
        "description": "Reproduce a defect, root-cause it, fix with runtime evidence, verify blast radius, and deslop.",
        "steps": [
            {
                "title": "Repro Defect (Failing Evidence)",
                "description": "Write or run a minimal reproduction script/test that triggers the failure. Capture failing output.",
                "task_type": "wisp",
                "gate_type": "test"
            },
            {
                "title": "Root Cause Investigation (/how, /why)",
                "description": "Trace symptom to underlying root cause. Identify exact broken invariant. Do not add symptom patches.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Implement Root Cause Fix",
                "description": "Implement minimal fix adhering to Laziness Protocol and Boundary Discipline.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Verify Passing State (Passing Evidence)",
                "description": "Re-run the reproduction test to prove the defect is resolved with real runtime output, attach evidence artifact, and run real-user path check (/verify or [E2E_CONTRACT]) when user-facing.",
                "task_type": "wisp",
                "gate_type": "test"
            },
            {
                "title": "Blast Radius & Regression Audit (/blast-radius)",
                "description": "Audit callers crossing module boundaries and execute full test suite to guarantee zero regressions.",
                "task_type": "wisp",
                "gate_type": "qa"
            },
            {
                "title": "Anti-Slop Clean (/no-comments, /deslop)",
                "description": "Strip noisy comments, remove dead weight and single-caller wrappers, convert invariants to assertions, and promote any repeatable correction/error class via scripts/promote_correction_check.py or permanent regression test (Rule 05).",
                "task_type": "wisp",
                "gate_type": None
            }
        ]
    },
    "feature": {
        "name": "feature",
        "description": "Build new or changed capability: contract first, optional standalone HTML feature prototype, pure core logic, spec-coverage guard, interactive probe, and fresh-context QA.",
        "steps": [
            {
                "title": "Model Domain Data Structures & Freeze Public Contract (app_contract.json)",
                "description": "Define core types, schemas, invariants, and app_contract.json (references/app-contract.md) before coding. Validate with scripts/check_contract_sync.py.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Interactive HTML Feature Prototype (.scratch/<feature>/prototype.html)",
                "description": "For interactive or uncertain flows, build a standalone single-file HTML sandbox (/prototype SANDBOX.md) with worst-case and 10x scale presets to iron out UX friction and perf cliffs before production integration.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Boundary Interfaces, Deterministic Hooks & Pure Core Logic",
                "description": "Implement public boundary interfaces, __APP_TEST_HOOKS__ (references/deterministic-app-hooks.md), and pure core logic. Update app_contract.json in the same commit as any public API change.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Spec Coverage Guard & Behavioral Tests (/tdd, /coverage-loop)",
                "description": "Write behavioral unit/integration tests and run scripts/check_spec_coverage.py + scripts/check_contract_sync.py so every contract command, error state, event, and UI state is covered.",
                "task_type": "wisp",
                "gate_type": "test"
            },
            {
                "title": "Interactive Probe, Fresh-Context Review & Anti-Slop Hardening",
                "description": "Drive real user surface via /verify, [E2E_CONTRACT], or scripts/app_probe.mjs; run independent fresh-context QA review (author != approver, fail-closed) with --evidence or --verify-cmd; clean diff with /deslop and certify QA gate.",
                "task_type": "wisp",
                "gate_type": "qa"
            }
        ]
    },
    "hillclimb": {
        "name": "hillclimb",
        "description": "Sustained, scientific metric optimization looping hypotheses with 1-commit-per-win.",
        "steps": [
            {
                "title": "Establish Baseline Measurement",
                "description": "Profile current performance/metric with /benchmark-checklist and /explain-the-number.",
                "task_type": "wisp",
                "gate_type": "test"
            },
            {
                "title": "Formulate Focused Hypothesis",
                "description": "Identify single bottleneck limiter and specify precise optimization mechanism.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Apply Optimization",
                "description": "Implement single change in isolated sandbox branch.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Measure Delta & Verify Limitation",
                "description": "Run benchmark suite. Verify measured gain against baseline. Reject if no statistically valid gain.",
                "task_type": "wisp",
                "gate_type": "test"
            },
            {
                "title": "Log Decision Trail & Commit (/show-me-your-work)",
                "description": "Record hypothesis, baseline, delta, and verdict in decision trail. Commit single win.",
                "task_type": "wisp",
                "gate_type": None
            }
        ]
    },
    "refactoring": {
        "name": "refactoring",
        "description": "Behavior-preserving structural migration to converge directly on target architecture.",
        "steps": [
            {
                "title": "Characterization Testing",
                "description": "Ensure existing behavior is completely locked in by automated tests before touching code.",
                "task_type": "wisp",
                "gate_type": "test"
            },
            {
                "title": "Subtract Dead Weight (/deslop)",
                "description": "Delete unused helpers, stubs, and redundant layers before restructuring.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Structural Migration",
                "description": "Migrate module to target architecture in one clean wave.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Delete Legacy APIs & Callers",
                "description": "Update all callers and delete legacy API in the same wave. No temporary bridge shims.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Verify Parity & Blast Radius",
                "description": "Prove 100% test pass rate and behavior preservation across all dependent modules.",
                "task_type": "wisp",
                "gate_type": "qa"
            }
        ]
    },
    "visual-parity": {
        "name": "visual-parity",
        "description": "Pixel-exact UI equivalence between implementation and design reference.",
        "steps": [
            {
                "title": "Capture Baseline State",
                "description": "Take automated screenshot / DOM layout snapshot of reference target.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Inspect Visual Deltas",
                "description": "Compare margins, font metrics, color contrasts, padding, and alignment.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Apply Visual Refinements",
                "description": "Apply targeted CSS/layout adjustments following Emil Kowalski motion and optical alignment.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Certify Visual Parity",
                "description": "Capture new screenshot and verify pixel-level parity against reference.",
                "task_type": "wisp",
                "gate_type": "qa"
            }
        ]
    },
    "shipping": {
        "name": "shipping",
        "description": "Independently verify green stack, execute adversarial interrogation, and land stack bottom-up.",
        "steps": [
            {
                "title": "Independent Stack Verification",
                "description": "Re-run full clean test suite on each commit/PR in stack bottom-up.",
                "task_type": "wisp",
                "gate_type": "test"
            },
            {
                "title": "Adversarial Interrogation (/interrogate)",
                "description": "Perform multi-model red-team review on cumulative diff. Zero blocking issues required.",
                "task_type": "wisp",
                "gate_type": "adversarial"
            },
            {
                "title": "Land Verified Stack",
                "description": "Merge contiguous green verified run to main. Update project state in OpenBrain.",
                "task_type": "wisp",
                "gate_type": "human"
            }
        ]
    },
    "spec-driven": {
        "name": "spec-driven",
        "description": "Spec-Driven Development (SDD) pipeline: upstream concept ideation, technical spec authoring, 5-stage isolated Goldfish review, task decomposition, and verified runtime implementation.",
        "steps": [
            {
                "title": "Concept Brief & Upstream Ideation (/before-building, /to-spec)",
                "description": "Anchor problem statement, explore architectural alternatives, and draft concept brief with goals and non-goals.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Draft Technical Specification & Public Contract (docs/designs/<feature>.md, app_contract.json)",
                "description": "Draft complete technical specification and freeze app_contract.json (or mechanic_contract.json). Optionally prototype interactive flows in .scratch/<feature>/prototype.html (/prototype SANDBOX.md) to settle UX and perf details early.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "5-Stage Isolated Spec Review (/spec-review)",
                "description": "Spawn isolated subagents across 5 review stages (Zoom Out -> Comprehension -> Critic -> Intermediate Zoom Out -> Implementation Readiness).",
                "task_type": "wisp",
                "gate_type": "spec_review"
            },
            {
                "title": "Resolve Review Findings & Triage (/grill-me)",
                "description": "Address reviewer feedback, resolve discrepancies, update specification, and certify zero blocking issues.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Decompose into Verifiable Implementation Tasks (/architect)",
                "description": "Break verified specification into dependency DAG tasks with exact test commands and non-headless E2E contracts.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Implement Domain Logic & Behavioral Tests (/tdd)",
                "description": "Implement core domain data models and business logic in isolated sandbox with automated behavioral tests.",
                "task_type": "wisp",
                "gate_type": "test"
            },
            {
                "title": "Clean Slate & Seikojin QA Certification (/seikojin-qa)",
                "description": "Execute Clean Slate wipe, verify primary Rabbit Path, and certify 100% stable pass rate with zero visual defects.",
                "task_type": "wisp",
                "gate_type": "qa"
            }
        ]
    },
    "security-audit": {
        "name": "security-audit",
        "description": "Multi-phase defensive security audit pipeline (Cloudflare methodology): reconnaissance, coverage-led hunting, adversarial disproof gating, schema-validated findings, record verification, and neutral reporting.",
        "steps": [
            {
                "title": "Reconnaissance & Boundary Mapping (architecture.md, coverage-ledger.json)",
                "description": "Map system architecture, trust boundaries, entry points, and initialize coverage-ledger.json validated via validate-coverage-ledger.cjs.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Coverage-Led Hunting Across Attack Classes (/cloudflare-security-audit)",
                "description": "Dispatch isolated hunters across ledger units (AI/LLM, Binary, HTTP/Auth, Client) to identify candidate vulnerabilities.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Candidate Validation via Adversarial Disproof (/gate:disproof)",
                "description": "Deploy fresh isolated verifiers whose explicit goal is to disprove each candidate finding. Confirm only candidates that survive disproof with full source traces.",
                "task_type": "wisp",
                "gate_type": "disproof"
            },
            {
                "title": "Structured Output & Mechanical Schema Validation (validate-findings.cjs)",
                "description": "Compile findings.json partitioned into confirmed, needs_validation, and rejected, validated strictly against report-schema.json.",
                "task_type": "wisp",
                "gate_type": "test"
            },
            {
                "title": "Independent Record & Remediation Verification",
                "description": "Fresh agent verifies final source claims and validates smallest effective remediation patches.",
                "task_type": "wisp",
                "gate_type": None
            },
            {
                "title": "Target-Neutral Reporting (REPORT.md, FINDINGS-DETAIL.md)",
                "description": "Generate final markdown reports derived directly from verified records and ledger: executive summary, full traces, and validation plans.",
                "task_type": "wisp",
                "gate_type": "qa"
            }
        ]
    }
}


def get_playbook(name: str) -> Optional[Dict[str, Any]]:
    """Retrieves a playbook definition by name."""
    return PLAYBOOKS.get(name.lower().strip())


def list_playbooks() -> List[Dict[str, Any]]:
    """Returns a list of all available playbook summaries."""
    return [
        {"name": k, "description": v["description"], "step_count": len(v["steps"])}
        for k, v in PLAYBOOKS.items()
    ]
