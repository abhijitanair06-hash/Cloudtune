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

## Schedule backups with systemd (Docker Compose deployment)

The Compose file includes an opt-in `backup` service under the `ops` profile.
It uses the PostgreSQL 16 client image, waits for the bundled PostgreSQL
service to become healthy, and runs the same
`backend/scripts/backup_postgres.sh` used by CI. The backup container has a
read-only root filesystem, no Linux capabilities, no Docker socket and no
mount of the PostgreSQL data volume. It receives the database connection
credentials already configured for the bundled PostgreSQL service and a
matching libpq URL to connect, then writes the archive and checksum to the
configured backup directory.

Add these values to the protected repository-root `.env` file:

```dotenv
BACKUP_HOST_DIR=/var/backups/cloudtune
BACKUP_RETENTION_DAYS=14
```

Create the host directory with restrictive permissions:

```bash
sudo install -d -o root -g root -m 0700 /var/backups/cloudtune
```

The password in `DATABASE_URL` / `POSTGRES_PASSWORD` must be URL-safe, as
described in `CONTAINER_DEPLOYMENT.md`. A missing `BACKUP_HOST_DIR` defaults
to the ignored local directory `backend/backups/`; use an absolute path for a
server deployment.

From the repository root, test a backup manually:

```bash
docker compose --env-file .env -f infrastructure/docker-compose.yml run --rm backup
```

Install the systemd templates on a Linux Docker host where the repository is
located at `/opt/cloudtune`:

```bash
sudo install -m 0644 deploy/systemd/cloudtune-backup.service /etc/systemd/system/
sudo install -m 0644 deploy/systemd/cloudtune-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start cloudtune-backup.service
sudo journalctl -u cloudtune-backup.service -n 100 --no-pager
sudo systemctl enable --now cloudtune-backup.timer
systemctl list-timers cloudtune-backup.timer
```

The timer runs daily at 03:30 in the host's local timezone, with a randomized
delay of up to 15 minutes. Persistent scheduling catches up a missed run after
the host returns. The service runs as root because access to the Docker daemon
socket is effectively host-root access; keep the unit, repository checkout,
and `.env` root-owned and writable only by trusted administrators. The
backup container itself does not receive the Docker socket.

These backups are initially stored on the same host as the application. They
protect against accidental database changes and support restore rehearsals,
but they are not sufficient protection against host loss or ransomware. Copy
completed archives to a separate encrypted/off-host destination and rehearse
a restore into a disposable staging database before relying on them.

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
`0011_playlist_covers`). Never point it at the live source database. Test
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
