import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from openbrain.gates import GateEngine
from openbrain.playbooks import get_playbook
from openbrain.task_graph import TaskGraph

REPO_ROOT = Path(__file__).resolve().parent.parent


def _sample_contract() -> dict:
    return {
        "schema": "seikoclaw.app_contract.v1",
        "contract_version": 1,
        "app_module": "OrderCheckoutCore",
        "surface_type": "web",
        "state": [
            {"name": "order_status", "type": "enum", "values": ["draft", "confirmed", "shipped", "cancelled"]},
        ],
        "endpoints": [
            {"name": "create_order", "method": "POST", "path": "/api/orders", "status_codes": [201, 400, 401]},
        ],
        "events": [
            {"name": "order_confirmed", "payload": {"order_id": "string"}},
        ],
        "commands": [
            {"name": "submit_order", "params": {"payment_method_id": "string"}, "error_states": ["empty_cart"]},
            {"name": "cancel_order", "params": {"order_id": "string"}, "error_states": ["already_shipped"]},
        ],
        "ui_states": ["loading", "empty", "worst_case"],
        "public_api_paths": [
            "src/orders/OrderService.ts",
            "src/api/orders",
        ],
    }


def test_contract_sync_blocks_drift_and_allows_same_commit_update():
    tmp = Path(tempfile.mkdtemp())
    try:
        contract_file = tmp / "app_contract.json"
        contract_file.write_text(json.dumps(_sample_contract(), indent=2), encoding="utf-8")

        # 1. Public API modified WITHOUT updating contract -> MUST FAIL
        proc_fail = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "check_contract_sync.py"),
                "--contract", str(contract_file),
                "--root", str(tmp),
                "--changed-files", "src/orders/OrderService.ts",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_fail.returncode == 1
        data_fail = json.loads(proc_fail.stdout)
        assert data_fail["ok"] is False
        assert data_fail["sync_violation"] is True
        assert "src/orders/OrderService.ts" in data_fail["touched_public_paths"]

        # 2. Public API modified WITH contract in same commit -> MUST PASS
        proc_pass = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "check_contract_sync.py"),
                "--contract", str(contract_file),
                "--root", str(tmp),
                "--changed-files", "src/api/orders/router.ts", "app_contract.json",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_pass.returncode == 0
        data_pass = json.loads(proc_pass.stdout)
        assert data_pass["ok"] is True
        assert data_pass["contract_modified"] is True

        # 3. Unrelated internal file modified -> MUST PASS without contract touch
        proc_internal = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "check_contract_sync.py"),
                "--contract", str(contract_file),
                "--root", str(tmp),
                "--changed-files", "src/internal/logger.ts",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_internal.returncode == 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_spec_coverage_guard_names_missing_items_and_passes_when_covered():
    tmp = Path(tempfile.mkdtemp())
    try:
        contract_file = tmp / "app_contract.json"
        contract_file.write_text(json.dumps(_sample_contract(), indent=2), encoding="utf-8")
        tests_dir = tmp / "tests"
        tests_dir.mkdir()

        # Partial test file missing cancel_order error state, 401 status, and worst_case UI state
        partial_test = tests_dir / "test_orders.py"
        partial_test.write_text(
            """
def test_create_order_happy_and_bad_request():
    # Tests create_order 201 and 400 plus submit_order and empty_cart
    assert submit_order("pm_1") == "order_confirmed"
    assert submit_order("empty_cart") is not None
    assert create_order(201) and create_order(400)
    assert cancel_order("ord_1")
    states = ["loading", "empty"]
""",
            encoding="utf-8",
        )

        proc_missing = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "check_spec_coverage.py"),
                "--contract", str(contract_file),
                "--tests", str(tests_dir),
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_missing.returncode == 1
        rep_missing = json.loads(proc_missing.stdout)
        assert rep_missing["ok"] is False
        assert "command:cancel_order:error:already_shipped" in rep_missing["missing"]
        assert "endpoint:create_order:status:401" in rep_missing["missing"]
        assert "ui_state:worst_case" in rep_missing["missing"]

        # Add tests for the exact missing items
        (tests_dir / "test_edge_cases.py").write_text(
            """
def test_missing_edge_cases():
    # covers: endpoint:create_order:status:401
    assert cancel_order("already_shipped") == "rejected"
    assert render("worst_case") is not None
""",
            encoding="utf-8",
        )

        proc_full = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "check_spec_coverage.py"),
                "--contract", str(contract_file),
                "--tests", str(tests_dir),
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_full.returncode == 0
        rep_full = json.loads(proc_full.stdout)
        assert rep_full["ok"] is True
        assert rep_full["coverage_pct"] == 100.0
        assert rep_full["missing"] == []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_app_probe_script_validation_cli():
    tmp = Path(tempfile.mkdtemp())
    try:
        valid_probe = tmp / "valid_probe.json"
        valid_probe.write_text(
            json.dumps(
                {
                    "steps": [
                        {"action": "seed", "value": 42},
                        {"action": "setState", "state": "worst_case"},
                        {"action": "click", "selector": "#checkout-btn"},
                        {"action": "eval", "expression": "window.__APP_TEST_HOOKS__.getDiagnostics().state", "expect": "worst_case"},
                        {"action": "auditLayout"},
                        {"action": "screenshot", "name": "worst-case"},
                    ]
                }
            ),
            encoding="utf-8",
        )
        proc_ok = subprocess.run(
            ["node", str(REPO_ROOT / "scripts" / "app_probe.mjs"), "--validate-script", str(valid_probe), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_ok.returncode == 0
        assert json.loads(proc_ok.stdout)["ok"] is True

        bad_probe = tmp / "bad_probe.json"
        bad_probe.write_text(
            json.dumps({"steps": [{"action": "click"}, {"action": "teleport"}]}),
            encoding="utf-8",
        )
        proc_bad = subprocess.run(
            ["node", str(REPO_ROOT / "scripts" / "app_probe.mjs"), "--validate-script", str(bad_probe), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_bad.returncode == 1
        bad_out = json.loads(proc_bad.stdout)
        assert bad_out["ok"] is False
        assert len(bad_out["errors"]) == 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_gate_enforces_author_cannot_self_approve_and_failure_scenario_filter():
    tmp = Path(tempfile.mkdtemp())
    db_path = str(tmp / "gates_upgrade.db")
    try:
        graph = TaskGraph(db_path)
        gates = GateEngine(graph)

        # 1. QA Gate rejects self-approval, accepts fresh reviewer
        t_qa = graph.create_task("Checkout Flow", gate_type="qa", author_id="agent-builder-1")
        ok_self, msg_self = gates.certify_qa_gate(t_qa, engineer_signature="agent-builder-1")
        assert ok_self is False
        assert "cannot self-approve" in msg_self

        ok_fresh, _ = gates.certify_qa_gate(t_qa, engineer_signature="Seikojin-QA-Fresh")
        assert ok_fresh is True

        # 2. Spec review & Disproof gates reject self-approval
        t_spec = graph.create_task("Write Spec", gate_type="spec_review", author_id="spec-author")
        ok_spec_self, msg_spec_self = gates.certify_spec_review_gate(t_spec, spec_path="docs/a.md", reviewer="spec-author")
        assert ok_spec_self is False
        assert "cannot self-approve" in msg_spec_self

        t_disp = graph.create_task("Check Vuln", gate_type="disproof")
        graph.set_author(t_disp, "hunter-agent")
        ok_disp_self, msg_disp_self = gates.certify_disproof_gate(t_disp, verifier="hunter-agent")
        assert ok_disp_self is False
        assert "cannot self-approve" in msg_disp_self

        # 3. Adversarial gate: failure_scenario filter downgrades speculative noise, blocks real failure scenarios
        t_adv = graph.create_task("Payment Adapter", gate_type="adversarial", author_id="coder-agent")
        ok_adv_self, _ = gates.certify_adversarial_gate(t_adv, reviewer_model="coder-agent")
        assert ok_adv_self is False

        # Speculative high-severity finding WITHOUT a failure_scenario is downgraded as noise
        ok_noise, _ = gates.certify_adversarial_gate(
            t_adv,
            reviewer_model="fresh-reviewer-opus",
            findings=[{"severity": "high", "message": "Possible Feature Envy in helper"}],
            has_blocking_issues=True,
            require_failure_scenarios=True,
        )
        assert ok_noise is True
        task_row = graph.get_task(t_adv)
        assert len(task_row["gate_metadata"]["downgraded_noise_findings"]) == 1

        # Concrete high-severity finding WITH a failure_scenario MUST BLOCK
        t_adv2 = graph.create_task("Refund Adapter", gate_type="adversarial", author_id="coder-agent")
        ok_real, msg_real = gates.certify_adversarial_gate(
            t_adv2,
            reviewer_model="fresh-reviewer-opus",
            findings=[
                {
                    "severity": "high",
                    "message": "Double refund on concurrent retry",
                    "failure_scenario": "Two simultaneous POST /refunds with same idempotency key bypass status check and issue 2x credit.",
                }
            ],
            has_blocking_issues=True,
            require_failure_scenarios=True,
        )
        assert ok_real is False
        assert "REJECTED" in msg_real
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_feature_playbook_and_sandbox_prototype_branch_wired():
    pb = get_playbook("feature")
    assert pb is not None
    joined = " ".join(s["title"] + " " + s["description"] for s in pb["steps"])
    assert "app_contract.json" in joined
    assert "prototype.html" in joined
    assert "check_spec_coverage.py" in joined
    assert "app_probe.mjs" in joined

    assert (REPO_ROOT / ".agents" / "skills" / "prototype" / "SANDBOX.md").exists()
    assert (REPO_ROOT / "references" / "app-contract.md").exists()
    assert (REPO_ROOT / "references" / "deterministic-app-hooks.md").exists()
