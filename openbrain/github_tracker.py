"""
First-Class GitHub Issues & PRs Tracker + Automated Review-Bot Fix Loop (`pr-fix`).

Wraps the official `gh` CLI with zero extra Python dependencies:
  - Creates issues and PRs formatted with SeikoClaw's Summary / Evidence / Merge Danger template
  - Fetches unresolved PR review comments and failing CI checks
  - Runs a bounded auto-fix loop (hard cap, watchdog circuit-breaker) via ResilientWorkerRouter
  - Enforces the human merge barrier: NEVER invokes `gh pr merge`
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from openbrain.watchdog import HealthPatrol
from openbrain.worker_adapter import ResilientWorkerRouter


def resolve_gh_binary() -> Optional[str]:
    env_bin = os.getenv("GH_BIN")
    if env_bin and os.path.isfile(env_bin):
        return env_bin
    found = shutil.which("gh")
    if found:
        return found
    for candidate in (
        Path("C:/Program Files/GitHub CLI/gh.exe"),
        Path("C:/Program Files (x86)/GitHub CLI/gh.exe"),
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def format_pr_body(
    summary: str,
    before_evidence: str,
    after_evidence: str,
    door: str = "two-way",
    blast_radius: str = "Scoped to modified module(s).",
    line_name: Optional[str] = None,
    task_id: Optional[str] = None,
) -> str:
    """Formats a PR description using SeikoClaw's pr/SKILL.md contract."""
    meta_bits = []
    if line_name:
        meta_bits.append(f"**Factory Line:** `{line_name}`")
    if task_id:
        meta_bits.append(f"**Task ID:** `{task_id}`")
    meta_header = (" | ".join(meta_bits) + "\n\n") if meta_bits else ""
    return (
        f"{meta_header}"
        f"## Summary\n\n{summary.strip()}\n\n"
        f"## Evidence\n\n"
        f"- **Before:** {before_evidence.strip()}\n"
        f"- **After:** {after_evidence.strip()}\n\n"
        f"## Merge Danger\n\n"
        f"**Door:** {door}\n"
        f"**Blast Radius:** {blast_radius.strip()}\n"
    )


class GitHubTracker:
    """Thin, testable wrapper over `gh` CLI for issues, PRs, and review feedback."""

    def __init__(
        self,
        repo: Optional[str] = None,
        command_runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
        gh_bin: Optional[str] = None,
    ):
        self.repo = repo
        self.command_runner = command_runner or subprocess.run
        self._gh_bin = gh_bin

    def binary(self) -> Optional[str]:
        return self._gh_bin or resolve_gh_binary()

    def is_available(self) -> bool:
        return self.binary() is not None

    def _run_gh(self, args: List[str], cwd: Optional[str] = None) -> subprocess.CompletedProcess:
        gh = self.binary()
        if not gh:
            raise RuntimeError("GitHub CLI (`gh`) not found. Install gh or set GH_BIN.")
        # Hard guardrail: never allow automated PR merge calls through GitHubTracker
        if len(args) >= 2 and args[0] == "pr" and args[1] == "merge":
            raise PermissionError("Automated PR merging is prohibited by SeikoClaw Rule 04 (human merge barrier).")
        cmd = [gh, *args]
        if self.repo and "--repo" not in args and "-R" not in args and args[0] != "api":
            cmd.extend(["--repo", self.repo])
        return self.command_runner(
            cmd,
            shell=False,
            capture_output=True,
            text=True,
            cwd=cwd or os.getcwd(),
            timeout=60,
        )

    def create_issue(
        self,
        title: str,
        body: str,
        labels: Optional[List[str]] = None,
        cwd: Optional[str] = None,
    ) -> Dict[str, Any]:
        args = ["issue", "create", "--title", title, "--body", body]
        for lbl in labels or []:
            args.extend(["--label", lbl])
        proc = self._run_gh(args, cwd=cwd)
        if proc.returncode != 0:
            return {"ok": False, "error": (proc.stderr or proc.stdout).strip()}
        return {"ok": True, "url": (proc.stdout or "").strip()}

    def open_pr(
        self,
        title: str,
        body: str,
        base: str = "main",
        head: Optional[str] = None,
        draft: bool = False,
        cwd: Optional[str] = None,
    ) -> Dict[str, Any]:
        args = ["pr", "create", "--title", title, "--body", body, "--base", base]
        if head:
            args.extend(["--head", head])
        if draft:
            args.append("--draft")
        proc = self._run_gh(args, cwd=cwd)
        if proc.returncode != 0:
            return {"ok": False, "error": (proc.stderr or proc.stdout).strip()}
        return {"ok": True, "url": (proc.stdout or "").strip()}

    def comment_on_pr(self, pr_number: int | str, body: str, cwd: Optional[str] = None) -> Dict[str, Any]:
        proc = self._run_gh(["pr", "comment", str(pr_number), "--body", body], cwd=cwd)
        if proc.returncode != 0:
            return {"ok": False, "error": (proc.stderr or proc.stdout).strip()}
        return {"ok": True, "output": (proc.stdout or "").strip()}

    def fetch_pr_feedback(self, pr_number: int | str, cwd: Optional[str] = None) -> Dict[str, Any]:
        """
        Inspects a GitHub PR via `gh pr view --json ...` and extracts actionable
        review-bot/reviewer comments and failing CI checks.
        """
        fields = "number,title,url,headRefName,baseRefName,state,reviews,comments,statusCheckRollup"
        proc = self._run_gh(["pr", "view", str(pr_number), "--json", fields], cwd=cwd)
        if proc.returncode != 0:
            return {
                "ok": False,
                "pr_number": int(pr_number),
                "error": (proc.stderr or proc.stdout).strip(),
            }

        data = json.loads(proc.stdout or "{}")
        actionable_comments: List[Dict[str, str]] = []
        failing_checks: List[Dict[str, str]] = []

        for rev in data.get("reviews") or []:
            state = str(rev.get("state") or "").upper()
            body = str(rev.get("body") or "").strip()
            author = (rev.get("author") or {}).get("login", "reviewer")
            if state in ("CHANGES_REQUESTED", "COMMENTED") and body:
                actionable_comments.append(
                    {"source": f"review:{author}", "state": state, "body": body}
                )

        for c in data.get("comments") or []:
            body = str(c.get("body") or "").strip()
            author = (c.get("author") or {}).get("login", "commenter")
            if not body:
                continue
            # Ignore our own SeikoClaw status receipts so we do not loop on ourselves
            if body.startswith("<!-- seikoclaw-pr-fix -->"):
                continue
            actionable_comments.append(
                {"source": f"comment:{author}", "state": "COMMENT", "body": body}
            )

        for chk in data.get("statusCheckRollup") or []:
            conclusion = str(chk.get("conclusion") or chk.get("state") or "").upper()
            name = str(chk.get("name") or chk.get("context") or "check")
            if conclusion in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED"):
                failing_checks.append(
                    {
                        "name": name,
                        "conclusion": conclusion,
                        "details_url": str(chk.get("detailsUrl") or chk.get("targetUrl") or ""),
                    }
                )

        return {
            "ok": True,
            "pr_number": data.get("number", int(pr_number)),
            "title": data.get("title", ""),
            "url": data.get("url", ""),
            "head_ref": data.get("headRefName", ""),
            "base_ref": data.get("baseRefName", ""),
            "state": data.get("state", ""),
            "actionable_comments": actionable_comments,
            "failing_checks": failing_checks,
            "needs_fix": bool(actionable_comments or failing_checks),
        }


class PRAutoFixer:
    """
    Bounded automated review-bot / CI fix loop for agent-opened GitHub PRs.
    Runs at most `max_passes` iterations (default 2) with HealthPatrol spin detection
    and never merges the PR automatically.
    """

    def __init__(
        self,
        tracker: GitHubTracker,
        worker_router: ResilientWorkerRouter,
        watchdog: Optional[HealthPatrol] = None,
        safety_validator: Optional[Callable[[str], Tuple[bool, str]]] = None,
        command_runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
    ):
        self.tracker = tracker
        self.worker_router = worker_router
        self.watchdog = watchdog or HealthPatrol()
        self.safety_validator = safety_validator
        self.command_runner = command_runner or subprocess.run

    @staticmethod
    def _build_fix_instructions(feedback: Dict[str, Any]) -> str:
        lines = [
            f"Address unresolved review comments and failing CI checks on PR #{feedback['pr_number']} ({feedback.get('title', '')}).",
            "Do NOT merge the PR. Only apply minimal, root-cause fixes and run verification.",
        ]
        if feedback.get("failing_checks"):
            lines.append("\nFailing CI Checks:")
            for chk in feedback["failing_checks"]:
                lines.append(f"- {chk['name']}: {chk['conclusion']} {chk.get('details_url', '')}".strip())
        if feedback.get("actionable_comments"):
            lines.append("\nReview Comments:")
            for c in feedback["actionable_comments"]:
                lines.append(f"- [{c['source']}] {c['body'][:400]}")
        return "\n".join(lines)

    def run_fix_loop(
        self,
        pr_number: int | str,
        verify_command: Optional[str] = None,
        max_passes: int = 2,
        preferences: Optional[List[Dict[str, Any]]] = None,
        cwd: Optional[str] = None,
        dry_run: bool = False,
        post_comment: bool = False,
    ) -> Dict[str, Any]:
        capped_passes = max(1, min(int(max_passes), 5))
        runs: List[Dict[str, Any]] = []
        last_feedback: Dict[str, Any] = {}

        for attempt in range(1, capped_passes + 1):
            feedback = self.tracker.fetch_pr_feedback(pr_number, cwd=cwd)
            last_feedback = feedback
            if not feedback.get("ok"):
                return {
                    "ok": False,
                    "pr_number": int(pr_number),
                    "status": "error",
                    "error": feedback.get("error", "Failed to fetch PR feedback."),
                    "passes_run": attempt - 1,
                    "merged": False,
                    "runs": runs,
                }

            if not feedback.get("needs_fix"):
                return {
                    "ok": True,
                    "pr_number": int(pr_number),
                    "status": "clean" if attempt == 1 else "fixed_awaiting_review",
                    "passes_run": attempt - 1,
                    "merged": False,
                    "runs": runs,
                }

            instructions = self._build_fix_instructions(feedback)
            worker_res = self.worker_router.run_task(
                task_id=f"pr-{pr_number}-pass-{attempt}",
                title=f"Auto-fix PR #{pr_number}: {feedback.get('title', '')}",
                description=instructions,
                verify_command=verify_command,
                preferences=preferences,
                cwd=cwd,
                dry_run=dry_run,
            )

            verify_ok = True
            verify_out = ""
            if not dry_run and worker_res.ok and verify_command:
                if self.safety_validator is not None:
                    safe, why = self.safety_validator(verify_command)
                    if not safe:
                        return {
                            "ok": False,
                            "pr_number": int(pr_number),
                            "status": "blocked_by_guard",
                            "error": why,
                            "passes_run": attempt,
                            "merged": False,
                            "runs": runs,
                        }
                vproc = self.command_runner(
                    verify_command,
                    shell=True,
                    capture_output=True,
                    text=True,
                    cwd=cwd or os.getcwd(),
                    timeout=300,
                )
                verify_ok = (vproc.returncode == 0)
                verify_out = ((vproc.stdout or "") + (vproc.stderr or "")).strip()[:300]

            step_ok = worker_res.ok and verify_ok
            self.watchdog.record_action(
                action_type="pr_fix_pass",
                target=f"pr-{pr_number}",
                result_snippet=verify_out or worker_res.stderr[:200] or worker_res.stdout[:200],
                success=step_ok,
            )
            runs.append(
                {
                    "pass": attempt,
                    "worker": worker_res.to_dict(),
                    "verify_ok": verify_ok,
                    "verify_snippet": verify_out,
                    "comments_seen": len(feedback.get("actionable_comments", [])),
                    "failing_checks_seen": len(feedback.get("failing_checks", [])),
                }
            )

            if dry_run:
                return {
                    "ok": True,
                    "pr_number": int(pr_number),
                    "status": "dry_run",
                    "passes_run": 1,
                    "merged": False,
                    "runs": runs,
                }

            spinning, spin_reason = self.watchdog.check_spin()
            if spinning:
                return {
                    "ok": False,
                    "pr_number": int(pr_number),
                    "status": "escalate_human",
                    "error": spin_reason,
                    "passes_run": attempt,
                    "merged": False,
                    "runs": runs,
                }

            if step_ok:
                if post_comment:
                    self.tracker.comment_on_pr(
                        pr_number,
                        f"<!-- seikoclaw-pr-fix -->\nAutomated fix pass {attempt} completed using `{worker_res.backend}` and passed local verification. Ready for human review.",
                        cwd=cwd,
                    )
                return {
                    "ok": True,
                    "pr_number": int(pr_number),
                    "status": "fixed_awaiting_review",
                    "passes_run": attempt,
                    "merged": False,
                    "runs": runs,
                }

        return {
            "ok": False,
            "pr_number": int(pr_number),
            "status": "escalate_human",
            "error": f"Exhausted {capped_passes} automated fix pass(es) without clean verification.",
            "passes_run": len(runs),
            "merged": False,
            "last_feedback": {
                "comments": len(last_feedback.get("actionable_comments", [])),
                "failing_checks": len(last_feedback.get("failing_checks", [])),
            },
            "runs": runs,
        }
