"""
Zero-dependency secret detection and output scrubbing for SeikoClaw OpenBrain.

Adapted from Hayden Smith's Floorplan (`scripts/lib/health.mjs`, MIT License).
Precision beats recall: password hashes, encrypted values (dotenvx, sops,
Ansible Vault, KMS, HashiCorp Vault, age, PGP, Fernet), ULIDs, variable
references, browser autofill tokens, and multilingual placeholders are excluded.

Public API:
    mask_secrets(text, replacement="«hidden»") -> str
    scan_text_for_secrets(text, file_path="") -> list[dict]
    contains_secret(text) -> bool
"""

from __future__ import annotations

import base64
import json
import math
import re
import time
from typing import Any, Dict, List, Optional, Tuple


_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

_TEST_FILE_RE = re.compile(
    r"(^|/)(tests?|__tests__|__mocks__|spec|specs|e2e|fixtures?|testdata|mocks?)/"
    r"|\.(test|spec|stories)\.[a-z]+$"
    r"|(^|/)test_[^/]*\.py$"
    r"|_test\.(py|go)$"
    r"|(^|/)conftest\.py$",
    re.IGNORECASE,
)

_EXAMPLE_FILE_RE = re.compile(
    r"(^|/)(examples?|samples?|docs?|demo)/"
    r"|\.(example|sample|template|dist|tmpl)(\.|$)"
    r"|(^|/)[^/]*example[^/]*$",
    re.IGNORECASE,
)

_PLACEHOLDER_WORDS = (
    "generate"
    "|sua|seu|aqui|aquí|troque|trocar|altere|alterar|mude|mudar|substitua|substituir"
    "|defina|definir|coloque|insira|gere|gerar|exemplo"
    "|tu|cambia|cambiar|cambiame|cámbiame|reemplaza|reemplazar|genera|generar|ejemplo"
    "|votre|ici|changez|changer|remplacez|remplacer|modifiez|générez|generez|exemple"
    "|dein|deine|hier|ändern|aendern|ersetzen|beispiel"
)

_PLACEHOLDER_RE = re.compile(
    r"your|xxxx|example|changeme|change[-_]?me|placeholder|replace|dummy|fake|sample"
    r"|redacted|insert|<[^>]*>|\$\{|\{\{|%\(|\*\*\*|0{8,}|1234567|abcdef|_here\b|-here\b"
    rf"|(?<![A-Za-z0-9_])(?:{_PLACEHOLDER_WORDS})(?![A-Za-z0-9_])",
    re.IGNORECASE,
)

_HASHED_VALUE_RE = re.compile(
    r"^\$(2[abxy]?|argon2(id|i|d)|scrypt|pbkdf2[\w-]*|[156]|y|7|sha\d*|md5)\$"
    r"|^(pbkdf2_sha\d+|bcrypt(_sha256)?|argon2|scrypt|sha1|md5)\$"
    r"|^\{(S?SHA\d*|SMD5|CRYPT|PBKDF2[\w-]*)\}",
    re.IGNORECASE,
)

_HASHED_NAME_RE = re.compile(
    r"(^|_)(hash|hashed|hashes|digest|bcrypt|argon2?|scrypt|pbkdf2)"
    r"(_(?!.*(secret|key|salt|pepper|token))|$)",
    re.IGNORECASE,
)

_ENCRYPTED_VALUE_RE = re.compile(
    r"^encrypted:[A-Za-z0-9+/=_-]{20,}"
    r"|^ENC\[[A-Z0-9_]+,data:"
    r"|^\$ANSIBLE_VAULT;"
    r"|^!vault\b"
    r"|^AQICAH[A-Za-z0-9+/=]{40,}$"
    r"|^vault:v\d+:"
    r"|^-----BEGIN (AGE ENCRYPTED FILE|PGP MESSAGE)-----"
    r"|^U2FsdGVkX1[A-Za-z0-9+/=]{10,}"
    r"|^gAAAAA[A-Za-z0-9_=-]{40,}"
)

_VAR_PART = (
    r"(?:\$[A-Za-z_]\w*|\$\{[A-Za-z_][\w.:-]*\}|\$\([A-Za-z_][\w.]*\)"
    r"|#\{[A-Za-z_][\w.]*\}|%[A-Za-z_]\w*%|\$env:[A-Za-z_]\w*)"
)
_VARIABLE_VALUE_RE = re.compile(
    rf"^{_VAR_PART}(?:[:@/._-]{{1,3}}{_VAR_PART})*$",
    re.IGNORECASE,
)

_AUTOFILL_VALUE_RE = re.compile(
    r"^(new-password|current-password|one-time-code)$", re.IGNORECASE
)

_FILE_PATH_VALUE_RE = re.compile(
    r"^[\w@.-]+(?:/[\w@.-]+)+\.(?:[cm]?[jt]sx?|vue|svelte|astro|php|py|rb|go|rs|"
    r"java|kts?|swift|dart|html?|css|scss|less|md|txt|json|ya?ml|png|jpe?g|gif|svg|webp|ico)$",
    re.IGNORECASE,
)

_SECRET_NAME_RE = re.compile(
    r"(?:^|[_.-])(api_?key|apikey|secret(?:_?key)?|client_?secret|app_?secret|"
    r"token|access_?token|refresh_?token|auth_?token|authtoken|bearer_?token|"
    r"passw(?:or)?d|passwd|pwd|private_?key|secret_?access_?key|signing_?(?:key|secret)|"
    r"signature_?key|webhook_?secret|encryption_?key|auth(?:orization)?_?key|"
    r"master_?key|credentials?)$",
    re.IGNORECASE,
)

_PUBLIC_NAME_RE = re.compile(
    r"(^|_)(public|publishable|anon|site_?key|example|sample|test|dummy|fake|mock|"
    r"placeholder|default|field|label|header|name|type|url|uri|endpoint|path|file|"
    r"env|var|prefix|length|len|min|max|regex|pattern|format|expires?|ttl)(_|$)"
    r"|^(next_public|vite|react_app|expo_public|nuxt_public|gatsby)_",
    re.IGNORECASE,
)

_PUBLISHABLE_VALUE_RE = re.compile(
    r"^(?:pk_(?:live|test)_[0-9A-Za-z]{16,}|sb_publishable_[0-9A-Za-z_-]{16,})$"
)

_ENV_LOOKUP_RE = re.compile(
    r"Environment\.GetEnvironmentVariable|GetConnectionString\(|Configuration\["
    r"|os\.environ|os\.getenv|getenv\(|process\.env|import\.meta\.env|ENV\["
    r"|ENV\.fetch|System\.getenv|Deno\.env|secrets\.|config\(\s*['\"]|env\(\s*['\"]|\$\{\{"
)

_LOCAL_HOST_RE = re.compile(
    r"^(localhost|127\.0\.0\.1|0\.0\.0\.0|db|postgres|mysql|redis|mongo|database|"
    r"host\.docker\.internal|\(localdb\)|\(local\)|\.)$",
    re.IGNORECASE,
)

_NOT_SITE_TOKEN_RE = re.compile(
    r"(access|auth|refresh|bearer|secret|api|session|csrf|jwt|oauth|reset|verify|invite)_?token",
    re.IGNORECASE,
)

# Well-known secret key formats (bounded lookbehinds to avoid ReDoS on repeated prefixes)
_KEY_BOUNDARY = r"(?<![A-Za-z0-9_\-.])"
KNOWN_FORMATS: List[Dict[str, Any]] = [
    {"re": re.compile(_KEY_BOUNDARY + r"AKIA[0-9A-Z]{16}\b"), "kind": "AWS access key", "svc": "AWS", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"(?:sk|rk)_live_[0-9a-zA-Z]{20,}"), "kind": "Stripe live secret key", "svc": "Stripe", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"(?:sk|rk)_test_[0-9a-zA-Z]{20,}"), "kind": "Stripe test key", "svc": "Stripe", "sev": "medium", "live": False},
    {"re": re.compile(_KEY_BOUNDARY + r"whsec_[A-Za-z0-9]{24,}"), "kind": "Stripe webhook signing secret", "svc": "Stripe", "sev": "high", "live": False},
    {"re": re.compile(_KEY_BOUNDARY + r"gh[pousr]_[A-Za-z0-9]{36,}\b"), "kind": "GitHub access token", "svc": "GitHub", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"github_pat_[A-Za-z0-9_]{50,}"), "kind": "GitHub fine-grained token", "svc": "GitHub", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"glpat-[A-Za-z0-9_-]{20,}"), "kind": "GitLab access token", "svc": "GitLab", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"xox[abposr]-[A-Za-z0-9-]{10,}"), "kind": "Slack token", "svc": "Slack", "sev": "high", "live": True},
    {"re": re.compile(r"https://hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]{20,}"), "kind": "Slack webhook URL", "svc": "Slack", "sev": "medium", "live": False},
    {"re": re.compile(_KEY_BOUNDARY + r"AIza[0-9A-Za-z_\-]{35}\b"), "kind": "Google API key", "svc": "Google Cloud", "sev": "medium", "live": False, "skip_if": re.compile(r"firebase|authDomain|messagingSenderId", re.IGNORECASE)},
    {"re": re.compile(_KEY_BOUNDARY + r"GOCSPX-[A-Za-z0-9_\-]{20,}"), "kind": "Google OAuth client secret", "svc": "Google Cloud", "sev": "high", "live": False},
    {"re": re.compile(_KEY_BOUNDARY + r"sk-ant-[a-z]+\d*-[A-Za-z0-9_\-]{40,}"), "kind": "Anthropic API key", "svc": "Anthropic", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"sk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_\-]{16,}T3BlbkFJ[A-Za-z0-9_\-]{16,}"), "kind": "OpenAI API key", "svc": "OpenAI", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"sk-(?:proj|svcacct|admin)-[A-Za-z0-9_\-]{40,}"), "kind": "OpenAI API key", "svc": "OpenAI", "sev": "high", "live": True},
    {"re": re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY(?: BLOCK)?-----"), "kind": "Private key block", "svc": None, "sev": "high", "live": True, "pem": True},
    {"re": re.compile(_KEY_BOUNDARY + r"SG\.[A-Za-z0-9_\-]{22}\.[A-Za-z0-9_\-]{43}\b"), "kind": "SendGrid API key", "svc": "SendGrid", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"sq0csp-[0-9A-Za-z_\-]{40,}"), "kind": "Square app secret", "svc": "Square", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"sq0atp-[0-9A-Za-z_\-]{20,}"), "kind": "Square access token", "svc": "Square", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"shp(?:at|ss|ca|pa)_[a-fA-F0-9]{32}\b"), "kind": "Shopify access token", "svc": "Shopify", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"hf_[A-Za-z0-9]{30,}\b"), "kind": "Hugging Face token", "svc": "Hugging Face", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"npm_[A-Za-z0-9]{36}\b"), "kind": "npm publishing token", "svc": "npm", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"sbp_[a-f0-9]{40}\b"), "kind": "Supabase account token", "svc": "Supabase", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"sb_secret_[A-Za-z0-9_\-]{20,}"), "kind": "Supabase secret key", "svc": "Supabase", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"\d{8,10}:AA[0-9A-Za-z_\-]{33}\b"), "kind": "Telegram bot token", "svc": "Telegram", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"dop_v1_[a-f0-9]{64}\b"), "kind": "DigitalOcean token", "svc": "DigitalOcean", "sev": "high", "live": True},
    {"re": re.compile(_KEY_BOUNDARY + r"pat[A-Za-z0-9]{14}\.[a-f0-9]{64}\b"), "kind": "Airtable token", "svc": "Airtable", "sev": "high", "live": True},
]

_JWT_RE = re.compile(
    _KEY_BOUNDARY + r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{20,}"
)

_DB_URL_RE = re.compile(
    r"\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|rediss?|amqps?)(?:\+\w+)?://"
    r"([^:\s/'\"@]{1,200}):([^\s'\"]{1,200})@([A-Za-z0-9._-]+)"
)

_ADO_CONN_RE = re.compile(
    r"\b(?:Server|Host|Data Source|Address|Addr)\s*=([^\"'\n;]{1,200});"
    r"(?:[^\"'\n;]{0,200};){0,10}?[ \t]*(?:Password|Pwd)\s*=\s*([^;\"'\n]{1,200})",
    re.IGNORECASE,
)

# Quoted assignments or ENV lines: `KEY = "value"`, `"apiKey": "value"`, `API_KEY=value`
_ASSIGN_QUOTED_RE = re.compile(
    r"""(?P<prefix>['"]?(?P<name>[A-Za-z_][A-Za-z0-9_.\-]{1,64})['"]?\s*(?::|=|=>)\s*['"])(?P<val>[^'"\n]{8,240})(['"])"""
)
_ENV_LINE_RE = re.compile(
    r"""^(?P<prefix>\s*(?:export\s+)?(?P<name>[A-Z][A-Z0-9_]{2,64})\s*=\s*)(?P<val>[^\s#'"`]{8,240})""",
    re.MULTILINE,
)


def shannon_entropy(s: str) -> float:
    """Shannon entropy in bits per character."""
    if not s:
        return 0.0
    counts: Dict[str, int] = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _to_snake(name: str) -> str:
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()


def is_ulid(val: str) -> bool:
    """Detect 26-char Crockford Base32 ULIDs whose timestamp decodes to 2016..now+5y."""
    if not re.match(r"^[0-7][0-9A-HJKMNP-TV-Z]{25}$", val, re.IGNORECASE):
        return False
    ms = 0
    for ch in val[:10].upper():
        idx = _CROCKFORD.find(ch)
        if idx < 0:
            return False
        ms = ms * 32 + idx
    min_ms = 1451606400000  # 2016-01-01T00:00:00Z
    max_ms = int((time.time() + 5 * 365 * 86400) * 1000)
    return min_ms <= ms <= max_ms


def is_protected_value(val: str, name: str = "") -> bool:
    """Return True if val is already hashed or encrypted (safe to store/commit)."""
    if _ENCRYPTED_VALUE_RE.match(val) or _HASHED_VALUE_RE.match(val):
        return True
    if name and _HASHED_NAME_RE.search(_to_snake(name)):
        return True
    return False


def _is_public_jwt(token: str) -> bool:
    """Return True if a JWT payload clearly identifies a public/anon key (e.g. Supabase anon)."""
    parts = token.split(".")
    if len(parts) != 3:
        return False
    try:
        payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8", errors="ignore"))
        if isinstance(payload, dict):
            role = str(payload.get("role", "")).lower()
            if role in ("anon", "public"):
                return True
    except Exception:
        pass
    return False


def value_looks_real(val: str, name: str = "") -> bool:
    """High-precision filter distinguishing real secrets from placeholders/hashes/refs."""
    if not val or len(val) < 8:
        return False
    if re.search(r"\s", val) or _PLACEHOLDER_RE.search(val):
        return False
    if is_protected_value(val, name):
        return False
    if _PUBLISHABLE_VALUE_RE.match(val):
        return False
    if _VARIABLE_VALUE_RE.match(val) or _FILE_PATH_VALUE_RE.match(val) or _AUTOFILL_VALUE_RE.match(val):
        return False
    if name and re.search(r"token$", name, re.IGNORECASE) and not _NOT_SITE_TOKEN_RE.search(name) and is_ulid(val):
        return False
    if re.match(
        r"^(none|null|nil|undefined|true|false|string|number|text|required|optional|"
        r"bearer|basic|secret|token|password|test|dev|development|local|admin)$",
        val,
        re.IGNORECASE,
    ):
        return False
    if re.match(r"^[A-Z][A-Z0-9_]+$", val):  # Env var name, not value
        return False
    if re.match(r"^env\([A-Za-z_]\w*\)$", val):
        return False
    if re.match(r"^[a-z_]+(\.[a-z_]+)+$", val, re.IGNORECASE):
        return False
    if re.match(r"^(\.{0,2}/|~/|https?://|[a-z]:\\)", val, re.IGNORECASE):
        return False
    if re.search(r"\.(json|pem|key|txt|ya?ml|env|crt|p12)$", val, re.IGNORECASE):
        return False
    if re.match(r"^x-[\w-]+$|^(application|text)/", val, re.IGNORECASE):
        return False

    # Entropy / complexity floor
    is_pwd = bool(re.search(r"pass|pwd", name, re.IGNORECASE))
    ent = shannon_entropy(val)
    if is_pwd:
        return len(val) >= 8 and ent >= 2.6
    return len(val) >= 12 and ent >= 3.2


def _masked_hint(val: str, *, is_password: bool = False) -> str:
    if is_password or len(val) < 12:
        return f"{len(val)} characters"
    return f'starts "{val[:4]}…", {len(val)} characters'


def _line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _kind_from_name(name: str) -> str:
    n = _to_snake(name)
    if re.search(r"pass|pwd", n):
        return "hardcoded password"
    if re.search(r"private_?key", n):
        return "private key"
    if re.search(r"token", n):
        return "access token"
    if re.search(r"api_?key|apikey", n):
        return "API key"
    if re.search(r"credential", n):
        return "credentials"
    return "secret key"


def scan_text_for_secrets(text: str, *, file_path: str = "") -> List[Dict[str, Any]]:
    """
    Scan text for real secrets. Returns structured findings with masked hints only.
    Raw secret values are NEVER included in the returned dicts.
    """
    if not text:
        return []

    norm_path = file_path.replace("\\", "/")
    is_test_or_example = bool(norm_path and (_TEST_FILE_RE.search(norm_path) or _EXAMPLE_FILE_RE.search(norm_path)))
    findings: List[Dict[str, Any]] = []
    seen_spans: List[Tuple[int, int]] = []

    def _overlaps(start: int, end: int) -> bool:
        return any(s <= start < e or s < end <= e for s, e in seen_spans)

    # 1. Well-known formats
    for spec in KNOWN_FORMATS:
        skip_re = spec.get("skip_if")
        if skip_re and skip_re.search(text):
            continue
        if is_test_or_example and not spec.get("live", False):
            continue
        for m in spec["re"].finditer(text):
            val = m.group(0)
            if spec.get("pem"):
                # Skip encrypted PEM blocks
                window = text[m.start():m.start() + 220]
                if "ENCRYPTED" in window:
                    continue
            elif _PLACEHOLDER_RE.search(val):
                continue
            if _overlaps(m.start(), m.end()):
                continue
            seen_spans.append((m.start(), m.end()))
            findings.append({
                "line": _line_number(text, m.start()),
                "severity": spec["sev"],
                "kind": spec["kind"],
                "service": spec["svc"],
                "hint": "PEM block" if spec.get("pem") else _masked_hint(val),
            })

    # 2. Database URLs with embedded credentials
    for m in _DB_URL_RE.finditer(text):
        pwd, host = m.group(2), m.group(3)
        if _LOCAL_HOST_RE.match(host) or not value_looks_real(pwd, "password"):
            continue
        if _overlaps(m.start(2), m.end(2)):
            continue
        seen_spans.append((m.start(2), m.end(2)))
        findings.append({
            "line": _line_number(text, m.start()),
            "severity": "high",
            "kind": "database URL password",
            "service": "Database",
            "hint": _masked_hint(pwd, is_password=True),
        })

    # 3. .NET / ADO connection strings
    for m in _ADO_CONN_RE.finditer(text):
        host, pwd = m.group(1).strip(), m.group(2).strip()
        if _LOCAL_HOST_RE.match(host) or not value_looks_real(pwd, "password"):
            continue
        if _overlaps(m.start(2), m.end(2)):
            continue
        seen_spans.append((m.start(2), m.end(2)))
        findings.append({
            "line": _line_number(text, m.start()),
            "severity": "high",
            "kind": "connection string password",
            "service": "Database",
            "hint": _masked_hint(pwd, is_password=True),
        })

    # 4. Signed JWTs (excluding public/anon tokens and test files)
    if not is_test_or_example:
        for m in _JWT_RE.finditer(text):
            val = m.group(0)
            if _is_public_jwt(val) or _overlaps(m.start(), m.end()):
                continue
            seen_spans.append((m.start(), m.end()))
            findings.append({
                "line": _line_number(text, m.start()),
                "severity": "medium",
                "kind": "hardcoded JWT token",
                "service": None,
                "hint": _masked_hint(val),
            })

    # 5. Secret-named assignments & ENV lines
    if not is_test_or_example:
        for regex in (_ASSIGN_QUOTED_RE, _ENV_LINE_RE):
            for m in regex.finditer(text):
                name = m.group("name")
                val = m.group("val")
                line_start = text.rfind("\n", 0, m.start()) + 1
                line_end = text.find("\n", m.end())
                line_text = text[line_start: len(text) if line_end < 0 else line_end]
                if _ENV_LOOKUP_RE.search(line_text):
                    continue
                snake_name = _to_snake(name)
                if not _SECRET_NAME_RE.search(snake_name) or _PUBLIC_NAME_RE.search(snake_name):
                    continue
                if not value_looks_real(val, name):
                    continue
                if _overlaps(m.start("val"), m.end("val")):
                    continue
                seen_spans.append((m.start("val"), m.end("val")))
                is_pwd = bool(re.search(r"pass|pwd", snake_name))
                findings.append({
                    "line": _line_number(text, m.start()),
                    "severity": "high",
                    "kind": _kind_from_name(name),
                    "service": None,
                    "hint": _masked_hint(val, is_password=is_pwd),
                })

    findings.sort(key=lambda f: f["line"])
    return findings


def mask_secrets(text: str, *, replacement: str = "«hidden»") -> str:
    """
    Replace every detected secret value in `text` with `replacement`.
    Idempotent: calling mask_secrets(mask_secrets(x)) == mask_secrets(x).
    """
    if not text or not isinstance(text, str):
        return text

    result = text

    # 1. PEM private key blocks (unencrypted)
    def _mask_pem(m: re.Match) -> str:
        if "ENCRYPTED" in m.group(0):
            return m.group(0)
        return replacement

    result = re.sub(
        r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY(?: BLOCK)?-----[\s\S]*?"
        r"-----END (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY(?: BLOCK)?-----",
        _mask_pem,
        result,
    )

    # 2. Well-known token formats
    for spec in KNOWN_FORMATS:
        if spec.get("pem"):
            continue
        skip_re = spec.get("skip_if")
        if skip_re and skip_re.search(result):
            continue

        def _mask_known(m: re.Match) -> str:
            val = m.group(0)
            if _PLACEHOLDER_RE.search(val):
                return val
            return replacement

        result = spec["re"].sub(_mask_known, result)

    # 3. DB URL passwords
    def _mask_db(m: re.Match) -> str:
        full, user, pwd, host = m.group(0), m.group(1), m.group(2), m.group(3)
        if _LOCAL_HOST_RE.match(host) or not value_looks_real(pwd, "password"):
            return full
        return full.replace(f"{user}:{pwd}@{host}", f"{user}:{replacement}@{host}", 1)

    result = _DB_URL_RE.sub(_mask_db, result)

    # 4. ADO connection string passwords
    def _mask_ado(m: re.Match) -> str:
        full, host, pwd = m.group(0), m.group(1).strip(), m.group(2).strip()
        if _LOCAL_HOST_RE.match(host) or not value_looks_real(pwd, "password"):
            return full
        return full[: m.start(2) - m.start(0)] + replacement + full[m.end(2) - m.start(0):]

    result = _ADO_CONN_RE.sub(_mask_ado, result)

    # 5. Non-public JWTs
    def _mask_jwt(m: re.Match) -> str:
        val = m.group(0)
        return val if _is_public_jwt(val) else replacement

    result = _JWT_RE.sub(_mask_jwt, result)

    # 6. Quoted secret assignments
    def _mask_quoted(m: re.Match) -> str:
        name, val = m.group("name"), m.group("val")
        snake_name = _to_snake(name)
        if not _SECRET_NAME_RE.search(snake_name) or _PUBLIC_NAME_RE.search(snake_name):
            return m.group(0)
        if not value_looks_real(val, name):
            return m.group(0)
        return f"{m.group('prefix')}{replacement}{m.group(4)}"

    result = _ASSIGN_QUOTED_RE.sub(_mask_quoted, result)

    # 7. ENV_KEY=value lines
    def _mask_env(m: re.Match) -> str:
        name, val = m.group("name"), m.group("val")
        snake_name = _to_snake(name)
        if not _SECRET_NAME_RE.search(snake_name) or _PUBLIC_NAME_RE.search(snake_name):
            return m.group(0)
        if not value_looks_real(val, name):
            return m.group(0)
        return f"{m.group('prefix')}{replacement}"

    result = _ENV_LINE_RE.sub(_mask_env, result)

    return result


def contains_secret(text: str) -> bool:
    """Return True if mask_secrets() modifies `text`."""
    if not text or not isinstance(text, str):
        return False
    return mask_secrets(text) != text
