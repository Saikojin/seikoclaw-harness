import hashlib
import json
import time
import sqlite3
import os
from typing import List, Dict, Any, Optional, Tuple


def canonical_digest(value: Any) -> str:
    """Compute a deterministic SHA-256 hex digest for any JSON-serializable value."""
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

class HealthPatrol:
    """
    Autonomous Watchdog & Health Patrol for SeikoClaw loops.
    Detects loop spin, repetitive failures, command stalls, and context ceiling limits.
    Supports in-memory and SQLite-backed telemetry persistence.
    """
    def __init__(
        self,
        spin_threshold: int = 3,
        context_limit: int = 1000000,
        ceiling_ratio: float = 0.85,
        db_path: Optional[str] = None,
        fail_spin_threshold: Optional[int] = None,
        success_spin_threshold: int = 10,
    ):
        self.spin_threshold = spin_threshold
        self.fail_spin_threshold = fail_spin_threshold if fail_spin_threshold is not None else spin_threshold
        self.success_spin_threshold = success_spin_threshold
        self.context_limit = context_limit
        self.ceiling_ratio = ceiling_ratio
        self.db_path = db_path
        self.action_history: List[Dict[str, Any]] = []
        self.stall_events: List[Dict[str, Any]] = []
        self.operation_streaks: Dict[str, Dict[str, Any]] = {}
        if self.db_path:
            self._init_db()

    def _init_db(self):
        try:
            conn = sqlite3.connect(self.db_path)
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS health_patrol_actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action_type TEXT NOT NULL,
                    target TEXT NOT NULL,
                    signature TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    result_snippet TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()
            conn.close()
        except Exception:
            pass

    def record_action(self, action_type: str, target: Any, result_snippet: str = "", success: bool = True):
        """
        Records an action signature into health patrol buffer, per-operation streaks, and database.
        """
        snippet = str(result_snippet)
        raw = f"{action_type}:{target}:{snippet[:200]}"
        sig = hashlib.sha256(raw.encode('utf-8')).hexdigest()[:12]

        entry = {
            "action_type": action_type,
            "target": target,
            "signature": sig,
            "success": bool(success),
            "timestamp": time.time()
        }
        self.action_history.append(entry)

        op_digest = canonical_digest({"action_type": action_type, "target": target})
        result_digest = canonical_digest({"result": snippet[:500], "success": bool(success)})
        existing = self.operation_streaks.get(op_digest)
        if existing and existing["result_digest"] == result_digest:
            existing["streak"] += 1
        else:
            self.operation_streaks[op_digest] = {
                "action_type": action_type,
                "target": target,
                "result_digest": result_digest,
                "success": bool(success),
                "streak": 1,
            }

        if self.db_path:
            try:
                conn = sqlite3.connect(self.db_path)
                cur = conn.cursor()
                cur.execute("""
                    INSERT INTO health_patrol_actions (action_type, target, signature, success, result_snippet)
                    VALUES (?, ?, ?, ?, ?)
                """, (action_type, str(target), sig, int(bool(success)), snippet[:200]))
                conn.commit()
                conn.close()
            except Exception:
                pass

    def reset_streaks(self) -> None:
        """Retire active per-operation streaks without clearing action_history."""
        self.operation_streaks.clear()

    def check_spin(self) -> Tuple[bool, Optional[str]]:
        """
        Checks per-operation repetition streaks (asymmetric for failed vs successful actions)
        and consecutive failure stalls.
        """
        for entry in self.operation_streaks.values():
            streak = entry["streak"]
            action_desc = f"{entry['action_type']} on {entry['target']}"
            if not entry["success"] and streak >= self.fail_spin_threshold:
                return True, f"Agent spin detected: Repeated identical failed action {streak} times ({action_desc})."
            if entry["success"] and streak >= self.success_spin_threshold:
                return True, f"Agent spin detected: Repeated identical action {streak} times ({action_desc})."

        if len(self.action_history) >= self.spin_threshold:
            recent = self.action_history[-self.spin_threshold:]
            if all(not a["success"] for a in recent):
                return True, f"Consecutive failure stall: {self.spin_threshold} actions failed in succession."

        return False, None

    def check_context_ceiling(self, current_tokens: int) -> Tuple[bool, float]:
        """
        Checks if context tokens exceed the ceiling ratio (default 85%).
        """
        ratio = current_tokens / max(self.context_limit, 1)
        is_breached = ratio >= self.ceiling_ratio
        return is_breached, ratio

    def get_health_status(self, current_tokens: int = 0) -> Dict[str, Any]:
        total_actions = len(self.action_history)
        if self.db_path and os.path.exists(self.db_path):
            try:
                conn = sqlite3.connect(self.db_path)
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM health_patrol_actions")
                row = cur.fetchone()
                if row:
                    total_actions = row[0]
                # Load recent actions if in-memory buffer is empty
                if not self.action_history:
                    cur.execute("""
                        SELECT action_type, target, signature, success, created_at 
                        FROM health_patrol_actions ORDER BY id DESC LIMIT 10
                    """)
                    rows = cur.fetchall()
                    for r in reversed(rows):
                        self.action_history.append({
                            "action_type": r[0],
                            "target": r[1],
                            "signature": r[2],
                            "success": bool(r[3]),
                            "timestamp": time.time()
                        })
                conn.close()
            except Exception:
                pass

        is_spinning, spin_msg = self.check_spin()
        ceiling_breached, ratio = self.check_context_ceiling(current_tokens)
        
        status = "HEALTHY"
        recommendations = []

        if is_spinning:
            status = "STALLED"
            recommendations.append("Trigger circuit-breaker: interrupt current execution, query OpenBrain for past mistakes, or summon Seikojin QA Strategist.")

        if ceiling_breached:
            status = "CONTEXT_CEILING" if status == "HEALTHY" else "CRITICAL"
            recommendations.append(f"Context utilization at {ratio*100:.1f}%. Trigger automatic memory checkpoint and re-prime next frontier task.")

        return {
            "status": status,
            "is_spinning": is_spinning,
            "spin_reason": spin_msg,
            "context_utilization": ratio,
            "ceiling_breached": ceiling_breached,
            "total_actions": total_actions,
            "recommendations": recommendations
        }
