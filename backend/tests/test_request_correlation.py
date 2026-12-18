import re
import logging

from fastapi.testclient import TestClient

from app.main import app


REQUEST_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")


def test_request_id_is_propagated_and_logs_omit_query_values(caplog):
    request_id = "a" * 32
    secret_query_value = "do-not-write-this-to-logs"
    caplog.set_level(logging.INFO, logger="cloudtune.requests")

    with TestClient(app) as client:
        response = client.get(
            f"/?private_value={secret_query_value}",
            headers={"X-Request-ID": request_id},
        )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == request_id
    assert f"request_id={request_id}" in caplog.text
    assert "route=/" in caplog.text
    assert "status_code=200" in caplog.text
    assert secret_query_value not in caplog.text
    assert "private_value" not in caplog.text


def test_malformed_request_id_is_replaced_with_a_server_generated_value():
    with TestClient(app) as client:
        response = client.get("/", headers={"X-Request-ID": "not-a-valid-id"})

    assert response.status_code == 200
    assert REQUEST_ID_PATTERN.fullmatch(response.headers["X-Request-ID"])
    assert response.headers["X-Request-ID"] != "not-a-valid-id"
