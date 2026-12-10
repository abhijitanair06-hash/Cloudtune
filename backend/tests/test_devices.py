from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.api.routes.devices import (
    DeviceRegister,
    DeviceRename,
    _device_payload,
    router,
)


def test_device_register_normalizes_name_and_platform():
    payload = DeviceRegister(
        device_id="c8a3e8f7-6f98-4f6b-9a65-3c3b5d0d1a11",
        device_name="  My   Android   Phone ",
        platform=" Android ",
    )

    assert payload.device_name == "My Android Phone"
    assert payload.platform == "android"


@pytest.mark.parametrize("device_id", ["short", "bad/id/value", "x" * 65, ""])
def test_device_register_rejects_invalid_identity(device_id):
    with pytest.raises(ValidationError):
        DeviceRegister(device_id=device_id)


@pytest.mark.parametrize("name", ["", "   ", " " * 110])
def test_device_names_cannot_be_blank(name):
    with pytest.raises(ValidationError):
        DeviceRename(device_name=name)


def test_device_payload_exposes_inventory_fields_only():
    now = datetime.now(timezone.utc)
    device = SimpleNamespace(
        device_id="c8a3e8f7-6f98-4f6b-9a65-3c3b5d0d1a11",
        device_name="Laptop",
        platform="linux",
        created_at=now,
        last_seen_at=now,
        user_id=42,
        revoked_at=None,
    )

    payload = _device_payload(device)

    assert payload["device_name"] == "Laptop"
    assert payload["platform"] == "linux"
    assert payload["last_seen_at"] == now.isoformat()
    assert "user_id" not in payload
    assert "revoked_at" not in payload


def test_device_router_registers_inventory_actions():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/devices", "GET") in registered
    assert ("/api/devices/register", "POST") in registered
    assert ("/api/devices/{device_id}", "PATCH") in registered
    assert ("/api/devices/{device_id}", "DELETE") in registered
