import os
import subprocess
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "preflight.sh"
SECRET = "A" * 72


def _valid_environment():
    return {
        "PATH": os.environ.get("PATH", ""),
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql+asyncpg://cloudtune:local-test-password@db.internal:5432/cloudtune",
        "DATABASE_SSL_MODE": "require",
        "JWT_SECRET_KEY": SECRET,
        "SUPABASE_URL": "https://project-ref.supabase.co",
        "SUPABASE_KEY": "sb_secret_test_only_never_used",
        "CORS_ORIGINS": "https://music.example.com,https://www.example.com",
        "SKIP_DOCKER_COMPOSE_VALIDATION": "1",
    }


def _run(environment):
    return subprocess.run(
        ["bash", str(SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )


def test_preflight_accepts_valid_production_configuration_without_leaking_secrets():
    result = _run(_valid_environment())

    assert result.returncode == 0, result.stderr + result.stdout
    assert "preflight completed" in result.stdout.lower()
    assert SECRET not in result.stdout
    assert "local-test-password" not in result.stdout


def test_preflight_accepts_private_compose_postgres_without_tls():
    environment = _valid_environment()
    environment.update({
        "DATABASE_URL": "postgresql+asyncpg://cloudtune:local-test-password@postgres:5432/cloudtune",
        "DATABASE_SSL_MODE": "disable",
    })
    result = _run(environment)
    assert result.returncode == 0, result.stderr + result.stdout


def test_preflight_rejects_disabling_tls_for_remote_database():
    environment = _valid_environment()
    environment["DATABASE_SSL_MODE"] = "disable"
    result = _run(environment)
    assert result.returncode != 0
    assert "private Compose service host" in result.stderr


@pytest.mark.parametrize(
    "key,value",
    [
        ("DATABASE_URL", ""),
        ("JWT_SECRET_KEY", "short"),
        ("JWT_SECRET_KEY", "CI-only-placeholder-" + "x" * 64),
        ("SUPABASE_URL", "http://project-ref.supabase.co"),
        ("SUPABASE_KEY", "placeholder"),
        ("CORS_ORIGINS", "*"),
        ("CORS_ORIGINS", "http://music.example.com"),
        ("DATABASE_URL", "postgresql://cloudtune:pass@localhost:5432/cloudtune"),
    ],
)
def test_preflight_rejects_insecure_or_incomplete_production_configuration(key, value):
    environment = _valid_environment()
    environment[key] = value

    result = _run(environment)

    assert result.returncode != 0
    assert SECRET not in result.stdout
    assert "local-test-password" not in result.stdout



def _smtp_environment():
    environment = _valid_environment()
    environment.update({
        "SMTP_HOST": "smtp.example.test",
        "SMTP_PORT": "587",
        "SMTP_USERNAME": "cloudtune",
        "SMTP_PASSWORD": "test-only-secret",
        "SMTP_FROM_EMAIL": "music@example.test",
        "SMTP_STARTTLS": "true",
        "SMTP_USE_SSL": "false",
        "PUBLIC_APP_URL": "https://music.example.test",
    })
    return environment


def test_preflight_accepts_complete_optional_starttls_recovery_configuration():
    result = _run(_smtp_environment())
    assert result.returncode == 0, result.stderr + result.stdout
    assert "preflight completed" in result.stdout.lower()
    assert "test-only-secret" not in result.stdout


def test_preflight_accepts_complete_optional_ssl_recovery_configuration():
    environment = _smtp_environment()
    environment.update({
        "SMTP_PORT": "465",
        "SMTP_STARTTLS": "false",
        "SMTP_USE_SSL": "true",
    })
    result = _run(environment)
    assert result.returncode == 0, result.stderr + result.stdout


@pytest.mark.parametrize(
    "overrides",
    [
        {"SMTP_PASSWORD": ""},
        {"SMTP_STARTTLS": "true", "SMTP_USE_SSL": "true"},
        {"SMTP_STARTTLS": "false", "SMTP_USE_SSL": "false"},
        {"PUBLIC_APP_URL": "http://localhost:5500"},
        {"PUBLIC_APP_URL": "https://music.example.test?token=secret"},
        {"SMTP_PORT": "not-a-port"},
    ],
)
def test_preflight_rejects_incomplete_or_insecure_recovery_configuration(overrides):
    environment = _smtp_environment()
    environment.update(overrides)
    result = _run(environment)
    assert result.returncode != 0
    assert "test-only-secret" not in result.stdout
