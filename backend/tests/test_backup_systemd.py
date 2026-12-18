from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_backup_timer_is_daily_persistent_and_jittered():
    timer = (ROOT / "deploy/systemd/cloudtune-backup.timer").read_text()

    assert "OnCalendar=*-*-* 03:30:00" in timer
    assert "Persistent=true" in timer
    assert "RandomizedDelaySec=15m" in timer
    assert "Unit=cloudtune-backup.service" in timer


def test_backup_service_uses_the_host_wrapper_and_bounded_runtime():
    service = (ROOT / "deploy/systemd/cloudtune-backup.service").read_text()

    assert "Requires=docker.service" in service
    assert "User=root" in service
    assert "CLOUDTUNE_ROOT=/opt/cloudtune" in service
    assert "ExecStart=/opt/cloudtune/deploy/scripts/run-database-backup.sh" in service
    assert "TimeoutStartSec=1h" in service
    assert "UMask=0077" in service


def test_backup_compose_job_is_opt_in_and_does_not_mount_database_volume():
    compose = (ROOT / "infrastructure/docker-compose.yml").read_text()
    backup_service = compose.split("  backup:\n", 1)[1].split("  api:\n", 1)[0]

    assert 'profiles: ["ops"]' in backup_service
    assert "image: postgres:16" in backup_service
    assert "PG_DUMP_DATABASE_URL:" in backup_service
    assert "../backend/scripts/backup_postgres.sh:/opt/cloudtune/backup_postgres.sh:ro" in backup_service
    assert "BACKUP_HOST_DIR:-../backend/backups" in backup_service
    assert "read_only: true" in backup_service
    assert "cap_drop:" in backup_service
    assert "cloudtune_postgres_data" not in backup_service


def test_backup_wrapper_uses_explicit_protected_compose_environment():
    wrapper = (ROOT / "deploy/scripts/run-database-backup.sh").read_text()

    assert 'ENV_FILE="$APP_ROOT/.env"' in wrapper
    assert 'COMPOSE_FILE="$APP_ROOT/infrastructure/docker-compose.yml"' in wrapper
    assert '--env-file "$ENV_FILE"' in wrapper
    assert 'run --rm -T backup' in wrapper
