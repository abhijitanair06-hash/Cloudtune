#!/usr/bin/env bash
set -euo pipefail

# Restore a custom-format backup into a pre-created EMPTY PostgreSQL database.
# This script refuses to restore into the configured source database.

BACKUP_FILE="${BACKUP_FILE:-}"
SOURCE_URL="${SOURCE_DATABASE_URL:-${DATABASE_URL:-}}"
TARGET_URL="${RESTORE_DATABASE_URL:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MIGRATIONS_DIR="$SCRIPT_DIR/../migrations/versions"
EXPECTED_HEAD="${EXPECTED_ALEMBIC_REVISION:-}"
if [[ -z "$EXPECTED_HEAD" ]]; then
    EXPECTED_HEAD="$(python3 - "$MIGRATIONS_DIR" <<'PY'
import ast
from pathlib import Path
import sys

migration_dir = Path(sys.argv[1])
revisions = set()
parents = set()

for migration_file in migration_dir.glob("*.py"):
    try:
        tree = ast.parse(migration_file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as exc:
        raise SystemExit(f"Cannot inspect migration {migration_file.name}: {exc}")

    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in {"revision", "down_revision"}:
                    try:
                        values[target.id] = ast.literal_eval(node.value)
                    except (ValueError, TypeError):
                        pass
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id in {"revision", "down_revision"} and node.value is not None:
                try:
                    values[node.target.id] = ast.literal_eval(node.value)
                except (ValueError, TypeError):
                    pass

    revision = values.get("revision")
    if not isinstance(revision, str):
        continue
    revisions.add(revision)
    down_revision = values.get("down_revision")
    if isinstance(down_revision, str):
        parents.add(down_revision)
    elif isinstance(down_revision, (tuple, list)):
        parents.update(item for item in down_revision if isinstance(item, str))

heads = sorted(revisions - parents)
if len(heads) != 1:
    raise SystemExit(
        "Expected exactly one Alembic migration head; found: "
        + ", ".join(heads)
    )
print(heads[0])
PY
)"
fi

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
