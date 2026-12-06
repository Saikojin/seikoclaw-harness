"""Tests for UI adherence rules and scripts/check_ui_adherence.py."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = (
    REPO_ROOT
    / ".agents"
    / "skills"
    / "seikoclaw-frontend-taste"
    / "references"
    / "adherence.rules.json"
)
SCANNER_PATH = REPO_ROOT / "scripts" / "check_ui_adherence.py"

EXPECTED_RULE_IDS = {
    "no-100vh",
    "no-transition-all",
    "no-layout-reflow-transition",
    "no-scale-zero-entrance",
    "no-pure-black-surface",
    "no-banned-ui-packages",
}


def run_scanner(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCANNER_PATH), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_rules_json_schema_and_regexes() -> None:
    assert RULES_PATH.is_file()
    data = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    rules = data.get("rules", [])
    assert {r["id"] for r in rules} == EXPECTED_RULE_IDS

    for rule in rules:
        assert rule["severity"] in {"error", "warning"}
        assert isinstance(rule["appliesTo"], list) and len(rule["appliesTo"]) > 0
        assert isinstance(rule["message"], str) and rule["message"]
        assert isinstance(rule["fixHint"], str) and rule["fixHint"]
        re.compile(rule["pattern"])


@pytest.mark.parametrize(
    ("rule_id", "filename", "bad_content", "good_content"),
    [
        (
            "no-100vh",
            "page.tsx",
            '<div className="min-h-screen h-screen" style={{ height: "100vh" }} />',
            '<div className="min-h-dvh h-dvh" style={{ height: "100dvh" }} />',
        ),
        (
            "no-transition-all",
            "card.css",
            ".card { transition: all 200ms ease-out; }",
            ".card { transition: transform 200ms ease-out, opacity 150ms ease-out; }",
        ),
        (
            "no-transition-all",
            "button.tsx",
            '<button className="transition-all duration-150" />',
            '<button className="transition-transform duration-150" />',
        ),
        (
            "no-layout-reflow-transition",
            "panel.css",
            ".panel { transition: width 200ms ease-out, height 200ms ease-out; }",
            ".panel { transition: transform 200ms ease-out, opacity 150ms ease-out; }",
        ),
        (
            "no-scale-zero-entrance",
            "modal.css",
            ".modal-enter { transform: scale(0); opacity: 0; }",
            ".modal-enter { transform: scale(0.95); opacity: 0; }",
        ),
        (
            "no-pure-black-surface",
            "surface.css",
            "body { background-color: #000000; }",
            "body { background-color: #09090b; }",
        ),
        (
            "no-banned-ui-packages",
            "app.tsx",
            "import { toast } from 'react-toastify';\nimport moment from 'moment';",
            "import { toast } from 'sonner';\nimport { format } from 'date-fns';",
        ),
    ],
)
def test_rule_positive_and_negative_fixtures(
    tmp_path: Path,
    rule_id: str,
    filename: str,
    bad_content: str,
    good_content: str,
) -> None:
    bad_file = tmp_path / "bad" / filename
    bad_file.parent.mkdir(parents=True, exist_ok=True)
    bad_file.write_text(bad_content, encoding="utf-8")

    bad_res = run_scanner(str(bad_file), "--json")
    bad_data = json.loads(bad_res.stdout)
    assert any(v["ruleId"] == rule_id for v in bad_data["violations"])

    good_file = tmp_path / "good" / filename
    good_file.parent.mkdir(parents=True, exist_ok=True)
    good_file.write_text(good_content, encoding="utf-8")

    good_res = run_scanner(str(good_file), "--json")
    assert good_res.returncode == 0
    good_data = json.loads(good_res.stdout)
    assert not any(v["ruleId"] == rule_id for v in good_data["violations"])


def test_directory_traversal_ignores_excluded_dirs(tmp_path: Path) -> None:
    for ignored in ("node_modules", ".git", "dist", "build", ".venv"):
        ignored_file = tmp_path / ignored / "bad.css"
        ignored_file.parent.mkdir(parents=True, exist_ok=True)
        ignored_file.write_text(".x { height: 100vh; }", encoding="utf-8")

    clean_file = tmp_path / "src" / "clean.css"
    clean_file.parent.mkdir(parents=True, exist_ok=True)
    clean_file.write_text(".x { height: 100dvh; }", encoding="utf-8")

    res = run_scanner(str(tmp_path), "--json")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["summary"]["total"] == 0


def test_cli_exit_codes_and_strict_mode(tmp_path: Path) -> None:
    warn_file = tmp_path / "warn.css"
    warn_file.write_text("body { background: #000; }", encoding="utf-8")

    res_default = run_scanner(str(warn_file))
    assert res_default.returncode == 0

    res_strict = run_scanner(str(warn_file), "--strict")
    assert res_strict.returncode == 1

    err_file = tmp_path / "err.css"
    err_file.write_text(".hero { height: 100vh; }", encoding="utf-8")

    res_err = run_scanner(str(err_file))
    assert res_err.returncode == 1
