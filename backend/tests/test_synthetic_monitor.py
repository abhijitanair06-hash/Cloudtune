import json
from email.message import Message
from urllib.error import URLError

import pytest

from scripts.cloudtune_monitor import (
    probe_endpoint,
    run_monitor,
    validate_base_url,
)


class _FakeResponse:
    def __init__(self, payload, request_id="a" * 32, status=200):
        self.status = status
        self.headers = Message()
        if request_id is not None:
            self.headers["X-Request-ID"] = request_id
        self.body = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def getcode(self):
        return self.status

    def read(self, size=-1):
        return self.body[:size]


def _successful_responses():
    return [
        _FakeResponse({"status": "alive"}),
        _FakeResponse({
            "status": "ready",
            "checks": {
                "database": "ok",
                "storage_configuration": "present",
            },
        }, request_id="b" * 32),
    ]


def test_validate_base_url_accepts_https_and_loopback_http():
    assert validate_base_url("https://music.example.com/") == "https://music.example.com"
    assert validate_base_url("http://127.0.0.1:8080") == "http://127.0.0.1:8080"
    assert validate_base_url("http://[::1]:8080") == "http://[::1]:8080"


@pytest.mark.parametrize(
    "value",
    [
        "",
        "http://music.example.com",
        "https://user:password@music.example.com",
        "https://music.example.com/path",
        "https://music.example.com/?token=secret",
        "https://music.example.com/#fragment",
        "file:///etc/passwd",
        "not-a-url",
    ],
)
def test_validate_base_url_rejects_unsafe_or_ambiguous_targets(value):
    with pytest.raises(ValueError):
        validate_base_url(value)


def test_run_monitor_reports_both_probes_healthy():
    responses = iter(_successful_responses())

    result = run_monitor(
        "https://music.example.com",
        opener=lambda *_args, **_kwargs: next(responses),
    )

    assert result["status"] == "ok"
    assert result["failure_count"] == 0
    assert result["checks"]["liveness"]["request_id"] == "a" * 32
    assert result["checks"]["readiness"]["request_id"] == "b" * 32


def test_probe_rejects_missing_or_malformed_request_id():
    response = _FakeResponse({"status": "alive"}, request_id="bad-id")
    result = probe_endpoint(
        "https://music.example.com",
        "/api/healthz/live",
        {"status": "alive"},
        timeout=1,
        opener=lambda *_args, **_kwargs: response,
    )

    assert result["ok"] is False
    assert result["reason"] == "missing_or_invalid_request_id"
    assert result["request_id"] is None


def test_probe_rejects_unexpected_health_payload():
    response = _FakeResponse({"status": "not-ready"})
    result = probe_endpoint(
        "https://music.example.com",
        "/api/healthz/live",
        {"status": "alive"},
        timeout=1,
        opener=lambda *_args, **_kwargs: response,
    )

    assert result["ok"] is False
    assert result["reason"] == "unexpected_payload"


def test_probe_redacts_transport_error_details():
    response_text = "postgres://username:secret@private-host/db"
    result = probe_endpoint(
        "https://music.example.com",
        "/api/healthz/ready",
        {"status": "ready"},
        timeout=1,
        opener=lambda *_args, **_kwargs: (_ for _ in ()).throw(URLError(response_text)),
    )

    assert result["ok"] is False
    assert result["reason"] == "transport_error"
    assert response_text not in str(result)
