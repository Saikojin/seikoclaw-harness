import hashlib
import json
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
from openbrain.task_graph import TaskGraph

class GateEngine:
    """
    Gates Engine for SeikoClaw Hybrid Architecture.
    Evaluates and certifies execution gates (QA, Human, Test, Timer, Merge-Slot)
    to protect critical DAG frontiers.
    """
    def __init__(self, task_graph: TaskGraph):
        self.graph = task_graph

    def attach_gate(self, task_id: str, gate_type: str, metadata: Optional[Dict[str, Any]] = None) -> bool:
        """
        Attaches an async gate (qa, human, test, timer, merge-slot) to a task node.
        """
        task = self.graph.get_task(task_id)
        if not task:
            raise ValueError(f"Task {task_id} does not exist.")

        meta_str = json.dumps(metadata or {})
        with self.graph._get_conn() as conn:
            conn.execute(
                """
                UPDATE task_nodes
                SET gate_type = ?,
                    gate_status = 'pending',
                    gate_metadata = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (gate_type, meta_str, task_id)
            )
            conn.commit()
            return True

    def evaluate_gate(self, task_id: str) -> Tuple[bool, str]:
        """
        Evaluates whether a task's gate is satisfied.
        Returns (is_satisfied, status_message).
        """
        task = self.graph.get_task(task_id)
        if not task:
            return False, f"Task {task_id} not found."

        gate_type = task.get("gate_type")
        gate_status = task.get("gate_status")

        if not gate_type or gate_status in ("passed", "bypassed"):
            return True, f"Gate '{gate_type or 'none'}' is satisfied ({gate_status})."

        if gate_status == "failed":
            return False, f"Gate '{gate_type}' has FAILED. Prerequisite action required."

        # Pending gate evaluations
        if gate_type == "qa":
            return False, "Awaiting Seikojin QA Engineer validation (Clean Slate + Rabbit Path certification)."
        elif gate_type == "adversarial":
            meta = task.get("gate_metadata", {})
            if meta.get("adversarial_passed") and meta.get("blocking_issues_count", 0) == 0:
                self._set_gate_status(task_id, "passed")
                return True, f"Adversarial interrogation passed by {meta.get('reviewer_model', 'reviewer')}."
            return False, "Awaiting multi-model adversarial interrogation review (/interrogate)."
        elif gate_type == "spec_review":
            meta = task.get("gate_metadata", {})
            if meta.get("spec_review_passed") and meta.get("blocking_issues_count", 0) == 0:
                self._set_gate_status(task_id, "passed")
                return True, f"Spec review passed by {meta.get('reviewer', 'spec-reviewer')}."
            return False, "Awaiting 5-stage isolated spec review (/spec-review)."
        elif gate_type == "disproof":
            meta = task.get("gate_metadata", {})
            if meta.get("is_falsified"):
                return False, f"Candidate in task {task_id} was FALSIFIED by {meta.get('verifier', 'disproof-verifier')}."
            if meta.get("disproof_passed") and meta.get("source_trace_verified"):
                self._set_gate_status(task_id, "passed")
                return True, f"Disproof gate passed by {meta.get('verifier', 'disproof-verifier')}."
            return False, "Awaiting independent adversarial disproof verification (/gate:disproof)."
        elif gate_type == "human":
            return False, "Awaiting explicit human operator approval."
        elif gate_type == "test":
            meta = task.get("gate_metadata", {})
            test_cmd = meta.get("command")
            if test_cmd:
                try:
                    result = subprocess.run(test_cmd, shell=True, capture_output=True, text=True, timeout=120)
                    if result.returncode == 0:
                        self._set_gate_status(task_id, "passed")
                        return True, "Automated test gate passed successfully."
                    else:
                        self._set_gate_status(task_id, "failed")
                        return False, f"Automated test gate failed: {result.stderr.strip()}"
                except Exception as e:
                    return False, f"Test execution error: {str(e)}"
            return False, "Awaiting test execution command."
        
        return False, f"Gate '{gate_type}' is pending."

    def _check_independent_reviewer(
        self,
        task: Dict[str, Any],
        *reviewer_ids: Optional[str],
        require_author: bool = False,
        reviewer_session_id: Optional[str] = None
    ) -> Optional[str]:
        """
        Enforces Rule 03 / Lesson 05 ('The builder never grades'):
        Rejects certification when any reviewer identifier matches the task's
        recorded author_id (on the task row, gate_metadata, or claimed_by),
        or when author provenance is missing under require_author/require_independent_author,
        or when reviewer_session_id matches meta['author_session_id'].
        """
        meta = task.get("gate_metadata") or {}
        authors = [
            a.strip().lower()
            for a in (task.get("author_id"), meta.get("author_id"), task.get("claimed_by"))
            if isinstance(a, str) and a.strip()
        ]
        enforce_author = require_author or bool(meta.get("require_independent_author"))
        if enforce_author and not authors:
            return (
                f"Independent Review REJECTED: task {task['id']} has no recorded author_id/claimed_by. "
                "Record author provenance before independent certification."
            )
        non_empty_reviewers = [r.strip() for r in reviewer_ids if isinstance(r, str) and r.strip()]
        if enforce_author and not non_empty_reviewers:
            return "Independent Review REJECTED: reviewer identity is required."
        for rev in non_empty_reviewers:
            if rev.lower() in authors:
                return (
                    f"Independent Review REJECTED: author '{rev}' cannot self-approve task {task['id']}. "
                    "Spawn a fresh-context reviewer."
                )
        if isinstance(reviewer_session_id, str) and reviewer_session_id.strip():
            author_session = meta.get("author_session_id")
            if (
                isinstance(author_session, str)
                and author_session.strip()
                and reviewer_session_id.strip().lower() == author_session.strip().lower()
            ):
                return (
                    f"Independent Review REJECTED: reviewer session '{reviewer_session_id.strip()}' "
                    f"matches author session for task {task['id']}. Spawn a fresh-context reviewer."
                )
        return None

    def _validate_evidence_artifact(self, evidence_path: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """
        Validates an evidence artifact on disk (exists, regular file, non-empty,
        valid passing JSON if .json) and returns its sha256 metadata.
        """
        path = Path(evidence_path).resolve()
        if not path.exists() or not path.is_file():
            return None, f"Evidence artifact not found or not a regular file: {evidence_path}"
        size = path.stat().st_size
        if size == 0:
            return None, f"Evidence artifact is empty (0 bytes): {evidence_path}"
        raw = path.read_bytes()
        if path.suffix.lower() == ".json":
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                return None, f"Evidence JSON artifact is invalid ({exc}): {evidence_path}"
            if isinstance(data, dict):
                if data.get("ok") is False or data.get("passed") is False:
                    return None, f"Evidence JSON artifact reports failure: {evidence_path}"
                errors = data.get("errors")
                if isinstance(errors, list) and len(errors) > 0:
                    return None, f"Evidence JSON artifact reports {len(errors)} error(s): {evidence_path}"
        digest = hashlib.sha256(raw).hexdigest()
        return {
            "evidence_path": str(path),
            "evidence_sha256": digest,
            "evidence_bytes": size,
        }, None

    def certify_qa_gate(
        self,
        task_id: str,
        engineer_signature: str = "Seikojin-QA-Engineer",
        rabbit_path_verified: bool = True,
        pass_rate: float = 1.0,
        notes: str = "",
        evidence_path: Optional[str] = None,
        verify_command: Optional[str] = None,
        require_evidence: bool = False,
        require_author: bool = False,
        reviewer_session_id: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Certifies a QA gate according to Seikojin QA Rules:
        - Independent reviewer (author cannot self-approve)
        - 100% Pass Rate Mandate
        - Rabbit Path verification
        - Optional/enforced evidence artifact or verification command (Rule 01: Done means proven)
        """
        task = self.graph.get_task(task_id)
        if not task:
            return False, f"Task {task_id} not found."

        self_approve_err = self._check_independent_reviewer(
            task,
            engineer_signature,
            require_author=require_author,
            reviewer_session_id=reviewer_session_id
        )
        if self_approve_err:
            self._set_gate_status(task_id, "failed")
            return False, self_approve_err

        if not rabbit_path_verified:
            self._set_gate_status(task_id, "failed")
            return False, "Seikojin QA Certification REJECTED: Primary Rabbit Path was not verified."

        if pass_rate < 1.0:
            self._set_gate_status(task_id, "failed")
            return False, f"Seikojin QA Certification REJECTED: Pass rate is {pass_rate * 100:.1f}%. Seikojin Rule #4 mandates 100% stable pass rate."

        meta = task.get("gate_metadata") or {}
        enforce_evidence = require_evidence or bool(meta.get("require_evidence"))
        if enforce_evidence and not evidence_path and not verify_command:
            self._set_gate_status(task_id, "failed")
            return False, "Seikojin QA Certification REJECTED: Evidence artifact or verification command is required (Rule 01: Done means proven)."

        if evidence_path:
            ev_meta, ev_err = self._validate_evidence_artifact(evidence_path)
            if ev_err:
                self._set_gate_status(task_id, "failed")
                return False, ev_err
            meta.update(ev_meta)

        if verify_command:
            res = subprocess.run(
                verify_command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=120
            )
            if res.returncode != 0:
                self._set_gate_status(task_id, "failed")
                snippet = (res.stderr or res.stdout or "").strip()[:300]
                return False, f"Seikojin QA Certification REJECTED: Verification command failed (exit {res.returncode}): {snippet}"
            meta["verify_command"] = verify_command
            meta["verify_exit_code"] = 0
            meta["verify_output_snippet"] = (res.stdout or res.stderr or "").strip()[:300]

        # Update gate status and metadata
        meta["qa_certified_by"] = engineer_signature
        meta["qa_certified_at"] = datetime.now().isoformat()
        meta["qa_notes"] = notes
        meta["rabbit_path_verified"] = True
        meta["pass_rate"] = pass_rate

        with self.graph._get_conn() as conn:
            conn.execute(
                """
                UPDATE task_nodes
                SET gate_status = 'passed',
                    gate_metadata = ?,
                    status = 'closed',
                    closed_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (json.dumps(meta), task_id)
            )
            conn.commit()

        return True, f"Task {task_id} certified by {engineer_signature}. Downstream frontier unblocked."

    def certify_adversarial_gate(
        self,
        task_id: str,
        reviewer_model: str = "adversarial-interrogator",
        findings: Optional[list] = None,
        has_blocking_issues: bool = False,
        notes: str = "",
        reviewer_id: Optional[str] = None,
        require_failure_scenarios: bool = False,
        require_author: bool = False,
        reviewer_session_id: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Certifies an Adversarial Interrogation gate:
        - Rejects self-approval if reviewer matches recorded task author
        - When require_failure_scenarios=True, downgrades blocking findings that lack a
          concrete 'failure_scenario' so noise does not trigger false rejections
        - Rejects if any substantiated blocking issues remain
        - Records findings, reviewer model, and timestamp in gate metadata
        - Sets gate_status to passed and closes task upon successful certification
        """
        task = self.graph.get_task(task_id)
        if not task:
            return False, f"Task {task_id} not found."

        self_approve_err = self._check_independent_reviewer(
            task,
            reviewer_model,
            reviewer_id,
            require_author=require_author,
            reviewer_session_id=reviewer_session_id
        )
        if self_approve_err:
            self._set_gate_status(task_id, "failed")
            return False, self_approve_err

        findings = findings or []
        raw_blocking = [
            f for f in findings
            if isinstance(f, dict) and f.get("severity") in ("blocker", "critical", "high")
        ]
        downgraded_noise = []
        if require_failure_scenarios:
            substantiated_blocking = []
            for f in raw_blocking:
                scenario = f.get("failure_scenario")
                if isinstance(scenario, str) and scenario.strip():
                    substantiated_blocking.append(f)
                else:
                    downgraded_noise.append(f)
            blocking_count = len(substantiated_blocking)
        else:
            blocking_count = len(raw_blocking)

        effective_blocking = (has_blocking_issues and not require_failure_scenarios) or blocking_count > 0
        if effective_blocking:
            self._set_gate_status(task_id, "failed")
            return False, f"Adversarial Interrogation REJECTED: {blocking_count or len(findings)} blocking issue(s) identified by {reviewer_model}."

        meta = task.get("gate_metadata", {})
        meta["adversarial_passed"] = True
        meta["reviewer_model"] = reviewer_model
        if reviewer_id:
            meta["reviewer_id"] = reviewer_id
        meta["adversarial_certified_at"] = datetime.now().isoformat()
        meta["findings"] = findings
        if downgraded_noise:
            meta["downgraded_noise_findings"] = downgraded_noise
        meta["blocking_issues_count"] = 0
        meta["notes"] = notes

        with self.graph._get_conn() as conn:
            conn.execute(
                """
                UPDATE task_nodes
                SET gate_status = 'passed',
                    gate_metadata = ?,
                    status = 'closed',
                    closed_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (json.dumps(meta), task_id)
            )
            conn.commit()

        return True, f"Task {task_id} cleared adversarial interrogation by {reviewer_model}. Downstream frontier unblocked."

    def certify_spec_review_gate(
        self,
        task_id: str,
        spec_path: str = "",
        reviewer: str = "spec-review-synthesizer",
        stages_completed: Optional[list] = None,
        findings: Optional[list] = None,
        blocking_issues_count: int = 0,
        notes: str = "",
        require_author: bool = False,
        reviewer_session_id: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Certifies a Spec Review gate:
        - Rejects if any blocking issues / correctness flaws are flagged (blocking_issues_count > 0)
        - Records findings, reviewer, spec_path, completed stages, and timestamp in gate metadata
        - Sets gate_status to passed and closes task upon successful certification, unblocking the downstream ready frontier
        """
        task = self.graph.get_task(task_id)
        if not task:
            return False, f"Task {task_id} not found."

        self_approve_err = self._check_independent_reviewer(
            task,
            reviewer,
            require_author=require_author,
            reviewer_session_id=reviewer_session_id
        )
        if self_approve_err:
            self._set_gate_status(task_id, "failed")
            return False, self_approve_err

        findings = findings or []
        detected_blockers = sum(1 for f in findings if isinstance(f, dict) and f.get("severity") in ("blocker", "critical", "p0"))
        total_blockers = max(blocking_issues_count, detected_blockers)
        if total_blockers > 0:
            self._set_gate_status(task_id, "failed")
            return False, f"Spec Review Certification REJECTED: {total_blockers} blocking issue(s) remaining for '{spec_path or 'spec'}'."

        stages = stages_completed or ["zoom_out", "comprehension", "critic", "zoom_out_intermediate", "readiness"]

        meta = task.get("gate_metadata", {})
        meta["spec_review_passed"] = True
        meta["spec_path"] = spec_path
        meta["reviewer"] = reviewer
        meta["stages_completed"] = stages
        meta["findings"] = findings
        meta["blocking_issues_count"] = 0
        meta["spec_certified_at"] = datetime.now().isoformat()
        meta["notes"] = notes

        with self.graph._get_conn() as conn:
            conn.execute(
                """
                UPDATE task_nodes
                SET gate_status = 'passed',
                    gate_metadata = ?,
                    status = 'closed',
                    closed_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (json.dumps(meta), task_id)
            )
            conn.commit()

        return True, f"Spec for task {task_id} ('{spec_path}') certified by {reviewer} across {len(stages)} stages. Downstream frontier unblocked."

    def certify_disproof_gate(
        self,
        task_id: str,
        verifier: str = "adversarial-disproof-verifier",
        candidate_falsified: bool = False,
        source_trace_verified: bool = True,
        disproof_attempts: list = None,
        notes: str = "",
        require_author: bool = False,
        reviewer_session_id: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Certifies an Adversarial Disproof gate (derived from Cloudflare security-audit methodology):
        - If candidate_falsified is True, the vulnerability/claim was successfully disproved. Gate is marked
          failed/rejected, halting false positive progression.
        - If source_trace_verified is False, candidate has missing links or unverified assumptions;
          gate certification is rejected with needs_validation.
        - If not candidate_falsified and source_trace_verified is True, candidate survived active
          falsification and has complete source trace (confirmed). Gate passes and task closes.
        """
        task = self.graph.get_task(task_id)
        if not task:
            return False, f"Task {task_id} not found."

        self_approve_err = self._check_independent_reviewer(
            task,
            verifier,
            require_author=require_author,
            reviewer_session_id=reviewer_session_id
        )
        if self_approve_err:
            self._set_gate_status(task_id, "failed")
            return False, self_approve_err

        meta = task.get("gate_metadata", {})
        meta["verifier"] = verifier
        meta["disproof_certified_at"] = datetime.now().isoformat()
        meta["disproof_attempts"] = disproof_attempts or []
        meta["notes"] = notes

        if candidate_falsified:
            meta["disproof_passed"] = False
            meta["is_falsified"] = True
            meta["verdict"] = "rejected"
            with self.graph._get_conn() as conn:
                conn.execute(
                    """
                    UPDATE task_nodes
                    SET gate_status = 'failed',
                        gate_metadata = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (json.dumps(meta), task_id)
                )
                conn.commit()
            return False, f"Candidate in task {task_id} was successfully FALSIFIED by {verifier}. Marked rejected; downstream exploit progression halted."

        if not source_trace_verified:
            meta["disproof_passed"] = False
            meta["source_trace_verified"] = False
            meta["verdict"] = "needs_validation"
            with self.graph._get_conn() as conn:
                conn.execute(
                    """
                    UPDATE task_nodes
                    SET gate_status = 'failed',
                        gate_metadata = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (json.dumps(meta), task_id)
                )
                conn.commit()
            return False, f"Disproof Certification REJECTED: Candidate in task {task_id} lacks complete source trace (verdict: needs_validation)."

        # Survived active disproof with full source trace
        meta["disproof_passed"] = True
        meta["is_falsified"] = False
        meta["source_trace_verified"] = True
        meta["verdict"] = "confirmed"

        with self.graph._get_conn() as conn:
            conn.execute(
                """
                UPDATE task_nodes
                SET gate_status = 'passed',
                    gate_metadata = ?,
                    status = 'closed',
                    closed_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (json.dumps(meta), task_id)
            )
            conn.commit()

        attempts_count = len(disproof_attempts or [])
        return True, f"Candidate in task {task_id} confirmed by {verifier} (survived {attempts_count} disproof attempts with verified source trace). Downstream frontier unblocked."

    def approve_human_gate(self, task_id: str, approver: str = "user", notes: str = "") -> bool:
        task = self.graph.get_task(task_id)
        if not task:
            return False

        meta = task.get("gate_metadata", {})
        meta["approved_by"] = approver
        meta["approved_at"] = datetime.now().isoformat()
        meta["notes"] = notes

        with self.graph._get_conn() as conn:
            conn.execute(
                """
                UPDATE task_nodes
                SET gate_status = 'passed',
                    gate_metadata = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (json.dumps(meta), task_id)
            )
            conn.commit()
            return True

    def request_human_decision(
        self,
        task_id: str,
        question: str,
        recommended_pick: str,
        rationale: str,
        scope: Optional[str] = None,
        pref_key: Optional[str] = None,
    ) -> Tuple[bool, Dict[str, Any]]:
        """
        Attaches a structured Gumloop-style judgment call (Question, Pick, Why) to a human gate.
        Pauses task progress until the owner resolves the decision.
        """
        task = self.graph.get_task(task_id)
        if not task:
            return False, {"error": f"Task {task_id} not found."}

        effective_scope = (scope or task.get("line_name") or "global").strip().lower()
        effective_key = (pref_key or hashlib.sha256(question.strip().lower().encode("utf-8")).hexdigest()[:12]).strip().lower()

        meta = task.get("gate_metadata") or {}
        decision_req = {
            "question": question.strip(),
            "recommended_pick": recommended_pick.strip(),
            "rationale": rationale.strip(),
            "scope": effective_scope,
            "pref_key": effective_key,
            "requested_at": datetime.now().isoformat(),
            "resolved": False,
        }
        meta["decision_request"] = decision_req

        with self.graph._get_conn() as conn:
            conn.execute(
                """
                UPDATE task_nodes
                SET gate_type = 'human',
                    gate_status = 'pending',
                    gate_metadata = ?,
                    status = 'blocked',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (json.dumps(meta), task_id)
            )
            conn.commit()
        return True, decision_req

    def resolve_human_decision(
        self,
        task_id: str,
        decision_text: str,
        approver: str = "owner",
        persist_preference: bool = True,
        pref_key: Optional[str] = None,
        scope: Optional[str] = None,
        memory_engine: Any = None,
    ) -> Tuple[bool, Dict[str, Any]]:
        """
        Resolves a pending structured human decision, unblocks the task, and persists the
        answer as a standing line/repo preference so future jobs do not ask twice.
        """
        task = self.graph.get_task(task_id)
        if not task:
            return False, {"error": f"Task {task_id} not found."}

        meta = task.get("gate_metadata") or {}
        req = meta.get("decision_request") or {}
        effective_scope = (scope or req.get("scope") or task.get("line_name") or "global").strip().lower()
        effective_key = (
            pref_key
            or req.get("pref_key")
            or hashlib.sha256(decision_text.strip().lower().encode("utf-8")).hexdigest()[:12]
        ).strip().lower()
        rationale = req.get("question", "") or f"Owner decision on {task_id}"

        req["resolved"] = True
        req["decision_text"] = decision_text.strip()
        req["resolved_by"] = approver
        req["resolved_at"] = datetime.now().isoformat()
        meta["decision_request"] = req
        meta["approved_by"] = approver
        meta["approved_at"] = req["resolved_at"]
        meta["notes"] = decision_text.strip()

        pref_id = None
        with self.graph._get_conn() as conn:
            conn.execute(
                """
                UPDATE task_nodes
                SET gate_status = 'passed',
                    gate_metadata = ?,
                    status = 'open',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (json.dumps(meta), task_id)
            )
            if persist_preference and memory_engine is None:
                import uuid as _uuid
                from openbrain.secret_scrubber import mask_secrets
                scrubbed_rule = mask_secrets(decision_text.strip())
                scrubbed_rationale = mask_secrets(rationale)
                pref_id = str(_uuid.uuid4())
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS line_preferences (
                        id TEXT PRIMARY KEY,
                        scope TEXT NOT NULL,
                        pref_key TEXT NOT NULL,
                        rule_text TEXT NOT NULL,
                        rationale TEXT DEFAULT '',
                        source_task_id TEXT DEFAULT NULL,
                        decided_by TEXT DEFAULT 'owner',
                        active INTEGER DEFAULT 1,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(scope, pref_key)
                    )
                    """
                )
                conn.execute(
                    """
                    INSERT INTO line_preferences (id, scope, pref_key, rule_text, rationale, source_task_id, decided_by, active)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                    ON CONFLICT(scope, pref_key) DO UPDATE SET
                        rule_text = excluded.rule_text,
                        rationale = excluded.rationale,
                        source_task_id = excluded.source_task_id,
                        decided_by = excluded.decided_by,
                        active = 1,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (pref_id, effective_scope, effective_key, scrubbed_rule, scrubbed_rationale, task_id, approver)
                )
                row = conn.execute(
                    "SELECT id FROM line_preferences WHERE scope = ? AND pref_key = ?",
                    (effective_scope, effective_key)
                ).fetchone()
                if row:
                    pref_id = row["id"]
            conn.commit()

        if persist_preference and memory_engine is not None:
            pref_id = memory_engine.save_preference(
                scope=effective_scope,
                pref_key=effective_key,
                rule_text=decision_text.strip(),
                rationale=rationale,
                source_task_id=task_id,
                decided_by=approver,
            )
            if hasattr(memory_engine, "record_decision_trail"):
                memory_engine.record_decision_trail(
                    decision_summary=f"[{effective_scope}/{effective_key}] {decision_text.strip()}",
                    rationale=rationale,
                    alternatives=req.get("recommended_pick", ""),
                    tradeoffs=req.get("rationale", ""),
                    task_id=task_id,
                    tags=f"decision,owner_preference,{effective_scope}",
                )

        return True, {
            "task_id": task_id,
            "scope": effective_scope,
            "pref_key": effective_key,
            "decision_text": decision_text.strip(),
            "persisted_preference_id": pref_id,
        }

    def _set_gate_status(self, task_id: str, status: str):
        with self.graph._get_conn() as conn:
            conn.execute(
                "UPDATE task_nodes SET gate_status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (status, task_id)
            )
            conn.commit()
