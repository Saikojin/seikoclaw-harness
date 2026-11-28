#!/usr/bin/env python3
"""Safe cross-platform credential and local-service probe for SeikoClaw Game Forge.

Checks optional cloud API environment variables (printing only SET or MISSING,
never printing key values) and optionally checks whether local asset services
(LLMWorkbench, Effigy MCP, Blender MCP) are reachable on localhost.

Usage:
    python scripts/probe_asset_credentials.py
    python scripts/probe_asset_credentials.py --check-local
    python scripts/probe_asset_credentials.py --check-local --json
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
from typing import Dict, Any

CLOUD_KEYS = (
    ("GEMINI_API_KEY", "Gemini API CLI (optional; native Gemini subscription works without it)"),
    ("GOOGLE_API_KEY", "Google API fallback alias for Gemini"),
    ("TRIPO_API_KEY", "Optional Tripo v3 cloud 3D/rigging connector"),
    ("ELEVENLABS_API_KEY", "Optional ElevenLabs cloud SFX/music/voice connector"),
)

LOCAL_SERVICES = (
    ("LLMWORKBENCH", "127.0.0.1", int(os.environ.get("LLMWORKBENCH_PORT", "8001")), "Local prompt expansion & local LLM"),
    ("EFFIGY_MCP", "127.0.0.1", int(os.environ.get("EFFIGY_PORT", "8000")), "Local GPU 3D/rigging/sprite foundry"),
    ("BLENDER_MCP", "127.0.0.1", int(os.environ.get("BLENDER_MCP_PORT", "9876")), "Live Blender MCP bridge"),
)


def probe_env_keys(environ: Dict[str, str] | None = None) -> Dict[str, str]:
    env = os.environ if environ is None else environ
    result: Dict[str, str] = {}
    for key, _ in CLOUD_KEYS:
        val = env.get(key, "")
        result[key] = "SET" if isinstance(val, str) and val.strip() else "MISSING"
    return result


def check_tcp_port(host: str, port: int, timeout: float = 0.35) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def probe_local_services(timeout: float = 0.35) -> Dict[str, Dict[str, Any]]:
    statuses: Dict[str, Dict[str, Any]] = {}
    for name, host, port, role in LOCAL_SERVICES:
        up = check_tcp_port(host, port, timeout=timeout)
        statuses[name] = {
            "status": "REACHABLE" if up else "OFFLINE",
            "host": host,
            "port": port,
            "role": role,
        }
    return statuses


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Safely probe optional cloud asset keys (SET|MISSING) and local asset services."
    )
    parser.add_argument(
        "--check-local",
        action="store_true",
        help="Also probe localhost TCP ports for LLMWorkbench, Effigy MCP, and Blender MCP.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    env_status = probe_env_keys()
    local_status = probe_local_services() if args.check_local else None

    if args.json:
        payload: Dict[str, Any] = {
            "mode": "local-first-gemini-default",
            "env": env_status,
        }
        if local_status is not None:
            payload["local_services"] = local_status
        print(json.dumps(payload, indent=2))
        return 0

    for key, _ in CLOUD_KEYS:
        print(f"{key}={env_status[key]}")
    if local_status is not None:
        for name, info in local_status.items():
            print(f"{name}={info['status']} ({info['host']}:{info['port']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
