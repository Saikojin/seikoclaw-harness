#!/usr/bin/env python3
"""
Portable hook runner for OpenBrain Conversation History Sync.
Compatible with Antigravity hooks.json (Stop), Claude Code hooks, and CLI invocation.
"""

import argparse
import contextlib
import io
import json
import os
import subprocess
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


def detect_payload_runtime(payload: dict) -> str:
    if any(
        k in payload
        for k in (
            "conversationId",
            "transcriptPath",
            "hookEventName",
            "fullyIdle",
            "terminationReason",
        )
    ):
        return "agy"
    if any(k in payload for k in ("session_id", "transcript_path", "hook_event_name")):
        return "claude"
    return "auto"


def spawn_detached_reflection(root: str, stats: dict) -> None:
    conv_id = str(stats.get("conversation_id") or "unknown")[:8]
    scratch_dir = os.path.join(root, ".scratch")
    os.makedirs(scratch_dir, exist_ok=True)
    traj_path = os.path.join(scratch_dir, f"reflect_{conv_id}.md")

    summary = stats.get("trajectory_summary") or "No trajectory summary."
    with open(traj_path, "w", encoding="utf-8") as f:
        f.write(str(summary))

    seikoclaw_py = os.path.join(root, "seikoclaw.py")
    if not os.path.exists(seikoclaw_py):
        return

    cmd = [
        sys.executable,
        seikoclaw_py,
        "reflect",
        "--trajectory",
        traj_path,
    ]
    skill = stats.get("reflection_skill")
    if skill:
        cmd.extend(["--skill", str(skill)])
    runtime = stats.get("runtime") or "auto"
    cmd.extend(["--runtime", str(runtime), "--cleanup"])

    popen_kwargs: dict = {
        "cwd": root,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        )
    else:
        popen_kwargs["start_new_session"] = True

    subprocess.Popen(cmd, **popen_kwargs)


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--verbose", action="store_true")
    args, _ = parser.parse_known_args()

    payload = read_stdin_json()
    payload_runtime = detect_payload_runtime(payload)

    # On AGY Stop: skip if not fullyIdle or if USER_CANCELED
    if payload_runtime == "agy":
        if payload.get("fullyIdle") is False or payload.get("terminationReason") == "USER_CANCELED":
            print("{}")
            return 0

    root = find_harness_root()
    if root not in sys.path:
        sys.path.insert(0, root)

    try:
        from openbrain.history_sync import ConversationHistorySyncer
        from openbrain.memory_engine import MemoryEngine

        transcript_path = payload.get("transcriptPath") or payload.get("transcript_path")
        conv_id = payload.get("conversationId") or payload.get("session_id")
        cwd = payload.get("cwd")
        db_path = os.getenv("OPENBRAIN_DB_PATH")

        with contextlib.redirect_stdout(io.StringIO()):
            mem_engine = MemoryEngine(db_path=db_path) if db_path else None
            syncer = ConversationHistorySyncer(memory_engine=mem_engine)
            if transcript_path and os.path.exists(transcript_path):
                stats = syncer.sync_transcript(
                    transcript_path=transcript_path,
                    conversation_id=conv_id,
                    runtime=payload_runtime if payload_runtime != "auto" else "auto",
                    cwd=cwd,
                )
            else:
                stats = syncer.sync(limit=5)

        if stats.get("should_reflect") and not os.getenv("SEIKOCLAW_DISABLE_AUTO_REFLECT"):
            try:
                spawn_detached_reflection(root, stats)
            except Exception:
                pass

        if args.verbose:
            result = {
                "status": "success",
                "memories_created": stats.get("memories_created", 0),
                "conversations_updated": stats.get("conversations_updated", 0),
                "latest_timestamp": stats.get("latest_timestamp"),
                "runtime": stats.get("runtime"),
            }
            print(json.dumps(result))
        else:
            print("{}")
    except Exception as e:
        if args.verbose:
            print(json.dumps({"status": "error", "message": str(e)}))
        else:
            print("{}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
