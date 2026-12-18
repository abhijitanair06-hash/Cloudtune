# PostgreSQL backup and restore

CloudTune uses PostgreSQL for user, library, playback, recommendation and
account-security metadata. Music and artwork remain in private Supabase
Storage; PostgreSQL backups do not contain those storage objects.

## Create a backup

Run from the repository root after PostgreSQL client tools are installed:

```bash
export SOURCE_DATABASE_URL="$DATABASE_URL"
export BACKUP_DIR="/secure/path/cloudtune-backups"
export BACKUP_RETENTION_DAYS=14
bash backend/scripts/backup_postgres.sh
```

The script creates a PostgreSQL custom-format archive and a SHA-256 checksum
file. It writes to a temporary file, verifies the archive with
`pg_restore --list`, and only then publishes the completed backup. The backup
directory is restricted to the current OS user. The default directory is
`backend/backups/`, which is git-ignored.

Use a private directory on an encrypted disk or an encrypted backup service.
Do not place backups in a public web root, commit them to Git, or share database
connection strings in logs. The retention setting removes only old files
matching CloudTune's backup filename pattern.

## Restore to a separate empty database

Restoration is destructive to the target database's schema objects. It refuses
to run unless the target identity differs from the source, the checksum passes,
the archive is readable, and the target has no public base tables.

First create a separate empty database, then:

```bash
export SOURCE_DATABASE_URL="$DATABASE_URL"
export RESTORE_DATABASE_URL="postgresql+asyncpg://user:password@host:5432/cloudtune_restore"
export BACKUP_FILE="/secure/path/cloudtune-backups/cloudtune-YYYYMMDDTHHMMSSZ.dump"
export RESTORE_CONFIRM="RESTORE_TO_DISPOSABLE_DATABASE"
bash backend/scripts/restore_postgres.sh
```

The restore script checks the SHA-256 checksum, restores the custom archive,
and checks the restored Alembic revision (currently
`0010_password_reset_tokens`). Never point it at the live source database. Test
restores against staging and check API login, library ownership, music stream
URLs and playback before relying on a disaster-recovery process.

## Automated rehearsal

GitHub Actions uses an isolated PostgreSQL service. It applies all migrations,
inserts a synthetic audit-event marker, creates a backup, restores into a
second disposable database, and checks that both the Alembic revision and
marker row survived. The two databases exist only for the CI job; no Supabase
project or production database is contacted.

This verifies PostgreSQL backup restoration of relational data and schema. It
does not back up Supabase Storage audio files; object-storage recovery needs
its own tested backup/versioning strategy.
