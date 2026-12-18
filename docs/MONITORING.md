# CloudTune synthetic monitoring

CloudTune exposes liveness and readiness probes. This repository also includes
a small external synthetic monitor that can run from a VPS monitoring agent,
cron job, systemd timer or uptime-monitoring platform.

The monitor uses only Python's standard library. It needs no database password,
JWT, Supabase key, login cookie or API token. It does not write to the database,
upload files, send email or change service state.

## What it checks

- `GET /api/healthz/live`: the API process can respond.
- `GET /api/healthz/ready`: PostgreSQL answers `SELECT 1` and required
  Supabase storage configuration is present.
- Both responses include a valid 32-character request ID.
- The response time can be compared with an optional per-probe threshold.

A successful readiness response confirms storage configuration, not end-to-end
Supabase Storage reachability. Use a separately authorized staging upload and
signed-stream check for that.

## Run a single check

From the repository root:

```bash
CLOUDTUNE_BASE_URL=https://music.example.com \
  python backend/scripts/cloudtune_monitor.py --timeout 5 --max-latency-ms 2000
```

The script prints one JSON object and exits with:

- `0`: liveness and readiness passed.
- `1`: the target responded but at least one health check failed.
- `2`: monitoring configuration is invalid.

Output includes the target hostname, check time, response code, response time,
request ID and a machine-readable failure reason. It intentionally omits
response bodies, exception text, query strings and credentials. Use the
request ID to find the corresponding sanitized Nginx/FastAPI log entries.

## Scheduling and alerts

Run the probe from outside the application host so a full host outage is
visible. Configure the chosen monitoring or scheduling system to execute the
command at the desired interval and alert on a non-zero exit code or repeated
failures. Set an external recovery notification destination in that system;
do not add alert-provider credentials to frontend code or commit them here.

A sensible initial policy is a one-minute interval, a five-second per-request
timeout and an alert after two or three consecutive failures. Tune thresholds
after observing normal staging latency. Keep the liveness and readiness results
separate so an unavailable database is not mistaken for a crashed API process.

## Install a systemd schedule on an observer host

For a predictable one-minute schedule, the repository includes a hardened
systemd service and timer. Install them on a separate monitoring/observer host,
not on the CloudTune application host; this allows the probe to detect a full
application-host outage.

1. Copy `backend/scripts/cloudtune_monitor.py` to
   `/opt/cloudtune-monitor/cloudtune_monitor.py` and make it root-owned and
   readable (`chmod 755`).
2. Create `/etc/cloudtune-monitor.env` containing only the public target:
   `CLOUDTUNE_BASE_URL=https://music.example.com`. Set ownership to
   `root:root` and permissions to `600`.
3. Copy `deploy/systemd/cloudtune-monitor.service` and
   `deploy/systemd/cloudtune-monitor.timer` into `/etc/systemd/system/`.
4. Run:

   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now cloudtune-monitor.timer
   systemctl list-timers cloudtune-monitor.timer
   journalctl -u cloudtune-monitor.service
   ```

The service runs as a transient unprivileged systemd user, has no Linux
capabilities, uses a protected filesystem view and can only access the network
through the standard address families required for HTTPS. A failed probe
produces a non-zero service result and a safe JSON failure record in the
journal.

To deliver alerts outside the observer host, connect the unit's failure state
to your existing monitoring/alert platform or add a local systemd
`OnFailure=` drop-in for that platform. The sample intentionally does not
choose an alert vendor or contain webhook credentials. Test the notification
path separately before relying on it for on-call response.

## Target validation

The monitor accepts HTTPS origins. Plain HTTP is accepted only for
`localhost`, `127.0.0.1` and `::1`, which supports local verification.
Credentials, paths, query strings and fragments are rejected in the target
URL. Do not place signed URLs or secrets in `CLOUDTUNE_BASE_URL`.

See `HEALTH_READINESS.md` for endpoint semantics and
`CONTAINER_DEPLOYMENT.md` for the deployment topology.
