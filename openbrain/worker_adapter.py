"""
Pluggable Coding-Agent Worker Adapter for SeikoClaw Factory Execution.

Decouples orchestration (OpenBrain DAG, lines, preferences, gates) from the
underlying coding agent CLI so lines can run on `agy` (first-class default),
`claude`, `codex`, or `shell` and fail over cleanly during outages or quota caps.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


@dataclass
class WorkerResult:
    ok: bool
    backend: str
    task_id: str
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    command: Any = None
    used_fallback: bool = False
    fallback_reason: Optional[str] = None
    est_tokens: int = 0
    dry_run: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "backend": self.backend,
            "task_id": self.task_id,
            "exit_code": self.exit_code,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "command": self.command,
            "used_fallback": self.used_fallback,
            "fallback_reason": self.fallback_reason,
            "est_tokens": self.est_tokens,
            "dry_run": self.dry_run,
        }


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def build_worker_brief(
    task_id: str,
    title: str,
    description: str = "",
    verify_command: Optional[str] = None,
    preferences: Optional[List[Dict[str, Any]]] = None,
    extra_instructions: Optional[str] = None,
) -> str:
    """Builds a concise, deterministic execution brief for any coding-agent worker."""
    sections = [
        f"Task ID: {task_id}",
        f"Objective: {title}",
    ]
    if description and description.strip():
        sections.append(f"Context:\n{description.strip()}")
    if preferences:
        pref_lines = [
            f"- [{p.get('scope', 'global')}/{p.get('pref_key', 'rule')}] {p.get('rule_text', '').strip()}"
            for p in preferences
            if p.get("rule_text")
        ]
        if pref_lines:
            sections.append("Standing Owner Preferences (must obey):\n" + "\n".join(pref_lines))
    if verify_command:
        sections.append(
            f"Proof Requirement:\nRun `{verify_command}` and confirm exit code 0 before finishing. "
            "Capture before/after evidence. Never auto-merge to main."
        )
    if extra_instructions and extra_instructions.strip():
        sections.append(extra_instructions.strip())
    return "\n\n".join(sections)


class BaseCodingWorker:
    name: str = "base"

    def __init__(
        self,
        command_runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
        safety_validator: Optional[Callable[[str], Tuple[bool, str]]] = None,
        timeout: int = 600,
    ):
        self.command_runner = command_runner or subprocess.run
        self.safety_validator = safety_validator
        self.timeout = timeout

    def resolve_binary(self) -> Optional[str]:
        return None

    def is_available(self) -> bool:
        return self.resolve_binary() is not None

    def _is_batch_shim(self, binary: Optional[str]) -> bool:
        return bool(binary and binary.lower().endswith((".cmd", ".bat")))

    def build_command(self, brief: str, **kwargs: Any) -> Any:
        raise NotImplementedError

    def build_invocation(self, brief: str, **kwargs: Any) -> Tuple[Any, Optional[str]]:
        """
        Returns (cmd, stdin_input).
        For Windows .cmd/.bat shims, passes untrusted multiline prompts over stdin
        instead of positional argv to prevent cmd.exe newline truncation and
        metacharacter injection (CVE-2024-24576 class).
        """
        return self.build_command(brief, **kwargs), None

    def run_task(
        self,
        task_id: str,
        title: str,
        description: str = "",
        verify_command: Optional[str] = None,
        preferences: Optional[List[Dict[str, Any]]] = None,
        extra_instructions: Optional[str] = None,
        cwd: Optional[str] = None,
        dry_run: bool = False,
        shell_command: Optional[str] = None,
    ) -> WorkerResult:
        brief = build_worker_brief(
            task_id=task_id,
            title=title,
            description=description,
            verify_command=verify_command,
            preferences=preferences,
            extra_instructions=extra_instructions,
        )
        try:
            cmd, stdin_input = self.build_invocation(brief, shell_command=shell_command)
        except ValueError as exc:
            return WorkerResult(
                ok=False,
                backend=self.name,
                task_id=task_id,
                exit_code=1,
                stderr=str(exc),
                dry_run=dry_run,
            )

        if dry_run:
            return WorkerResult(
                ok=True,
                backend=self.name,
                task_id=task_id,
                exit_code=0,
                stdout=brief,
                command=cmd,
                est_tokens=_estimate_tokens(brief),
                dry_run=True,
            )

        if not self.is_available():
            return WorkerResult(
                ok=False,
                backend=self.name,
                task_id=task_id,
                exit_code=127,
                stderr=f"Worker backend '{self.name}' binary not found on PATH.",
                command=cmd,
            )

        use_shell = isinstance(cmd, str)
        if use_shell and self.safety_validator is not None:
            is_safe, reason = self.safety_validator(cmd)
            if not is_safe:
                return WorkerResult(
                    ok=False,
                    backend=self.name,
                    task_id=task_id,
                    exit_code=2,
                    stderr=f"Blocked by safety guard: {reason}",
                    command=cmd,
                )

        run_kwargs: Dict[str, Any] = {
            "shell": use_shell,
            "capture_output": True,
            "text": True,
            "cwd": cwd or os.getcwd(),
            "timeout": self.timeout,
        }
        if stdin_input is not None:
            run_kwargs["input"] = stdin_input

        proc = self.command_runner(cmd, **run_kwargs)
        out = proc.stdout or ""
        err = proc.stderr or ""
        return WorkerResult(
            ok=(proc.returncode == 0),
            backend=self.name,
            task_id=task_id,
            exit_code=proc.returncode,
            stdout=out,
            stderr=err,
            command=cmd,
            est_tokens=_estimate_tokens(brief + out + err),
        )


class AgyWorkerAdapter(BaseCodingWorker):
    """First-class Antigravity (`agy`) CLI coding worker adapter."""

    name: str = "agy"

    def resolve_binary(self) -> Optional[str]:
        env_bin = os.getenv("AGY_BIN")
        if env_bin and os.path.isfile(env_bin):
            return env_bin
        found = shutil.which("agy")
        if found:
            return found
        home = Path.home()
        for candidate in (
            home / ".gemini" / "antigravity" / "bin" / "agy.exe",
            home / ".gemini" / "antigravity" / "bin" / "agy.cmd",
            home / ".gemini" / "antigravity" / "bin" / "agy",
        ):
            if candidate.is_file():
                return str(candidate)
        return None

    def build_command(self, brief: str, **kwargs: Any) -> List[str]:
        binary = self.resolve_binary() or "agy"
        if self._is_batch_shim(binary):
            return [binary, "run"]
        return [binary, "run", brief]

    def build_invocation(self, brief: str, **kwargs: Any) -> Tuple[List[str], Optional[str]]:
        binary = self.resolve_binary() or "agy"
        if self._is_batch_shim(binary):
            return [binary, "run"], brief
        return [binary, "run", brief], None


class ClaudeWorkerAdapter(BaseCodingWorker):
    """Claude Code (`claude -p`) coding worker adapter."""

    name: str = "claude"

    def resolve_binary(self) -> Optional[str]:
        env_bin = os.getenv("CLAUDE_BIN")
        if env_bin and os.path.isfile(env_bin):
            return env_bin
        return shutil.which("claude")

    def build_command(self, brief: str, **kwargs: Any) -> List[str]:
        binary = self.resolve_binary() or "claude"
        if self._is_batch_shim(binary):
            return [binary, "-p"]
        return [binary, "-p", brief]

    def build_invocation(self, brief: str, **kwargs: Any) -> Tuple[List[str], Optional[str]]:
        binary = self.resolve_binary() or "claude"
        if self._is_batch_shim(binary):
            return [binary, "-p"], brief
        return [binary, "-p", brief], None


class CodexWorkerAdapter(BaseCodingWorker):
    """OpenAI Codex (`codex exec`) coding worker adapter."""

    name: str = "codex"

    def resolve_binary(self) -> Optional[str]:
        env_bin = os.getenv("CODEX_BIN")
        if env_bin and os.path.isfile(env_bin):
            return env_bin
        return shutil.which("codex")

    def build_command(self, brief: str, **kwargs: Any) -> List[str]:
        binary = self.resolve_binary() or "codex"
        if self._is_batch_shim(binary):
            return [binary, "exec", "-"]
        return [binary, "exec", brief]

    def build_invocation(self, brief: str, **kwargs: Any) -> Tuple[List[str], Optional[str]]:
        binary = self.resolve_binary() or "codex"
        if self._is_batch_shim(binary):
            return [binary, "exec", "-"], brief
        return [binary, "exec", brief], None


class ShellWorkerAdapter(BaseCodingWorker):
    """Direct shell command worker (fail-closed: requires an explicit shell_command)."""

    name: str = "shell"

    def resolve_binary(self) -> Optional[str]:
        return "shell"

    def is_available(self) -> bool:
        return True

    def build_command(self, brief: str, **kwargs: Any) -> str:
        cmd = kwargs.get("shell_command")
        if cmd and isinstance(cmd, str) and cmd.strip():
            return cmd.strip()
        raise ValueError(
            "ShellWorkerAdapter requires an explicit shell_command; refusing no-op execution."
        )


_ADAPTER_REGISTRY = {
    "agy": AgyWorkerAdapter,
    "claude": ClaudeWorkerAdapter,
    "codex": CodexWorkerAdapter,
    "shell": ShellWorkerAdapter,
}


def get_worker_adapter(
    backend: str = "agy",
    command_runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
    safety_validator: Optional[Callable[[str], Tuple[bool, str]]] = None,
    timeout: int = 600,
) -> BaseCodingWorker:
    key = (backend or "agy").strip().lower()
    cls = _ADAPTER_REGISTRY.get(key)
    if cls is None:
        raise ValueError(f"Unknown worker backend '{backend}'. Valid: {', '.join(sorted(_ADAPTER_REGISTRY))}")
    return cls(command_runner=command_runner, safety_validator=safety_validator, timeout=timeout)


class ResilientWorkerRouter:
    """
    Routes a task to a primary coding-agent backend (default `agy`) and automatically
    fails over to a fallback backend if the primary is missing or hits an outage/failure.
    """

    def __init__(
        self,
        primary: str = "agy",
        fallback: Optional[str] = None,
        command_runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
        safety_validator: Optional[Callable[[str], Tuple[bool, str]]] = None,
        timeout: int = 600,
        adapters: Optional[Dict[str, BaseCodingWorker]] = None,
    ):
        self.primary_name = (primary or "agy").strip().lower()
        self.fallback_name = fallback.strip().lower() if isinstance(fallback, str) and fallback.strip() else None
        if adapters is not None:
            self._adapters = adapters
        else:
            self._adapters = {
                name: get_worker_adapter(
                    name,
                    command_runner=command_runner,
                    safety_validator=safety_validator,
                    timeout=timeout,
                )
                for name in _ADAPTER_REGISTRY
            }

    def get_adapter(self, name: str) -> BaseCodingWorker:
        key = name.strip().lower()
        if key not in self._adapters:
            raise ValueError(f"Unknown worker backend '{name}'.")
        return self._adapters[key]

    def run_task(
        self,
        task_id: str,
        title: str,
        description: str = "",
        verify_command: Optional[str] = None,
        preferences: Optional[List[Dict[str, Any]]] = None,
        extra_instructions: Optional[str] = None,
        cwd: Optional[str] = None,
        dry_run: bool = False,
        shell_command: Optional[str] = None,
    ) -> WorkerResult:
        primary = self.get_adapter(self.primary_name)

        if dry_run:
            return primary.run_task(
                task_id=task_id,
                title=title,
                description=description,
                verify_command=verify_command,
                preferences=preferences,
                extra_instructions=extra_instructions,
                cwd=cwd,
                dry_run=True,
                shell_command=shell_command,
            )

        fail_reason: Optional[str] = None
        if not primary.is_available():
            fail_reason = f"Primary backend '{self.primary_name}' unavailable"
        else:
            res = primary.run_task(
                task_id=task_id,
                title=title,
                description=description,
                verify_command=verify_command,
                preferences=preferences,
                extra_instructions=extra_instructions,
                cwd=cwd,
                dry_run=False,
                shell_command=shell_command,
            )
            if res.ok or not self.fallback_name or self.fallback_name == self.primary_name:
                return res
            fail_reason = f"Primary backend '{self.primary_name}' exited {res.exit_code}: {res.stderr[:160]}"

        if self.fallback_name and self.fallback_name != self.primary_name:
            fb = self.get_adapter(self.fallback_name)
            fb_res = fb.run_task(
                task_id=task_id,
                title=title,
                description=description,
                verify_command=verify_command,
                preferences=preferences,
                extra_instructions=extra_instructions,
                cwd=cwd,
                dry_run=False,
                shell_command=shell_command,
            )
            fb_res.used_fallback = True
            fb_res.fallback_reason = fail_reason
            return fb_res

        return WorkerResult(
            ok=False,
            backend=self.primary_name,
            task_id=task_id,
            exit_code=127,
            stderr=fail_reason or f"Primary backend '{self.primary_name}' failed.",
        )
