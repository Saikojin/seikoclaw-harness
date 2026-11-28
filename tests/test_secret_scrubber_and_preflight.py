"""
Tests for openbrain.secret_scrubber, OpenBrain boundary scrubbing, and scripts/preflight_health.py.
Every synthetic secret is assembled dynamically at runtime so no secret-looking literal is committed.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from openbrain.memory_engine import MemoryEngine
from openbrain.secret_scrubber import (
    contains_secret,
    is_protected_value,
    is_ulid,
    mask_secrets,
    scan_text_for_secrets,
)
from scripts.preflight_health import run_preflight


def _synth_stripe_live() -> str:
    return "_".join(["sk", "live", "9xK2mP7qR4vW8nZ3cB6yT1aD"])


def _synth_aws_key() -> str:
    return "AKIA" + "IOSFODNN7EXAMPLE".replace("EXAMPLE", "9K2M7Q4")


def _synth_openai_key() -> str:
    return "sk-proj-" + "aB3dE5fG7hI9jK1lM3nO5pQ7rS9tU1vW3xY5zA7bC9dE1"


def _synth_gh_token() -> str:
    return "ghp_" + "9xK2mP7qR4vW8nZ3cB6yT1aD5fG8hJ0kL2mN"


def test_mask_secrets_catches_known_formats_and_is_idempotent():
    s1 = _synth_stripe_live()
    s2 = _synth_aws_key()
    s3 = _synth_openai_key()
    s4 = _synth_gh_token()
    db_url = "postgresql://admin:" + "Str0ngP@ss9xK2mP" + "@prod-db.internal:5432/app"

    raw = f"stripe={s1} aws={s2} openai={s3} gh={s4} db={db_url}"
    masked = mask_secrets(raw)

    for secret in (s1, s2, s3, s4, "Str0ngP@ss9xK2mP"):
        assert secret not in masked
    assert masked.count("«hidden»") >= 5
    # Idempotency
    assert mask_secrets(masked) == masked
    assert contains_secret(raw) is True
    assert contains_secret(masked) is False


def test_false_positive_exclusions():
    # ULID under a generic token name
    ulid = "01J9ZK2M7Q4VW8NZ3CB6YT1AD5"
    assert is_ulid(ulid) is True

    # Password hashes & encrypted ciphertexts
    bcrypt_hash = "$2b$12$" + "R9h/cIPz0gi.URNNX3kh2OPST9/PgBkqquzi.Ss7KIUgO2t0jWMUW"
    dotenvx_enc = "encrypted:" + "BHK4f82j9aK2mP7qR4vW8nZ3cB6yT1aD5fG8hJ0kL"
    sops_enc = "ENC[AES256_GCM,data:abc123def456ghi789]"
    assert is_protected_value(bcrypt_hash) is True
    assert is_protected_value(dotenvx_enc) is True
    assert is_protected_value(sops_enc) is True

    safe_text = "\n".join([
        f'passwordHash = "{bcrypt_hash}"',
        f'API_KEY="{dotenvx_enc}"',
        f'DB_PASS="{sops_enc}"',
        'API_KEY="$MY_API_KEY"',
        'DB_PASSWORD="${DB_PASSWORD}"',
        'password = "your-password-here"',
        'api_key = "troque-esta-chave-aqui"',
        'autoComplete = "new-password"',
        'confirm_password = "resources/js/pages/auth/confirm-password.tsx"',
        f'routeToken = "{ulid}"',
        'stripeKey = "pk_live_' + '9xK2mP7qR4vW8nZ3cB6yT1aD"',
        'DATABASE_URL="postgresql://postgres:localdevpass123@localhost:5432/dev"',
    ])

    assert scan_text_for_secrets(safe_text) == []
    assert mask_secrets(safe_text) == safe_text


def test_openbrain_memory_engine_scrubs_secrets_at_persistence_boundary(tmp_path):
    db_path = str(tmp_path / "openbrain_test.db")
    chroma_path = str(tmp_path / "chroma_test")
    mem = MemoryEngine(db_path=db_path, chroma_path=chroma_path)

    live_key = _synth_stripe_live()
    mem_id = mem.save_memory(f"Debug note: observed live key {live_key} during trace", tier="Longterm", source="test")
    trail_id = mem.record_decision_trail(
        decision_summary=f"Rotated leaked key {live_key}",
        rationale="Prevent credential leakage into memory",
        task_id="sc-sec-1",
    )

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT content FROM memories WHERE id = ?", (mem_id,))
    saved_mem = cur.fetchone()[0]
    cur.execute("SELECT decision_summary FROM decision_trails WHERE id = ?", (trail_id,))
    saved_trail = cur.fetchone()[0]
    conn.close()

    assert live_key not in saved_mem
    assert "«hidden»" in saved_mem
    assert live_key not in saved_trail
    assert "«hidden»" in saved_trail


def test_preflight_health_detects_all_classes_and_reports_gaps(tmp_path):
    # 1. Committed .env with synthetic live key
    key = _synth_stripe_live()
    (tmp_path / ".env").write_text(f"STRIPE_SECRET_KEY={key}\nNEXT_PUBLIC_OPENAI_API_KEY=placeholder\n", encoding="utf-8")

    # 2. Supabase SQL missing RLS + open policy
    supa = tmp_path / "supabase" / "migrations"
    supa.mkdir(parents=True)
    (supa / "001_init.sql").write_text(
        "CREATE TABLE public.orders (id uuid primary key);\n"
        "CREATE TABLE public.profiles (id uuid primary key);\n"
        "ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;\n"
        "CREATE POLICY open_write ON public.profiles FOR UPDATE USING (true);\n",
        encoding="utf-8",
    )

    # 3. Open Firebase rules
    (tmp_path / "firestore.rules").write_text(
        "rules_version = '2';\nservice cloud.firestore {\n  match /databases/{database}/documents {\n    match /{document=**} { allow read, write: if true; }\n  }\n}\n",
        encoding="utf-8",
    )

    # 4. Unverified Stripe webhook + wildcard CORS with credentials + server with 0 routes (loud gap)
    src = tmp_path / "src"
    src.mkdir()
    (src / "server.js").write_text(
        "import express from 'express';\n"
        "const app = express();\n"
        "const corsOpts = { origin: '*', credentials: true };\n"
        "function handleHook(event) { if (event.type === 'checkout.session.completed') return true; }\n",
        encoding="utf-8",
    )

    # 5. Oversized file (>1,000 LOC)
    (src / "giant.py").write_text("x = 1\n" * 1050, encoding="utf-8")

    res = run_preflight(tmp_path)
    assert res["schema"] == "seikoclaw/preflight-health@1"
    kinds = {i["kind"] for i in res["issues"]}
    assert "committed_env" in kinds
    assert "secret_in_code" in kinds
    assert "client_exposed_secret_var" in kinds
    assert "supabase_rls_missing" in kinds
    assert "supabase_open_policy" in kinds
    assert "firebase_open_rules" in kinds
    assert "stripe_unverified_webhook" in kinds
    assert "cors_wildcard_credentials" in kinds
    assert "oversized_file" in kinds

    # Raw secret must NEVER appear anywhere in JSON output
    dumped = json.dumps(res)
    assert key not in dumped

    # Loud gap alert: server runtime detected but 0 standard routes matched
    routes_entry = next(c for c in res["checked"] if c["check"] == "routes")
    assert routes_entry["loud"] is True

    # CLI --json + --fail-on-high returns exit code 1
    proc = subprocess.run(
        [sys.executable, str(Path("scripts/preflight_health.py").resolve()), str(tmp_path), "--json", "--fail-on-high"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    parsed = json.loads(proc.stdout)
    assert parsed["summary"]["high"] >= 5
