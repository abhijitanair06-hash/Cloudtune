"""Guard the public PWA bundle against backend-only credentials.

CloudTune talks to FastAPI from the browser. Database, JWT, SMTP and
Supabase service credentials belong only in the backend environment.
"""

import re
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_ROOT = REPOSITORY_ROOT / "frontend"
BROWSER_SOURCE_SUFFIXES = {".html", ".js", ".css", ".json"}

FORBIDDEN_PATTERNS = (
    re.compile(
        r"\b(?:SUPABASE_SERVICE_ROLE_KEY|SERVICE_ROLE|JWT_SECRET_KEY|"
        r"DATABASE_URL|SMTP_PASSWORD|SUPABASE_KEY)\b",
        re.IGNORECASE,
    ),
    # Supabase's newer secret-key format must never ship to browser code.
    re.compile(r"\bsb_secret_[A-Za-z0-9_-]{16,}\b", re.IGNORECASE),
)


def test_frontend_sources_do_not_contain_backend_credentials():
    assert FRONTEND_ROOT.is_dir(), "Expected the public frontend source directory"

    findings = []
    source_files = sorted(
        path
        for path in FRONTEND_ROOT.rglob("*")
        if path.is_file() and path.suffix.lower() in BROWSER_SOURCE_SUFFIXES
    )
    assert source_files, "Expected browser-served source files to scan"

    for path in source_files:
        source = path.read_text(encoding="utf-8")
        for pattern in FORBIDDEN_PATTERNS:
            if pattern.search(source):
                findings.append(f"{path.relative_to(REPOSITORY_ROOT)}: {pattern.pattern}")

    assert not findings, (
        "Backend-only credential names or secret-key values must not appear "
        "in browser-served files:\n" + "\n".join(findings)
    )
