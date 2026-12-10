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


def test_preflight_allows_local_development_origins_and_loopback_database():
    environment = _valid_environment()
    environment.update({
        "ENVIRONMENT": "development",
        "DATABASE_URL": "postgresql+asyncpg://cloudtune:local-test-password@localhost:5432/cloudtune",
        "CORS_ORIGINS": "http://localhost:5173,http://127.0.0.1:3000",
    })

    result = _run(environment)

    assert result.returncode == 0, result.stderr + result.stdout
    assert "preflight completed" in result.stdout.lower()


def test_preflight_accepts_valid_production_configuration_without_leaking_secrets():
    result = _run(_valid_environment())

    assert result.returncode == 0, result.stderr + result.stdout
    assert "preflight completed" in result.stdout.lower()
    assert SECRET not in result.stdout
    assert "local-test-password" not in result.stdout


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
