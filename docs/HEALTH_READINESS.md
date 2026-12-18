# CloudTune health and readiness probes

CloudTune exposes separate health probes for process liveness and request
readiness:

- `GET /api/healthz/live` — process-level liveness only. It returns HTTP 200
  when the FastAPI process can respond and does not depend on PostgreSQL or
  Supabase being reachable.
- `GET /api/healthz/ready` — checks a simple PostgreSQL `SELECT 1` and the
  presence of required Supabase server-side configuration. It returns HTTP 200
  only when both pass; otherwise it returns HTTP 503.

The readiness route does not perform a write, expose a database URL, call the
Supabase API, test a bucket, or return secrets. The storage check confirms that
`SUPABASE_URL` and `SUPABASE_KEY` are configured; it does not claim that the
remote storage service is reachable. A separate external synthetic check can
verify signed upload/streaming behavior in staging.

## Container orchestration

Use `/api/healthz/live` for container restart/liveness policies and
`/api/healthz/ready` for load-balancer traffic admission. Do not make a
temporary database outage trigger an endless container restart loop; keep
liveness and readiness distinct.

Example Docker Compose healthcheck for the backend service:

```yaml
healthcheck:
  test:
    - CMD
    - python
    - -c
    - "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/healthz/live', timeout=3)"
  interval: 30s
  timeout: 5s
  retries: 3
  start_period: 20s
```

Configure the reverse proxy/load balancer to route user traffic only to ready
instances, while still allowing the liveness check to recover the process.

## Request correlation and access logs

The Nginx edge creates a 32-character request ID for each request, forwards it
to FastAPI as `X-Request-ID`, and includes it in its access log. FastAPI
validates the incoming format, returns the same ID in the response header, and
logs the matched route template, method, status code and elapsed time.

Application request logs deliberately omit query strings, request bodies,
cookies, authorization headers and client IP addresses. The production
Uvicorn container disables its default access logger so it cannot emit raw
request-target query strings alongside the sanitized application logs. Nginx
access logs use the normalized URI without query parameters and omit client IP,
referrer and user-agent fields. A direct request to the loopback-bound API
with a missing or malformed ID receives a new server-generated ID. The Compose
smoke test verifies that the response ID is present in both API and Nginx logs
and that a query-string marker is absent from both.
