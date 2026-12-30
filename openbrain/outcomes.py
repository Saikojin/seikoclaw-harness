"""
4-Bucket PR & Job Outcome Analytics for SeikoClaw OpenBrain.

Tracks every completed job or pull request across Gumloop's merge taxonomy:
  - merged_clean          (zero human code edits, no auto-fix needed)
  - merged_auto_fixed     (zero human code edits, merged after automated review-bot fix pass)
  - merged_human_edited   (agent opened PR, human edited code before merging)
  - merged_human_authored (human wrote the change directly)
Plus explicit non-code closure states:
  - closed_no_change
  - closed_duplicate
  - closed_not_repro
  - closed_already_fixed
"""

from __future__ import annotations

import contextlib
import sqlite3
import uuid
from typing import Any, Dict, List, Optional

VALID_OUTCOMES = (
    "merged_clean",
    "merged_auto_fixed",
    "merged_human_edited",
    "merged_human_authored",
    "closed_no_change",
    "closed_duplicate",
    "closed_not_repro",
    "closed_already_fixed",
)

AGENT_MERGED_OUTCOMES = ("merged_clean", "merged_auto_fixed", "merged_human_edited")
ZERO_HUMAN_EDIT_OUTCOMES = ("merged_clean", "merged_auto_fixed")
NON_CODE_CLOSURE_OUTCOMES = ("closed_no_change", "closed_duplicate", "closed_not_repro", "closed_already_fixed")


class OutcomeTracker:
    """SQLite-backed outcome ledger and factory-line ROI analytics engine."""

    def __init__(self, db_path: str = "openbrain.db"):
        self.db_path = db_path
        self._init_db()

    @contextlib.contextmanager
    def _get_conn(self):
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._get_conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS job_outcomes (
                    id TEXT PRIMARY KEY,
                    task_id TEXT,
                    line_name TEXT DEFAULT 'ad-hoc',
                    playbook TEXT DEFAULT NULL,
                    worker_backend TEXT DEFAULT 'agy',
                    pr_url TEXT DEFAULT NULL,
                    outcome TEXT CHECK(outcome IN (
                        'merged_clean',
                        'merged_auto_fixed',
                        'merged_human_edited',
                        'merged_human_authored',
                        'closed_no_change',
                        'closed_duplicate',
                        'closed_not_repro',
                        'closed_already_fixed'
                    )) NOT NULL,
                    human_escalations INTEGER DEFAULT 0,
                    auto_fix_passes INTEGER DEFAULT 0,
                    tokens_used INTEGER DEFAULT 0,
                    notes TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_job_outcomes_line ON job_outcomes(line_name);
                CREATE INDEX IF NOT EXISTS idx_job_outcomes_playbook ON job_outcomes(playbook);
                CREATE INDEX IF NOT EXISTS idx_job_outcomes_outcome ON job_outcomes(outcome);
                """
            )
            conn.commit()

    def record_outcome(
        self,
        outcome: str,
        task_id: Optional[str] = None,
        line_name: str = "ad-hoc",
        playbook: Optional[str] = None,
        worker_backend: str = "agy",
        pr_url: Optional[str] = None,
        human_escalations: int = 0,
        auto_fix_passes: int = 0,
        tokens_used: int = 0,
        notes: str = "",
    ) -> str:
        """Records a job/PR outcome with strict taxonomy validation."""
        normalized = (outcome or "").strip().lower()
        if normalized not in VALID_OUTCOMES:
            raise ValueError(
                f"Invalid outcome '{outcome}'. Must be one of: {', '.join(VALID_OUTCOMES)}"
            )

        record_id = str(uuid.uuid4())
        with self._get_conn() as conn:
            conn.execute(
                """
                INSERT INTO job_outcomes (
                    id, task_id, line_name, playbook, worker_backend,
                    pr_url, outcome, human_escalations, auto_fix_passes,
                    tokens_used, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    task_id,
                    (line_name or "ad-hoc").strip(),
                    playbook.strip() if isinstance(playbook, str) and playbook.strip() else None,
                    (worker_backend or "agy").strip().lower(),
                    pr_url,
                    normalized,
                    max(0, int(human_escalations)),
                    max(0, int(auto_fix_passes)),
                    max(0, int(tokens_used)),
                    notes or "",
                ),
            )
            conn.commit()
        return record_id

    def list_outcomes(
        self,
        line_name: Optional[str] = None,
        playbook: Optional[str] = None,
        worker_backend: Optional[str] = None,
        days: Optional[int] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if line_name:
            clauses.append("line_name = ?")
            params.append(line_name.strip())
        if playbook:
            clauses.append("playbook = ?")
            params.append(playbook.strip())
        if worker_backend:
            clauses.append("worker_backend = ?")
            params.append(worker_backend.strip().lower())
        if days is not None and days > 0:
            clauses.append("created_at >= datetime('now', ?)")
            params.append(f"-{int(days)} days")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(int(limit))
        with self._get_conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM job_outcomes {where_sql} ORDER BY created_at DESC, rowid DESC LIMIT ?",
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _compute_metrics(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        counts: Dict[str, int] = {k: 0 for k in VALID_OUTCOMES}
        total_tokens = 0
        merged_tokens = 0
        total_escalations = 0
        total_auto_fixes = 0

        for r in rows:
            oc = r["outcome"]
            counts[oc] = counts.get(oc, 0) + 1
            tok = int(r.get("tokens_used") or 0)
            total_tokens += tok
            total_escalations += int(r.get("human_escalations") or 0)
            total_auto_fixes += int(r.get("auto_fix_passes") or 0)
            if oc in AGENT_MERGED_OUTCOMES:
                merged_tokens += tok

        agent_merged = sum(counts[k] for k in AGENT_MERGED_OUTCOMES)
        zero_human_edits = sum(counts[k] for k in ZERO_HUMAN_EDIT_OUTCOMES)
        pr_finished = agent_merged + counts["closed_no_change"]

        return {
            "total_jobs": len(rows),
            "by_outcome": counts,
            "agent_prs_merged": agent_merged,
            "zero_human_edit_merges": zero_human_edits,
            "zero_human_edit_rate": round(zero_human_edits / agent_merged, 4) if agent_merged else None,
            "clean_merge_rate": round(counts["merged_clean"] / agent_merged, 4) if agent_merged else None,
            "auto_fix_lift_rate": round(counts["merged_auto_fixed"] / agent_merged, 4) if agent_merged else None,
            "pr_conversion_rate": round(agent_merged / pr_finished, 4) if pr_finished else None,
            "total_tokens": total_tokens,
            "avg_tokens_per_merged_pr": round(merged_tokens / agent_merged, 1) if agent_merged else None,
            "total_human_escalations": total_escalations,
            "total_auto_fix_passes": total_auto_fixes,
        }

    def summarize(
        self,
        line_name: Optional[str] = None,
        playbook: Optional[str] = None,
        worker_backend: Optional[str] = None,
        days: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Computes aggregate and grouped outcome metrics across lines, playbooks, and workers."""
        rows = self.list_outcomes(
            line_name=line_name,
            playbook=playbook,
            worker_backend=worker_backend,
            days=days,
            limit=100000,
        )
        summary = self._compute_metrics(rows)

        by_line: Dict[str, List[Dict[str, Any]]] = {}
        by_playbook: Dict[str, List[Dict[str, Any]]] = {}
        by_worker: Dict[str, List[Dict[str, Any]]] = {}

        for r in rows:
            by_line.setdefault(r.get("line_name") or "ad-hoc", []).append(r)
            by_playbook.setdefault(r.get("playbook") or "none", []).append(r)
            by_worker.setdefault(r.get("worker_backend") or "unknown", []).append(r)

        summary["by_line"] = {k: self._compute_metrics(v) for k, v in sorted(by_line.items())}
        summary["by_playbook"] = {k: self._compute_metrics(v) for k, v in sorted(by_playbook.items())}
        summary["by_worker"] = {k: self._compute_metrics(v) for k, v in sorted(by_worker.items())}
        return summary


def format_metrics_report(summary: Dict[str, Any]) -> str:
    """Formats OutcomeTracker.summarize() into a compact CLI report."""
    def _pct(val: Optional[float]) -> str:
        return f"{val * 100:.1f}%" if val is not None else "n/a"

    lines = [
        "=== SeikoClaw Factory Outcome Metrics ===",
        f"Total jobs recorded:      {summary['total_jobs']}",
        f"Agent PRs merged:         {summary['agent_prs_merged']}",
        f"Zero-human-edit rate:     {_pct(summary['zero_human_edit_rate'])} ({summary['zero_human_edit_merges']}/{summary['agent_prs_merged']})",
        f"Clean merge rate:         {_pct(summary['clean_merge_rate'])} (auto-fix lift: {_pct(summary['auto_fix_lift_rate'])})",
        f"PR conversion rate:       {_pct(summary['pr_conversion_rate'])}",
        f"Total tokens / avg PR:    {summary['total_tokens']} / {summary['avg_tokens_per_merged_pr'] or 'n/a'}",
        f"Human escalations:        {summary['total_human_escalations']} | Auto-fix passes: {summary['total_auto_fix_passes']}",
        "",
        "Breakdown by outcome:",
    ]
    for oc, cnt in summary["by_outcome"].items():
        if cnt > 0:
            lines.append(f"  - {oc}: {cnt}")

    if summary.get("by_line"):
        lines.append("")
        lines.append("By factory line:")
        for lname, stats in summary["by_line"].items():
            lines.append(
                f"  - {lname}: {stats['total_jobs']} jobs | {stats['agent_prs_merged']} merged | "
                f"zero-edit {_pct(stats['zero_human_edit_rate'])} | avg tokens {stats['avg_tokens_per_merged_pr'] or 'n/a'}"
            )
    return "\n".join(lines)
