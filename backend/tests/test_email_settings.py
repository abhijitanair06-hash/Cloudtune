import pytest
from pydantic import ValidationError

from app.core.config import Settings


def make_settings(**overrides):
    values = {
        "environment": "development",
        "jwt_secret_key": "x" * 64,
        "supabase_url": "https://project.example.test",
        "supabase_key": "test-only-secret",
    }
    values.update(overrides)
    return Settings(**values)


def test_development_may_use_local_http_recovery_url():
    settings = make_settings(public_app_url="http://localhost:5500")
    assert settings.public_app_url == "http://localhost:5500"


def test_production_requires_https_recovery_url():
    with pytest.raises(ValidationError):
        make_settings(
            environment="production",
            public_app_url="http://localhost:5500",
        )

    settings = make_settings(
        environment="production",
        public_app_url="https://music.example.test",
    )
    assert settings.public_app_url == "https://music.example.test"


def test_recovery_url_rejects_credentials_query_and_fragment():
    for value in (
        "https://user:password@music.example.test",
        "https://music.example.test?token=secret",
        "https://music.example.test/#token",
        "javascript:alert(1)",
    ):
        with pytest.raises(ValidationError):
            make_settings(public_app_url=value)


def test_smtp_transport_must_choose_starttls_or_ssl():
    ssl_settings = make_settings(smtp_starttls=False, smtp_use_ssl=True)
    assert ssl_settings.smtp_use_ssl
    with pytest.raises(ValidationError):
        make_settings(smtp_starttls=True, smtp_use_ssl=True)
