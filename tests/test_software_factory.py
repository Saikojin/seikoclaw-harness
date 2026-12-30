"""
Behavioral test suite for Gumloop Software Factory adoptions (Waves 1, 2, and 3):
  - Wave 1: Context bloat & duplicate rule auditor + 4-bucket PR outcome analytics
  - Wave 2: Problem fingerprinting, non-code closures, and declarative Factory Lines
  - Wave 3: Structured human escalations -> standing preferences, pluggable `agy` worker
            failover, and first-class GitHub tracker + bounded `pr-fix` loop
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from openbrain.factory_lines import FactoryLine, LineRunner, discover_factory_lines
from openbrain.gates import GateEngine
from openbrain.github_tracker import GitHubTracker, PRAutoFixer, format_pr_body
from openbrain.memory_engine import MemoryEngine
from openbrain.outcomes import OutcomeTracker
from openbrain.task_graph import TaskGraph, compute_problem_fingerprint
from openbrain.watchdog import HealthPatrol
from openbrain.worker_adapter import (
    AgyWorkerAdapter,
    BaseCodingWorker,
    ResilientWorkerRouter,
    ShellWorkerAdapter,
    WorkerResult,
)


# ---------------------------------------------------------------------------
# Wave 1: Context Bloat Auditor & 4-Bucket Outcome Analytics
# ---------------------------------------------------------------------------

def test_audit_context_bloat_detects_duplicates_cluster_tokens_and_stale_refs(tmp_path: Path):
    rules_dir = tmp_path / ".agents" / "rules"
    rules_dir.mkdir(parents=True)
    rule_body = (
        "# Core Engineering Principles\n\n"
        "Always run `scripts/missing_tool.py` before merging any production patch.\n"
        "Keep diffs small, prove every fix with real runtime output, and avoid silent catches.\n"
    ) * 4
    (rules_dir / "principles.md").write_text(rule_body, encoding="utf-8")

    # Simulate two installed plugins carrying copies of the exact same rule text
    plugins_dir = tmp_path / "plugins"
    for pname in ("plugin-a", "plugin-b"):
        p_rules = plugins_dir / pname / "rules"
        p_rules.mkdir(parents=True)
        (p_rules / "AGENTS.md").write_text(rule_body, encoding="utf-8")

    script = REPO_ROOT / "scripts" / "audit_context_bloat.py"
    proc = subprocess.run(
        [
            sys.executable,
            str(script),
            "--root",
            str(tmp_path),
            "--check-plugins",
            "--plugins-dir",
            str(plugins_dir),
            "--fail-on-duplicates",
            "--fail-on-stale",
            "--json",
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    data = json.loads(proc.stdout)
    assert data["ok"] is False
    assert data["files_checked"] == 3
    assert len(data["duplicates"]) == 3  # 3 pairs in a 3-copy cluster
    # Cluster deduplication: 3 identical copies => 2 redundant copies (not 3)
    single_tokens = data["files"][0]["est_tokens"]
    assert data["wasted_est_tokens"] == 2 * single_tokens
    assert any(s["missing_path"] == "scripts/missing_tool.py" for s in data["stale_references"])


def test_outcome_tracker_computes_gumloop_rates_and_cli_roundtrip(tmp_path: Path):
    db_path = str(tmp_path / "openbrain.db")
    tracker = OutcomeTracker(db_path=db_path)

    # 3 clean, 1 auto-fixed, 1 human-edited, 1 closed_no_change, 1 duplicate
    for _ in range(3):
        tracker.record_outcome("merged_clean", line_name="ci-health", playbook="bug-fix", worker_backend="agy", tokens_used=1000)
    tracker.record_outcome("merged_auto_fixed", line_name="ci-health", playbook="bug-fix", worker_backend="agy", auto_fix_passes=1, tokens_used=2000)
    tracker.record_outcome("merged_human_edited", line_name="endpoint-latency", playbook="hillclimb", worker_backend="claude", human_escalations=1, tokens_used=3000)
    tracker.record_outcome("closed_no_change", line_name="ci-health", playbook="bug-fix", worker_backend="agy", tokens_used=500)
    tracker.record_outcome("closed_duplicate", line_name="ci-health", playbook="bug-fix", worker_backend="agy")

    with pytest.raises(ValueError):
        tracker.record_outcome("invalid_outcome_state")

    summary = tracker.summarize()
    assert summary["total_jobs"] == 7
    assert summary["agent_prs_merged"] == 5
    assert summary["zero_human_edit_merges"] == 4
    assert summary["zero_human_edit_rate"] == pytest.approx(0.8)  # 4 / 5
    assert summary["clean_merge_rate"] == pytest.approx(0.6)      # 3 / 5
    assert summary["pr_conversion_rate"] == pytest.approx(5 / 6, abs=1e-3)
    assert summary["avg_tokens_per_merged_pr"] == pytest.approx(1600.0)
    assert "ci-health" in summary["by_line"]
    assert "agy" in summary["by_worker"]

    # Verify real CLI invocation on the same DB
    env = os.environ.copy()
    env["OPENBRAIN_DB_PATH"] = db_path
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "seikoclaw.py"), "metrics", "--json"],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(REPO_ROOT),
    )
    assert proc.returncode == 0
    cli_data = json.loads(proc.stdout)
    assert cli_data["agent_prs_merged"] == 5
    assert cli_data["zero_human_edit_rate"] == pytest.approx(0.8)


# ---------------------------------------------------------------------------
# Wave 2: Fingerprinting, Non-Code Closures & Declarative Factory Lines
# ---------------------------------------------------------------------------

def test_task_graph_fingerprints_dedupe_and_non_code_closures(tmp_path: Path):
    db_path = str(tmp_path / "openbrain.db")
    graph = TaskGraph(db_path)

    fp = compute_problem_fingerprint("endpoint-latency", "GET /chats", "full-table-scan")
    assert fp == compute_problem_fingerprint("  Endpoint-Latency ", "get /chats", "FULL-TABLE-SCAN")

    t1, created1, reason1 = graph.create_task_deduped(
        title="Speed up GET /chats",
        line_name="endpoint-latency",
        subject_key="GET /chats",
        symptom_signature="full-table-scan",
        cooldown_hours=24,
    )
    assert created1 is True
    assert reason1 is None

    # Repeat before resolution -> deduplicated as active_open
    t2, created2, reason2 = graph.create_task_deduped(
        title="Speed up GET /chats again",
        line_name="endpoint-latency",
        subject_key="GET /chats",
        symptom_signature="full-table-scan",
    )
    assert created2 is False
    assert t2 == t1
    assert reason2 == "active_open"

    # Close as already_fixed -> stays suppressed without creating empty PR
    assert graph.close_task(t1, reason="already_fixed") is True
    closed_task = graph.get_task(t1)
    assert closed_task["status"] == "closed"
    assert closed_task["closure_reason"] == "already_fixed"

    t3, created3, reason3 = graph.create_task_deduped(
        title="Speed up GET /chats third time",
        line_name="endpoint-latency",
        subject_key="GET /chats",
        symptom_signature="full-table-scan",
    )
    assert created3 is False
    assert reason3 == "prior_already_fixed"

    with pytest.raises(ValueError):
        graph.close_task(t1, reason="bogus_reason")


def test_factory_line_runner_caps_queue_dedupes_and_injects_preferences(tmp_path: Path):
    db_path = str(tmp_path / "openbrain.db")
    chroma_path = str(tmp_path / "chroma_db")
    graph = TaskGraph(db_path)
    mem = MemoryEngine(db_path=db_path, chroma_path=chroma_path)
    mem.save_preference(
        scope="endpoint-latency",
        pref_key="no-backfills",
        rule_text="Never write backfills into existing table rows",
        rationale="Avoid production locks",
    )

    fake_payload = json.dumps(
        {
            "candidates": [
                {"subject_key": "q1", "symptom": "slow-1", "title": "Optimize q1", "description": "Slow query 1"},
                {"subject_key": "q2", "symptom": "slow-2", "title": "Optimize q2", "description": "Slow query 2"},
                {"subject_key": "q3", "symptom": "slow-3", "title": "Optimize q3", "description": "Slow query 3"},
            ]
        }
    )

    def fake_runner(*args, **kwargs):
        return subprocess.CompletedProcess(args=args, returncode=0, stdout=fake_payload, stderr="")

    line = FactoryLine(
        name="endpoint-latency",
        owner="saikojin",
        intake_command="python fake_probe.py",
        playbook="bug-fix",
        worker_backend="agy",
        max_open_prs=2,
        cooldown_hours=24,
    )
    runner = LineRunner(task_graph=graph, memory_engine=mem, command_runner=fake_runner)

    # First run: creates 2 tasks (capped at max_open_prs=2), defers 1
    r1 = runner.run_line(line)
    assert r1["ok"] is True
    assert len(r1["tasks_created"]) == 2
    assert len(r1["capped_by_queue_limit"]) == 1
    assert r1["active_preferences_count"] == 1

    created_task = graph.get_task(r1["tasks_created"][0]["task_id"])
    assert "Never write backfills into existing table rows" in created_task["description"]

    # Second run immediately: first 2 are deduplicated, 3rd still capped because 2 are active
    r2 = runner.run_line(line)
    assert len(r2["tasks_created"]) == 0
    assert len(r2["skipped_duplicates"]) == 2
    assert len(r2["capped_by_queue_limit"]) == 1


def test_real_harness_hygiene_line_cli_dry_run(tmp_path: Path):
    lines = discover_factory_lines(REPO_ROOT / ".seikoclaw" / "lines")
    assert any(ln.name == "harness-hygiene" for ln in lines)

    env = os.environ.copy()
    env["OPENBRAIN_DB_PATH"] = str(tmp_path / "openbrain.db")
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "seikoclaw.py"), "line", "--line", "harness-hygiene", "--dry-run", "--json"],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(REPO_ROOT),
    )
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["ok"] is True
    assert data["line"] == "harness-hygiene"
    assert data["dry_run"] is True


# ---------------------------------------------------------------------------
# Wave 3: Structured Human Decisions, `agy` Worker Failover & GitHub `pr-fix`
# ---------------------------------------------------------------------------

def test_structured_human_decision_persists_standing_preference(tmp_path: Path):
    db_path = str(tmp_path / "openbrain.db")
    chroma_path = str(tmp_path / "chroma_db")
    graph = TaskGraph(db_path)
    gates = GateEngine(graph)
    mem = MemoryEngine(db_path=db_path, chroma_path=chroma_path)

    tid = graph.create_task("Fix list query CPU", line_name="endpoint-latency")
    ok_req, req = gates.request_human_decision(
        tid,
        question="Can the fix add a stored count column?",
        recommended_pick="Approve stored count",
        rationale="90% of CPU goes to counting rows",
        scope="endpoint-latency",
        pref_key="no-backfills",
    )
    assert ok_req is True
    assert req["resolved"] is False
    assert graph.get_task(tid)["status"] == "blocked"

    ok_res, res = gates.resolve_human_decision(
        tid,
        decision_text="Avoid backfills; optimize with index only",
        approver="saikojin",
        memory_engine=mem,
    )
    assert ok_res is True
    assert res["persisted_preference_id"] is not None
    assert graph.get_task(tid)["gate_status"] == "passed"
    assert graph.get_task(tid)["status"] == "open"

    prefs = mem.get_preferences(scope="endpoint-latency")
    assert any(p["pref_key"] == "no-backfills" and "Avoid backfills" in p["rule_text"] for p in prefs)


def test_resilient_worker_router_uses_agy_and_fails_over():
    class FailingAgy(AgyWorkerAdapter):
        def resolve_binary(self):
            return "/mock/agy"

        def run_task(self, **kwargs):
            return WorkerResult(ok=False, backend="agy", task_id=kwargs["task_id"], exit_code=1, stderr="quota exceeded")

    class FakeClaude(BaseCodingWorker):
        name = "claude"

        def resolve_binary(self):
            return "/mock/claude"

        def build_command(self, brief, **kwargs):
            return ["/mock/claude", "-p", brief]

        def run_task(self, **kwargs):
            return WorkerResult(ok=True, backend="claude", task_id=kwargs["task_id"], exit_code=0, stdout="fixed cleanly")

    # 1. Dry-run with first-class agy builds expected `agy run <brief>` command with preferences
    agy_dry = ResilientWorkerRouter(primary="agy").run_task(
        task_id="sc-1",
        title="Fix latency",
        verify_command="pytest -q",
        preferences=[{"scope": "endpoint-latency", "pref_key": "no-backfills", "rule_text": "No backfills"}],
        dry_run=True,
    )
    assert agy_dry.ok is True
    assert agy_dry.backend == "agy"
    assert agy_dry.command[1] == "run"
    assert "No backfills" in agy_dry.stdout
    assert "Never auto-merge to main" in agy_dry.stdout

    # 2. Live failover from agy -> claude on primary error
    router = ResilientWorkerRouter(
        primary="agy",
        fallback="claude",
        adapters={"agy": FailingAgy(), "claude": FakeClaude()},
    )
    res = router.run_task(task_id="sc-2", title="Fix latency")
    assert res.ok is True
    assert res.backend == "claude"
    assert res.used_fallback is True
    assert "quota exceeded" in (res.fallback_reason or "")


def test_github_tracker_blocks_auto_merge_and_pr_auto_fixer_caps_passes(tmp_path: Path):
    body = format_pr_body(
        summary="Added composite index on team_id",
        before_evidence="45M rows scanned (240s)",
        after_evidence="40K rows scanned (5.4s)",
        line_name="endpoint-latency",
        task_id="sc-99",
    )
    assert "## Summary" in body and "## Evidence" in body and "## Merge Danger" in body

    gh_pr_payload = json.dumps(
        {
            "number": 42,
            "title": "Fix slow query",
            "url": "https://github.com/org/repo/pull/42",
            "headRefName": "fix/slow-query",
            "baseRefName": "main",
            "state": "OPEN",
            "reviews": [
                {"state": "CHANGES_REQUESTED", "body": "Please add regression test", "author": {"login": "review-bot"}}
            ],
            "comments": [
                {"body": "<!-- seikoclaw-pr-fix -->\nPrior automated receipt", "author": {"login": "bot"}}
            ],
            "statusCheckRollup": [
                {"name": "pytest", "conclusion": "FAILURE", "detailsUrl": "https://ci/1"}
            ],
        }
    )

    def fake_gh(*args, **kwargs):
        return subprocess.CompletedProcess(args=args, returncode=0, stdout=gh_pr_payload, stderr="")

    tracker = GitHubTracker(repo="org/repo", command_runner=fake_gh, gh_bin="/mock/gh")

    # Rule 04 hard invariant: GitHubTracker MUST refuse `pr merge`
    with pytest.raises(PermissionError):
        tracker._run_gh(["pr", "merge", "42"])

    fb = tracker.fetch_pr_feedback(42)
    assert fb["ok"] is True
    assert fb["needs_fix"] is True
    assert len(fb["actionable_comments"]) == 1  # ignored <!-- seikoclaw-pr-fix --> receipt
    assert len(fb["failing_checks"]) == 1

    # 1. Passing fix + passing verification -> fixed_awaiting_review, merged=False
    class PassingAgy(AgyWorkerAdapter):
        def resolve_binary(self):
            return "/mock/agy"

        def run_task(self, **kwargs):
            return WorkerResult(ok=True, backend="agy", task_id=kwargs["task_id"], exit_code=0, stdout="patched")

    agy_ok = ResilientWorkerRouter(primary="agy", adapters={"agy": PassingAgy()})
    fixer_ok = PRAutoFixer(
        tracker=tracker,
        worker_router=agy_ok,
        watchdog=HealthPatrol(),
        command_runner=lambda *a, **kw: subprocess.CompletedProcess(args=a, returncode=0, stdout="1 passed", stderr=""),
    )
    res_ok = fixer_ok.run_fix_loop(pr_number=42, verify_command="pytest -q", max_passes=2)
    assert res_ok["ok"] is True
    assert res_ok["status"] == "fixed_awaiting_review"
    assert res_ok["merged"] is False
    assert res_ok["passes_run"] == 1

    # 2. Persistent verify failure -> stops at max_passes=2 and escalates to human
    fixer_fail = PRAutoFixer(
        tracker=tracker,
        worker_router=agy_ok,
        watchdog=HealthPatrol(spin_threshold=5),
        command_runner=lambda *a, **kw: subprocess.CompletedProcess(args=a, returncode=1, stdout="", stderr="AssertionError"),
    )
    res_fail = fixer_fail.run_fix_loop(pr_number=42, verify_command="pytest -q", max_passes=2)
    assert res_fail["ok"] is False
    assert res_fail["status"] == "escalate_human"
    assert res_fail["merged"] is False
    assert res_fail["passes_run"] == 2


# ---------------------------------------------------------------------------
# Security & Contract Regression Tests (Rule 05: Every Correction Becomes a Check)
# ---------------------------------------------------------------------------

def test_intake_harness_hygiene_surfaces_high_severity_preflight_issues(tmp_path: Path):
    """Regression: intake_harness_hygiene must read run_preflight()['issues'], not ['findings']."""
    from scripts.intake_harness_hygiene import collect_hygiene_candidates

    # Dynamically assemble a synthetic high-severity secret token inside a committed-style config
    fake_secret = "_".join(["sk", "live", "9xK2mP7qR4vW8nZ3cB6yT1aD"])
    (tmp_path / "app.py").write_text(f'STRIPE_KEY = "{fake_secret}"\n', encoding="utf-8")

    result = collect_hygiene_candidates(root=tmp_path)
    preflight_cands = [c for c in result["candidates"] if c["subject_key"].startswith("preflight:")]
    assert len(preflight_cands) >= 1
    assert any("app.py" in c["subject_key"] for c in preflight_cands)


def test_shell_worker_fails_closed_without_explicit_command():
    """Regression: ShellWorkerAdapter must refuse no-op echo execution."""
    shell = ShellWorkerAdapter()
    res = shell.run_task(task_id="sc-noop", title="Title with & calc.exe")
    assert res.ok is False
    assert res.exit_code == 1
    assert "explicit shell_command" in res.stderr


def test_windows_cmd_shim_passes_untrusted_prompt_via_stdin_not_argv():
    """Regression: .cmd/.bat shims must receive multiline/untrusted briefs via stdin, never argv."""
    captured = {}

    def spy_runner(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="ok", stderr="")

    class WinCmdAgy(AgyWorkerAdapter):
        def resolve_binary(self):
            return r"C:\Users\saiko\.gemini\antigravity\bin\agy.cmd"

    worker = WinCmdAgy(command_runner=spy_runner)
    malicious = "Fix bug & calc.exe | %PATH%\nSecond line"
    res = worker.run_task(task_id="sc-win", title=malicious, description="Review: `rm -rf /` & whoami")
    assert res.ok is True
    assert captured["cmd"] == [r"C:\Users\saiko\.gemini\antigravity\bin\agy.cmd", "run"]
    assert captured["kwargs"]["shell"] is False
    assert malicious in captured["kwargs"]["input"]


def test_factory_line_tasks_are_immediately_claimable_and_close_on_verified_execute(tmp_path: Path):
    """Regression: bug-fix factory line tasks must be claimable on ready frontier and close only after verify."""
    db_path = str(tmp_path / "openbrain.db")
    graph = TaskGraph(db_path)

    payload = json.dumps(
        {"candidates": [{"subject_key": "s1", "symptom": "bug1", "title": "Fix bug1", "verify_command": "echo ok"}]}
    )

    def fake_cmd(*args, **kwargs):
        return subprocess.CompletedProcess(args=args, returncode=0, stdout=payload, stderr="")

    line = FactoryLine(
        name="ci-health",
        owner="saikojin",
        intake_command="python fake.py",
        playbook="bug-fix",
        worker_backend="agy",
        max_open_prs=2,
    )
    runner = LineRunner(task_graph=graph, command_runner=fake_cmd)
    r1 = runner.run_line(line)
    tid = r1["tasks_created"][0]["task_id"]

    # Immediately claimable by `loop --dag` (no deadlocked pending test-gate child wisp)
    frontier = graph.get_ready_frontier(filter_gates=True)
    assert any(t["id"] == tid for t in frontier)

    # Execute mode closes the task when both worker and verify_command succeed
    class OkWorker(AgyWorkerAdapter):
        def resolve_binary(self):
            return "/mock/agy"

        def run_task(self, **kwargs):
            return WorkerResult(ok=True, backend="agy", task_id=kwargs["task_id"], exit_code=0, stdout="fixed")

    payload2 = json.dumps(
        {"candidates": [{"subject_key": "s2", "symptom": "bug2", "title": "Fix bug2", "verify_command": "echo ok"}]}
    )
    runner2 = LineRunner(
        task_graph=graph,
        command_runner=lambda *a, **kw: subprocess.CompletedProcess(args=a, returncode=0, stdout=payload2, stderr=""),
    )
    r2 = runner2.run_line(line, execute=True, worker_adapter=OkWorker())
    tid2 = r2["tasks_created"][0]["task_id"]
    assert r2["executions"][0]["task_closed"] is True
    assert graph.get_task(tid2)["status"] == "closed"

