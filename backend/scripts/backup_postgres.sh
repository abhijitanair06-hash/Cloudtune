#!/usr/bin/env bash
set -euo pipefail

# Create a private, checksummed PostgreSQL custom-format backup.
# Run from any directory; BACKUP_DIR defaults to backend/backups.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEFAULT_BACKUP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)/backups"
BACKUP_DIR="${BACKUP_DIR:-$DEFAULT_BACKUP_DIR}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
SOURCE_URL="${SOURCE_DATABASE_URL:-${DATABASE_URL:-}}"

if [[ -z "$SOURCE_URL" ]]; then
    echo "Set SOURCE_DATABASE_URL or DATABASE_URL." >&2
    exit 2
fi
if ! command -v pg_dump >/dev/null 2>&1 || ! command -v pg_restore >/dev/null 2>&1; then
    echo "pg_dump and pg_restore must be installed." >&2
    exit 2
fi
if [[ ! "$RETENTION_DAYS" =~ ^[0-9]+$ ]]; then
    echo "BACKUP_RETENTION_DAYS must be a non-negative integer." >&2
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

PG_DUMP_URL="${PG_DUMP_DATABASE_URL:-$(to_libpq_url "$SOURCE_URL")}"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
umask 077

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
filename="cloudtune-${timestamp}.dump"
temporary_file="$BACKUP_DIR/.${filename}.tmp"
backup_file="$BACKUP_DIR/$filename"
checksum_file="$backup_file.sha256"

cleanup() {
    rm -f "$temporary_file"
}
trap cleanup EXIT

pg_dump \
    --format=custom \
    --no-owner \
    --no-acl \
    --file="$temporary_file" \
    "$PG_DUMP_URL"

# Verify that pg_restore can read the archive before publishing it.
pg_restore --list "$temporary_file" >/dev/null
mv "$temporary_file" "$backup_file"
(
    cd "$BACKUP_DIR"
    sha256sum "$filename" > "$filename.sha256"
)

# Expire only this script's own dump/checksum pairs.
while IFS= read -r -d '' old_backup; do
    rm -f "$old_backup" "$old_backup.sha256"
done < <(
    find "$BACKUP_DIR" -maxdepth 1 -type f \
        -name 'cloudtune-*.dump' -mtime +"$RETENTION_DAYS" -print0
)

echo "Backup created: $backup_file"
echo "Checksum created: $checksum_file"
