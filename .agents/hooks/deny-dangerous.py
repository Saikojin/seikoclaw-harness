#!/usr/bin/env python3
"""
Cross-platform Antigravity/Claude PreToolUse guard hook.
Reads JSON from stdin, checks command against dangerous-patterns.txt,
outputs {"decision": "deny", "reason": "..."} or {"decision": "allow"}, and ALWAYS exits 0.
"""

import json
import os
import re
import sys


def extract_command(raw: str) -> str:
    if not raw or not raw.strip():
        return ""
    stripped = raw.strip()
    if not stripped.startswith("{"):
        return stripped
    try:
        data = json.loads(stripped)
    except Exception:
        return stripped
    if not isinstance(data, dict):
        return ""

    # AGY PreToolUse payload: toolCall.args.CommandLine / toolCall.args.command
    tool_call = data.get("toolCall")
    if isinstance(tool_call, dict):
        args = tool_call.get("args")
        if isinstance(args, dict):
            cmd = args.get("CommandLine") or args.get("command")
            if isinstance(cmd, str) and cmd.strip():
                return cmd

    # Claude Code PreToolUse payload: tool_input.command
    tool_input = data.get("tool_input")
    if isinstance(tool_input, dict):
        cmd = tool_input.get("command")
        if isinstance(cmd, str) and cmd.strip():
            return cmd

    # Flat fallback
    cmd = data.get("command")
    if isinstance(cmd, str) and cmd.strip():
        return cmd

    return ""


def main() -> int:
    command = ""
    try:
        raw = ""
        if not sys.stdin.isatty():
            raw = sys.stdin.read()

        command = extract_command(raw)
        if not command:
            print('{"decision": "allow"}')
            return 0

        patterns_file = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "dangerous-patterns.txt"
        )
        if not os.path.exists(patterns_file):
            print(
                json.dumps(
                    {
                        "decision": "deny",
                        "reason": f"Guard fail-closed: patterns file missing ({patterns_file})",
                    }
                )
            )
            return 0

        with open(patterns_file, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                pattern = line.strip()
                if not pattern or pattern.startswith("#"):
                    continue
                py_pattern = pattern.replace("[:space:]", r"\s")
                try:
                    if re.search(py_pattern, command):
                        print(
                            json.dumps(
                                {
                                    "decision": "deny",
                                    "reason": f"Blocked dangerous pattern: {pattern}",
                                }
                            )
                        )
                        return 0
                except re.error:
                    if pattern in command:
                        print(
                            json.dumps(
                                {
                                    "decision": "deny",
                                    "reason": f"Blocked dangerous pattern: {pattern}",
                                }
                            )
                        )
                        return 0

        print('{"decision": "allow"}')
    except Exception as exc:
        if command:
            print(
                json.dumps(
                    {
                        "decision": "deny",
                        "reason": f"Guard fail-closed: {exc}",
                    }
                )
            )
        else:
            print('{"decision": "allow"}')
    return 0


if __name__ == "__main__":
    sys.exit(main())
