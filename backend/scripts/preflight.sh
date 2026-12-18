#!/usr/bin/env bash
set -euo pipefail

# CloudTune production preflight. It prints validation results, never secret values.
# Export variables before running:
#   DATABASE_URL, JWT_SECRET_KEY, SUPABASE_URL, SUPABASE_KEY, CORS_ORIGINS
# Optional:
#   ENVIRONMENT=production
#   SKIP_DOCKER_COMPOSE_VALIDATION=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
ENVIRONMENT="${ENVIRONMENT:-production}"

fail() {
    printf 'FAIL: %s\n' "$1" >&2
    exit 1
}

pass() {
    printf 'OK: %s\n' "$1"
}

python3 - <<'PY'
import os
import re
import sys
from urllib.parse import urlsplit

environment = (os.getenv("ENVIRONMENT") or "production").strip().lower()
production = environment in {"production", "prod"}

required = ("DATABASE_URL", "JWT_SECRET_KEY", "SUPABASE_URL", "SUPABASE_KEY", "CORS_ORIGINS")
missing = [name for name in required if not (os.getenv(name) or "").strip()]
if missing:
    print("Missing required environment variables: " + ", ".join(missing), file=sys.stderr)
    raise SystemExit(1)

database_url = os.environ["DATABASE_URL"].strip()
database = urlsplit(database_url)
if database.scheme not in {"postgres", "postgresql", "postgresql+asyncpg"}:
    print("DATABASE_URL must use PostgreSQL.", file=sys.stderr)
    raise SystemExit(1)
if not database.hostname or not database.path.strip("/"):
    print("DATABASE_URL must include a database host and database name.", file=sys.stderr)
    raise SystemExit(1)
if not database.username or not database.password:
    print("DATABASE_URL must include a database username and password.", file=sys.stderr)
    raise SystemExit(1)
if production and database.hostname.lower() in {"localhost", "127.0.0.1", "::1"}:
    print("Production DATABASE_URL must not use a loopback host.", file=sys.stderr)
    raise SystemExit(1)

database_ssl_mode = (os.getenv("DATABASE_SSL_MODE") or "auto").strip().lower()
if database_ssl_mode not in {"auto", "require", "disable"}:
    print("DATABASE_SSL_MODE must be auto, require or disable.", file=sys.stderr)
    raise SystemExit(1)
if production and database_ssl_mode == "disable" and database.hostname.lower() != "postgres":
    print(
        "DATABASE_SSL_MODE=disable is allowed only for the private Compose service host 'postgres'.",
        file=sys.stderr,
    )
    raise SystemExit(1)

jwt_secret = os.environ["JWT_SECRET_KEY"]
if len(jwt_secret) < 64:
    print("JWT_SECRET_KEY must contain at least 64 characters.", file=sys.stderr)
    raise SystemExit(1)
if re.search(r"(change.?me|replace.?me|example|ci.only|your.secret)", jwt_secret, re.I):
    print("JWT_SECRET_KEY still looks like a placeholder.", file=sys.stderr)
    raise SystemExit(1)

supabase_url = urlsplit(os.environ["SUPABASE_URL"].strip())
if supabase_url.scheme != "https" or not supabase_url.hostname:
    print("SUPABASE_URL must be a valid HTTPS URL.", file=sys.stderr)
    raise SystemExit(1)
if "example.supabase.co" in supabase_url.hostname.lower():
    print("SUPABASE_URL still points to the CI example host.", file=sys.stderr)
    raise SystemExit(1)

supabase_key = os.environ["SUPABASE_KEY"].strip()
if len(supabase_key) < 20 or re.search(r"(placeholder|ci.only|your.supabase|replace.me)", supabase_key, re.I):
    print("SUPABASE_KEY is missing or looks like a placeholder.", file=sys.stderr)
    raise SystemExit(1)

origins = [value.strip().rstrip("/") for value in os.environ["CORS_ORIGINS"].split(",") if value.strip()]
if not origins:
    print("CORS_ORIGINS must contain at least one origin.", file=sys.stderr)
    raise SystemExit(1)
for origin in origins:
    if origin == "*":
        print("CORS_ORIGINS must not contain a wildcard.", file=sys.stderr)
        raise SystemExit(1)
    parsed = urlsplit(origin)
    if not parsed.hostname or parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        print("Each CORS_ORIGINS entry must be an origin only (scheme + host + optional port).", file=sys.stderr)
        raise SystemExit(1)
    allowed_http_local = not production and parsed.scheme == "http" and parsed.hostname.lower() in {"localhost", "127.0.0.1"}
    if parsed.scheme != "https" and not allowed_http_local:
        print("Each production CORS origin must use HTTPS.", file=sys.stderr)
        raise SystemExit(1)
    if parsed.username or parsed.password:
        print("CORS_ORIGINS entries must not contain credentials.", file=sys.stderr)
        raise SystemExit(1)

# Recovery email is optional. If any SMTP/app URL value is supplied, require
# a complete and secure configuration rather than silently half-enabling it.
smtp_names = ("SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM_EMAIL", "PUBLIC_APP_URL")
smtp_values = {name: (os.getenv(name) or "").strip() for name in smtp_names}
transport_names = ("SMTP_STARTTLS", "SMTP_USE_SSL")
transport_supplied = any((os.getenv(name) or "").strip() for name in transport_names)
if any(smtp_values.values()) or transport_supplied:
    missing_smtp = [name for name, value in smtp_values.items() if not value]
    if missing_smtp:
        print("Incomplete optional SMTP configuration; missing: " + ", ".join(missing_smtp), file=sys.stderr)
        raise SystemExit(1)

    def read_bool(name, default):
        raw = (os.getenv(name) or default).strip().lower()
        if raw in {"1", "true", "yes", "on"}:
            return True
        if raw in {"0", "false", "no", "off"}:
            return False
        print(name + " must be true or false.", file=sys.stderr)
        raise SystemExit(1)

    smtp_starttls = read_bool("SMTP_STARTTLS", "true")
    smtp_ssl = read_bool("SMTP_USE_SSL", "false")
    if smtp_starttls == smtp_ssl:
        print("Choose exactly one SMTP transport: STARTTLS or SSL.", file=sys.stderr)
        raise SystemExit(1)

    try:
        smtp_port = int((os.getenv("SMTP_PORT") or "587").strip())
    except ValueError:
        print("SMTP_PORT must be a valid TCP port.", file=sys.stderr)
        raise SystemExit(1)
    if not 1 <= smtp_port <= 65535:
        print("SMTP_PORT must be between 1 and 65535.", file=sys.stderr)
        raise SystemExit(1)

    recovery_url = urlsplit(smtp_values["PUBLIC_APP_URL"])
    local_http_recovery = (
        not production
        and recovery_url.scheme == "http"
        and recovery_url.hostname in {"localhost", "127.0.0.1"}
    )
    try:
        recovery_port = recovery_url.port
    except ValueError:
        print("PUBLIC_APP_URL contains an invalid port.", file=sys.stderr)
        raise SystemExit(1)
    if (
        not recovery_url.hostname
        or (recovery_url.scheme != "https" and not local_http_recovery)
        or recovery_url.username
        or recovery_url.password
        or recovery_url.query
        or recovery_url.fragment
    ):
        print("PUBLIC_APP_URL must be an HTTPS app URL; localhost HTTP is development-only.", file=sys.stderr)
        raise SystemExit(1)
    if any(char in smtp_values["SMTP_FROM_EMAIL"] for char in "\r\n") or "@" not in smtp_values["SMTP_FROM_EMAIL"]:
        print("SMTP_FROM_EMAIL must be a valid sender address.", file=sys.stderr)
        raise SystemExit(1)

print("Production environment variables and origin policy are valid.")
PY

pass "Required settings, PostgreSQL URL, JWT secret, Supabase URL/key and CORS origins"

if [[ "${SKIP_DOCKER_COMPOSE_VALIDATION:-0}" == "1" ]]; then
    printf 'SKIP: Docker Compose validation was explicitly disabled.\n'
elif command -v docker >/dev/null 2>&1; then
    compose_file="$REPO_ROOT/infrastructure/docker-compose.yml"
    if [[ -f "$compose_file" ]]; then
        docker compose -f "$compose_file" config --quiet
        pass "Docker Compose configuration is valid"
    else
        printf 'SKIP: No infrastructure/docker-compose.yml was found.\n'
    fi
else
    printf 'SKIP: Docker is not installed; run Compose validation on the deployment host.\n'
fi

printf 'CloudTune preflight completed. No service or database was changed.\n'
