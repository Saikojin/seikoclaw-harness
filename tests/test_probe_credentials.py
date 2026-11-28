"""Unit tests for scripts/probe_asset_credentials.py (secret non-leakage & status probing)."""

import json
import socket
import subprocess
import sys
from pathlib import Path

from scripts import probe_asset_credentials as probe

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "probe_asset_credentials.py"


def test_probe_env_keys_never_leaks_values():
    secret = "super-secret-token-xyz-999"
    res = probe.probe_env_keys({
        "GEMINI_API_KEY": secret,
        "TRIPO_API_KEY": "   ",
    })
    assert res["GEMINI_API_KEY"] == "SET"
    assert res["TRIPO_API_KEY"] == "MISSING"
    assert res["ELEVENLABS_API_KEY"] == "MISSING"
    assert secret not in json.dumps(res)


def test_cli_json_output_and_no_secret_leak():
    secret = "do-not-print-me-12345"
    env = {"GEMINI_API_KEY": secret, "SYSTEMROOT": r"C:\Windows", "PATH": ""}
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "--json"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert secret not in proc.stdout
    assert secret not in proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["mode"] == "local-first-gemini-default"
    assert payload["env"]["GEMINI_API_KEY"] == "SET"
    assert payload["env"]["TRIPO_API_KEY"] == "MISSING"


def test_check_tcp_port_detects_listening_socket():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        assert probe.check_tcp_port("127.0.0.1", port, timeout=0.5) is True
    assert probe.check_tcp_port("127.0.0.1", port, timeout=0.2) is False
