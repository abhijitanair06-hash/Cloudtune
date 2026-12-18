#!/usr/bin/env bash
set -euo pipefail

# Restore a custom-format backup into a pre-created EMPTY PostgreSQL database.
# This script refuses to restore into the configured source database.

BACKUP_FILE="${BACKUP_FILE:-}"
SOURCE_URL="${SOURCE_DATABASE_URL:-${DATABASE_URL:-}}"
TARGET_URL="${RESTORE_DATABASE_URL:-}"
EXPECTED_HEAD="${EXPECTED_ALEMBIC_REVISION:-}"
if [[ -z "$BACKUP_FILE" || ! -f "$BACKUP_FILE" ]]; then
    echo "Set BACKUP_FILE to an existing PostgreSQL custom-format dump." >&2
    exit 2
fi
if [[ -z "$SOURCE_URL" || -z "$TARGET_URL" ]]; then
    echo "Set SOURCE_DATABASE_URL and RESTORE_DATABASE_URL." >&2
    exit 2
fi
if [[ "${RESTORE_CONFIRM:-}" != "RESTORE_TO_DISPOSABLE_DATABASE" ]]; then
    echo "Set RESTORE_CONFIRM=RESTORE_TO_DISPOSABLE_DATABASE after verifying the target." >&2
    exit 2
fi
if ! command -v pg_restore >/dev/null 2>&1 || ! command -v psql >/dev/null 2>&1; then
    echo "pg_restore and psql must be installed." >&2
    exit 2
fi

to_libpq_url() {
    python3 - "$1" <<'PY'
import sys
from urllib.parse import urlsplit, urlunsplit

parts = urlsplit(sys.argv[1])
scheme = parts.scheme.split("+", 1)[0]
if scheme not in {"postgres", "postgresql"}:
    raise SystemExit("Only PostgreSQL URLs are supported.")
print(urlunsplit((scheme, parts.netloc, parts.path, parts.query, parts.fragment)))
PY
}

PG_SOURCE_URL="${PG_SOURCE_DATABASE_URL:-${PG_DUMP_DATABASE_URL:-$(to_libpq_url "$SOURCE_URL")}}"
PG_RESTORE_URL="${PG_RESTORE_DATABASE_URL:-$(to_libpq_url "$TARGET_URL")}"

database_identity() {
    psql "$1" -X -A -t -v ON_ERROR_STOP=1 \
        -c "SELECT concat_ws('/', concat_ws(':', COALESCE(inet_server_addr()::text, 'local-socket'), COALESCE(inet_server_port()::text, 'local')), current_database());"
}

source_identity="$(database_identity "$PG_SOURCE_URL")"
target_identity="$(database_identity "$PG_RESTORE_URL")"

# By default, verify that the restored dump has the same Alembic revision as
# the configured source database. This keeps the rehearsal current as the
# migration chain evolves. EXPECTED_ALEMBIC_REVISION can still pin an explicit
# expected revision when a deployment policy requires it.
if [[ -z "$EXPECTED_HEAD" ]]; then
    EXPECTED_HEAD="$(
        psql "$PG_SOURCE_URL" -X -A -t -v ON_ERROR_STOP=1 \
            -c "SELECT version_num FROM alembic_version;"
    )"
fi
if [[ -z "$EXPECTED_HEAD" ]]; then
    echo "Could not determine the expected Alembic revision from the source database." >&2
    exit 2
fi
if [[ "$source_identity" == "$target_identity" ]]; then
    echo "Refusing to restore into the source database." >&2
    exit 2
fi

checksum_file="$BACKUP_FILE.sha256"
if [[ ! -f "$checksum_file" ]]; then
    echo "Backup checksum file not found: $checksum_file" >&2
    exit 2
fi
(
    cd "$(dirname "$BACKUP_FILE")"
    sha256sum --check "$(basename "$checksum_file")"
)

pg_restore --list "$BACKUP_FILE" >/dev/null

target_table_count="$(
    psql "$PG_RESTORE_URL" -X -A -t -v ON_ERROR_STOP=1 \
        -c "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE';"
)"
if [[ "$target_table_count" != "0" ]]; then
    echo "Refusing to restore: the target database is not empty." >&2
    exit 2
fi

pg_restore \
    --clean \
    --if-exists \
    --no-owner \
    --no-acl \
    --exit-on-error \
    --dbname="$PG_RESTORE_URL" \
    "$BACKUP_FILE"

restored_head="$(
    psql "$PG_RESTORE_URL" -X -A -t -v ON_ERROR_STOP=1 \
        -c "SELECT version_num FROM alembic_version;"
)"
if [[ "$restored_head" != "$EXPECTED_HEAD" ]]; then
    echo "Restore completed, but Alembic revision is '$restored_head' (expected '$EXPECTED_HEAD')." >&2
    exit 1
fi

echo "Restore verified: $target_identity"
echo "Alembic revision: $restored_head"
