"""
Declarative Software Factory Lines for SeikoClaw OpenBrain.

Connects a recurring telemetry/health intake probe to:
  - A named subsystem owner and standing owner preferences
  - Problem fingerprinting & deduplication
  - An open-queue cap (max_open_prs) so reviewers are never buried
  - A SeikoClaw execution playbook and preferred coding worker backend
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

try:
    import yaml
except ImportError:
    yaml = None

from openbrain.playbooks import get_playbook
from openbrain.task_graph import TaskGraph, compute_problem_fingerprint


@dataclass
class FactoryLine:
    name: str
    intake_command: str
    owner: str = "unassigned"
    description: str = ""
    schedule: str = "daily"
    playbook: str = "bug-fix"
    worker_backend: str = "agy"
    fallback_backend: Optional[str] = None
    tracker: str = "github"
    max_open_prs: int = 5
    cooldown_hours: int = 24
    preferences_scope: str = ""
    verify_command: Optional[str] = None
    source_path: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("FactoryLine.name must not be empty.")
        if not self.intake_command or not self.intake_command.strip():
            raise ValueError(f"FactoryLine '{self.name}' requires intake_command.")
        if not self.preferences_scope:
            self.preferences_scope = self.name
        if self.playbook and get_playbook(self.playbook) is None:
            raise ValueError(f"FactoryLine '{self.name}' references unknown playbook '{self.playbook}'.")
        if self.tracker not in ("github", "local"):
            raise ValueError(f"FactoryLine '{self.name}' has invalid tracker '{self.tracker}' (expected github or local).")
        self.max_open_prs = max(1, int(self.max_open_prs))
        self.cooldown_hours = max(0, int(self.cooldown_hours))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "owner": self.owner,
            "description": self.description,
            "schedule": self.schedule,
            "intake_command": self.intake_command,
            "playbook": self.playbook,
            "worker_backend": self.worker_backend,
            "fallback_backend": self.fallback_backend,
            "tracker": self.tracker,
            "max_open_prs": self.max_open_prs,
            "cooldown_hours": self.cooldown_hours,
            "preferences_scope": self.preferences_scope,
            "verify_command": self.verify_command,
            "source_path": self.source_path,
        }


def _parse_line_file(path: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
    elif yaml is not None:
        data = yaml.safe_load(raw)
    else:
        raise RuntimeError("PyYAML is required to load .yaml factory line definitions.")
    if not isinstance(data, dict):
        raise ValueError(f"Factory line definition in {path} must be a mapping.")
    return data


def load_factory_line(path: str | Path) -> FactoryLine:
    """Loads and validates a single FactoryLine definition from YAML or JSON."""
    p = Path(path).resolve()
    data = _parse_line_file(p)
    known = {
        "name", "owner", "description", "schedule", "intake_command", "playbook",
        "worker_backend", "fallback_backend", "tracker", "max_open_prs",
        "cooldown_hours", "preferences_scope", "verify_command",
    }
    kwargs = {k: v for k, v in data.items() if k in known}
    extra = {k: v for k, v in data.items() if k not in known}
    return FactoryLine(source_path=str(p), extra=extra, **kwargs)


def discover_factory_lines(lines_dir: str | Path = ".seikoclaw/lines") -> List[FactoryLine]:
    """Discovers all valid YAML/JSON factory line files in lines_dir."""
    base = Path(lines_dir)
    if not base.is_dir():
        return []
    found: List[FactoryLine] = []
    for p in sorted(base.iterdir()):
        if not p.is_file():
            continue
        if p.suffix.lower() in (".yaml", ".yml", ".json"):
            found.append(load_factory_line(p))
    return found


def parse_intake_candidates(stdout: str) -> List[Dict[str, Any]]:
    """
    Parses JSON output emitted by an intake_command.
    Accepts either {"candidates": [...]} or a bare JSON array [...].
    """
    text = (stdout or "").strip()
    if not text:
        return []
    data = json.loads(text)
    if isinstance(data, dict):
        cands = data.get("candidates", [])
    elif isinstance(data, list):
        cands = data
    else:
        raise ValueError("Intake command output must be a JSON object with 'candidates' or a JSON list.")
    if not isinstance(cands, list):
        raise ValueError("'candidates' must be a list.")
    normalized = []
    for idx, item in enumerate(cands):
        if not isinstance(item, dict):
            continue
        subject = str(item.get("subject_key") or item.get("subject") or f"item-{idx}").strip()
        symptom = str(item.get("symptom") or item.get("symptom_signature") or item.get("title") or "").strip()
        title = str(item.get("title") or f"{subject}: {symptom[:80]}").strip()
        normalized.append(
            {
                "subject_key": subject,
                "symptom": symptom or title,
                "title": title,
                "description": str(item.get("description") or "").strip(),
                "priority": int(item.get("priority", 2)),
                "verify_command": item.get("verify_command"),
                "metadata": item.get("metadata") if isinstance(item.get("metadata"), dict) else {},
            }
        )
    return normalized


class LineRunner:
    """Executes declarative FactoryLine intake, deduplication, queueing, and optional dispatch."""

    def __init__(
        self,
        task_graph: TaskGraph,
        memory_engine: Any = None,
        safety_validator: Optional[Callable[[str], tuple]] = None,
        command_runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
    ):
        self.graph = task_graph
        self.memory = memory_engine
        self.safety_validator = safety_validator
        self.command_runner = command_runner or subprocess.run

    def _load_preferences(self, scope: str) -> List[Dict[str, Any]]:
        if self.memory is None or not hasattr(self.memory, "get_preferences"):
            return []
        return self.memory.get_preferences(scope=scope, include_global=True, active_only=True)

    @staticmethod
    def _format_preferences_block(prefs: List[Dict[str, Any]]) -> str:
        if not prefs:
            return ""
        lines = ["Standing Owner Preferences:"]
        for p in prefs:
            lines.append(f"- [{p.get('scope')}/{p.get('pref_key')}] {p.get('rule_text')}")
        return "\n".join(lines)

    def run_line(
        self,
        line: FactoryLine,
        cwd: Optional[str] = None,
        dry_run: bool = False,
        execute: bool = False,
        worker_adapter: Any = None,
    ) -> Dict[str, Any]:
        """Runs one intake cycle for `line` with safety checks, queue caps, and deduplication."""
        if self.safety_validator is not None:
            is_safe, reason = self.safety_validator(line.intake_command)
            if not is_safe:
                return {
                    "ok": False,
                    "line": line.name,
                    "error": f"Intake command blocked by safety guard: {reason}",
                }

        active_count = self.graph.count_active_line_tasks(line.name)
        remaining_slots = max(0, line.max_open_prs - active_count)

        proc = self.command_runner(
            line.intake_command,
            shell=True,
            capture_output=True,
            text=True,
            cwd=cwd or os.getcwd(),
            timeout=120,
        )
        if proc.returncode != 0:
            return {
                "ok": False,
                "line": line.name,
                "error": f"Intake command exited {proc.returncode}: {(proc.stderr or proc.stdout or '').strip()[:300]}",
            }

        candidates = parse_intake_candidates(proc.stdout)
        prefs = self._load_preferences(line.preferences_scope)
        pref_block = self._format_preferences_block(prefs)

        created_tasks: List[Dict[str, Any]] = []
        skipped_duplicates: List[Dict[str, Any]] = []
        capped_candidates: List[Dict[str, Any]] = []
        executions: List[Dict[str, Any]] = []

        for cand in candidates:
            fp = compute_problem_fingerprint(line.name, cand["subject_key"], cand["symptom"])
            check = self.graph.check_fingerprint(fp)
            if check["is_duplicate"]:
                skipped_duplicates.append(
                    {
                        "fingerprint": fp,
                        "subject_key": cand["subject_key"],
                        "reason": check["reason"],
                        "existing_task_id": (check["record"] or {}).get("task_id"),
                    }
                )
                continue

            if len(created_tasks) >= remaining_slots:
                capped_candidates.append(
                    {
                        "fingerprint": fp,
                        "subject_key": cand["subject_key"],
                        "title": cand["title"],
                    }
                )
                continue

            full_desc_parts = [cand["description"]] if cand["description"] else []
            pb_def = get_playbook(line.playbook) if line.playbook else None
            if pb_def:
                step_lines = [f"Playbook ({line.playbook}):"] + [
                    f"{i}. {s['title']}: {s['description']}"
                    for i, s in enumerate(pb_def.get("steps", []), 1)
                ]
                full_desc_parts.append("\n".join(step_lines))
            if pref_block:
                full_desc_parts.append(pref_block)
            full_desc = "\n\n".join(full_desc_parts)

            if dry_run:
                created_tasks.append(
                    {
                        "task_id": None,
                        "dry_run": True,
                        "fingerprint": fp,
                        "title": cand["title"],
                        "playbook": line.playbook,
                        "worker_backend": line.worker_backend,
                    }
                )
                continue

            task_meta = dict(cand.get("metadata") or {})
            task_meta["worker_backend"] = line.worker_backend
            if line.fallback_backend:
                task_meta["fallback_backend"] = line.fallback_backend
            if cand.get("verify_command") or line.verify_command:
                task_meta["verify_command"] = cand.get("verify_command") or line.verify_command
            task_meta["tracker"] = line.tracker

            # Keep line tasks directly claimable by `loop --dag` (playbook steps live in brief)
            task_id, was_created, dedupe_reason = self.graph.create_task_deduped(
                title=f"[{line.name}] {cand['title']}",
                description=full_desc,
                priority=cand["priority"],
                gate_metadata=task_meta,
                playbook=line.playbook,
                line_name=line.name,
                fingerprint=fp,
                subject_key=cand["subject_key"],
                symptom_signature=cand["symptom"],
                cooldown_hours=line.cooldown_hours,
                expand_playbook=False,
            )
            if not was_created:
                skipped_duplicates.append(
                    {
                        "fingerprint": fp,
                        "subject_key": cand["subject_key"],
                        "reason": dedupe_reason,
                        "existing_task_id": task_id,
                    }
                )
                continue

            entry = {
                "task_id": task_id,
                "fingerprint": fp,
                "title": cand["title"],
                "playbook": line.playbook,
                "worker_backend": line.worker_backend,
            }
            created_tasks.append(entry)

            if execute and worker_adapter is not None:
                exec_res = worker_adapter.run_task(
                    task_id=task_id,
                    title=cand["title"],
                    description=full_desc,
                    verify_command=task_meta.get("verify_command"),
                    preferences=prefs,
                    cwd=cwd or os.getcwd(),
                )
                exec_dict = exec_res.to_dict() if hasattr(exec_res, "to_dict") else dict(exec_res)
                verify_ok = True
                verify_cmd = task_meta.get("verify_command")
                if exec_dict.get("ok") and verify_cmd:
                    if self.safety_validator is not None:
                        safe, why = self.safety_validator(verify_cmd)
                        if not safe:
                            verify_ok = False
                            exec_dict["verify_error"] = f"Blocked by safety guard: {why}"
                    if verify_ok:
                        vproc = self.command_runner(
                            verify_cmd,
                            shell=True,
                            capture_output=True,
                            text=True,
                            cwd=cwd or os.getcwd(),
                            timeout=300,
                        )
                        verify_ok = (vproc.returncode == 0)
                        exec_dict["verify_exit_code"] = vproc.returncode
                exec_dict["verify_ok"] = verify_ok
                if exec_dict.get("ok") and verify_ok:
                    self.graph.close_task(task_id, reason="completed", cooldown_hours=line.cooldown_hours)
                    exec_dict["task_closed"] = True
                else:
                    exec_dict["task_closed"] = False
                executions.append(exec_dict)

        return {
            "ok": True,
            "line": line.name,
            "owner": line.owner,
            "dry_run": dry_run,
            "active_tasks_before": active_count,
            "max_open_prs": line.max_open_prs,
            "candidates_found": len(candidates),
            "tasks_created": created_tasks,
            "skipped_duplicates": skipped_duplicates,
            "capped_by_queue_limit": capped_candidates,
            "active_preferences_count": len(prefs),
            "executions": executions,
        }
