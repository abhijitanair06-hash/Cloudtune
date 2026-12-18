#!/usr/bin/env python3
"""Credential-free synthetic monitor for a deployed CloudTune instance."""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sys
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


REQUEST_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
MAX_RESPONSE_BYTES = 64 * 1024
USER_AGENT = "CloudTune-Synthetic-Monitor/1.0"


def validate_base_url(value: str) -> str:
    """Accept HTTPS app origins, or loopback HTTP for local verification."""
    candidate = value.strip()
    if not candidate:
        raise ValueError("CLOUDTUNE_BASE_URL is required")

    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("CLOUDTUNE_BASE_URL is not a valid URL") from exc

    del port  # Accessing .port above validates the port syntax/range.
    host = (parsed.hostname or "").lower()
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    local_http = parsed.scheme == "http" and host in local_hosts
    secure_https = parsed.scheme == "https" and bool(host)

    if not (local_http or secure_https):
        raise ValueError("CLOUDTUNE_BASE_URL must use HTTPS; HTTP is allowed only on loopback")
    if parsed.username or parsed.password:
        raise ValueError("CLOUDTUNE_BASE_URL must not contain credentials")
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError("CLOUDTUNE_BASE_URL must be an origin without path, query or fragment")

    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


def _response_result(
    *,
    status_code: int | None,
    headers,
    body: bytes,
    started_at: float,
    max_latency_ms: float | None,
    expected_payload: dict,
) -> dict:
    duration_ms = round((time.monotonic() - started_at) * 1000, 2)
    request_id = headers.get("X-Request-ID", "") if headers else ""
    valid_request_id = bool(REQUEST_ID_PATTERN.fullmatch(str(request_id)))

    reason = None
    payload = None
    if status_code != 200:
        reason = "unexpected_status"
    elif len(body) > MAX_RESPONSE_BYTES:
        reason = "response_too_large"
    else:
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            reason = "invalid_json"

    if reason is None and payload != expected_payload:
        reason = "unexpected_payload"
    if reason is None and not valid_request_id:
        reason = "missing_or_invalid_request_id"
    if reason is None and max_latency_ms is not None and duration_ms > max_latency_ms:
        reason = "latency_threshold_exceeded"

    result = {
        "ok": reason is None,
        "status_code": status_code,
        "duration_ms": duration_ms,
        "request_id": str(request_id) if valid_request_id else None,
    }
    if reason is not None:
        result["reason"] = reason
    return result


def probe_endpoint(
    base_url: str,
    path: str,
    expected_payload: dict,
    *,
    timeout: float,
    max_latency_ms: float | None = None,
    opener=urlopen,
) -> dict:
    """Probe one endpoint without printing provider errors or response bodies."""
    request = Request(
        f"{base_url}{path}",
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        method="GET",
    )
    started_at = time.monotonic()

    try:
        with opener(request, timeout=timeout) as response:
            status_code = response.getcode()
            headers = response.headers
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        status_code = exc.code
        headers = exc.headers
        body = b""
    except (TimeoutError, socket.timeout):
        return {
            "ok": False,
            "status_code": None,
            "duration_ms": round((time.monotonic() - started_at) * 1000, 2),
            "request_id": None,
            "reason": "timeout",
        }
    except URLError as exc:
        reason = "timeout" if isinstance(exc.reason, (TimeoutError, socket.timeout)) else "transport_error"
        return {
            "ok": False,
            "status_code": None,
            "duration_ms": round((time.monotonic() - started_at) * 1000, 2),
            "request_id": None,
            "reason": reason,
        }
    except OSError:
        return {
            "ok": False,
            "status_code": None,
            "duration_ms": round((time.monotonic() - started_at) * 1000, 2),
            "request_id": None,
            "reason": "transport_error",
        }

    return _response_result(
        status_code=status_code,
        headers=headers,
        body=body,
        started_at=started_at,
        max_latency_ms=max_latency_ms,
        expected_payload=expected_payload,
    )


def run_monitor(
    base_url: str,
    *,
    timeout: float = 5.0,
    max_latency_ms: float | None = None,
    opener=urlopen,
) -> dict:
    checks = {
        "liveness": probe_endpoint(
            base_url,
            "/api/healthz/live",
            {"status": "alive"},
            timeout=timeout,
            max_latency_ms=max_latency_ms,
            opener=opener,
        ),
        "readiness": probe_endpoint(
            base_url,
            "/api/healthz/ready",
            {
                "status": "ready",
                "checks": {
                    "database": "ok",
                    "storage_configuration": "present",
                },
            },
            timeout=timeout,
            max_latency_ms=max_latency_ms,
            opener=opener,
        ),
    }
    failures = sum(not result["ok"] for result in checks.values())
    return {
        "status": "ok" if failures == 0 else "degraded",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "target_host": urlsplit(base_url).hostname,
        "failure_count": failures,
        "checks": checks,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Probe CloudTune liveness and readiness without credentials."
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("CLOUDTUNE_BASE_URL", ""),
        help="Public HTTPS app origin (or loopback HTTP for local checks).",
    )
    parser.add_argument("--timeout", type=float, default=5.0, help="Per-request timeout in seconds.")
    parser.add_argument(
        "--max-latency-ms",
        type=float,
        default=None,
        help="Optional maximum response time for each probe.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")
    if args.max_latency_ms is not None and args.max_latency_ms <= 0:
        parser.error("--max-latency-ms must be greater than zero")

    try:
        base_url = validate_base_url(args.base_url)
    except ValueError as exc:
        print(json.dumps({"status": "configuration_error", "reason": str(exc)}))
        return 2

    result = run_monitor(
        base_url,
        timeout=args.timeout,
        max_latency_ms=args.max_latency_ms,
    )
    print(json.dumps(result, separators=(",", ":"), sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
