#!/usr/bin/env python3
"""
Antigravity SessionStart hook for OpenBrain recall and session context injection.
Reads stdin JSON (cwd, workspacePaths), loads session-start-context.md,
optionally queries top 3 recent project mistakes/gotchas from OpenBrain (fail-open),
and outputs {"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]} with exit 0.
"""

import contextlib
import io
import json
import os
import sys


def find_harness_root() -> str:
    env_dir = os.getenv("SEIKOCLAW_DIR")
    if env_dir and os.path.exists(env_dir):
        return env_dir

    script_dir = os.path.dirname(os.path.abspath(__file__))
    candidate = os.path.abspath(os.path.join(script_dir, "..", ".."))
    if os.path.exists(os.path.join(candidate, "openbrain")):
        return candidate

    if os.path.exists(os.path.join(os.getcwd(), "openbrain")):
        return os.getcwd()

    return candidate


def read_stdin_json() -> dict:
    try:
        if sys.stdin.isatty():
            return {}
        raw = sys.stdin.read()
        if not raw or not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def resolve_project_name(payload: dict) -> str:
    workspace_paths = payload.get("workspacePaths")
    if isinstance(workspace_paths, list) and workspace_paths:
        first = workspace_paths[0]
        if isinstance(first, str) and first.strip():
            return os.path.basename(os.path.abspath(first.strip()))
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        return os.path.basename(os.path.abspath(cwd.strip()))
    return os.path.basename(os.getcwd())


def query_recent_mistakes(root: str, project_name: str, limit: int = 3) -> list[str]:
    try:
        if root not in sys.path:
            sys.path.insert(0, root)
        from openbrain.memory_engine import MemoryEngine

        db_path = os.getenv("OPENBRAIN_DB_PATH")
        with contextlib.redirect_stdout(io.StringIO()):
            engine = MemoryEngine(db_path=db_path) if db_path else MemoryEngine()
            mistakes = engine.get_mistakes(limit=limit, project_prefix=project_name)
            if not mistakes:
                mistakes = engine.get_mistakes(limit=limit)

        lines: list[str] = []
        for m in mistakes[:limit]:
            if isinstance(m, dict):
                ctx = (m.get("context") or "").strip()
                hyp = (m.get("hypothesis") or "").strip()
                err = (m.get("error_trace") or "").strip().splitlines()[0] if m.get("error_trace") else ""
                summary = ctx or err or "Recorded mistake"
                if hyp:
                    summary = f"{summary} -> {hyp}"
                lines.append(f"- {summary[:200]}")
        return lines
    except Exception:
        return []


def main() -> int:
    try:
        payload = read_stdin_json()
        hook_dir = os.path.dirname(os.path.abspath(__file__))
        parts: list[str] = []

        context_path = os.path.join(hook_dir, "session-start-context.md")
        if os.path.exists(context_path):
            try:
                with open(context_path, "r", encoding="utf-8", errors="replace") as f:
                    ctx_text = f.read().strip()
                if ctx_text:
                    parts.append(ctx_text)
            except Exception:
                pass

        root = find_harness_root()
        project_name = resolve_project_name(payload)
        mistakes = query_recent_mistakes(root, project_name, limit=3)
        if mistakes:
            parts.append("## Recent OpenBrain Mistakes / Gotchas\n" + "\n".join(mistakes))

        message = "\n\n".join(parts).strip() or "Session initialized."
        output = {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": message,
                    }
                }
            ]
        }
        print(json.dumps(output))
    except Exception:
        print(
            json.dumps(
                {
                    "injectSteps": [
                        {"systemMessage": {"systemMessage": "Session initialized."}}
                    ]
                }
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
