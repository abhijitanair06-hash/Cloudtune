# Container deployment

CloudTune ships a small three-service Docker Compose stack:

- **frontend**: unprivileged Nginx serves the existing vanilla-JavaScript PWA
  and proxies `/api/` to FastAPI on the same origin.
- **api**: FastAPI runs as a dedicated non-root UID, with a read-only root
  filesystem, dropped Linux capabilities and a readiness healthcheck.
- **postgres**: PostgreSQL 16 persists relational data in a named Docker volume.

The host ports are bound to loopback only: frontend `127.0.0.1:8080`,
API `127.0.0.1:8000`, PostgreSQL `127.0.0.1:5432`. Put Caddy or another
HTTPS reverse proxy in front of the frontend listener; do not publish these
ports directly to the Internet.

## Configuration

Create a protected Compose interpolation file at the repository root
(`.env`, already ignored by Git). Start from `backend/.env.example`, then add
`POSTGRES_PASSWORD` and change `DATABASE_URL` to use the Compose hostname
`postgres`. Make the file readable only by the deployment user
(`chmod 600 .env`). Compose commands below pass `--env-file .env` explicitly,
because the Compose file itself lives in the `infrastructure/` directory.
Do not put production secrets in `backend/.env.example`, the frontend, or a
tracked file.

Required:

- `POSTGRES_PASSWORD`: strong URL-safe password for the local PostgreSQL
  service.
- `DATABASE_URL`: for the bundled database, use
  `postgresql+asyncpg://cloudtune:<same-password>@postgres:5432/cloudtune`.
  The hostname is `postgres` from inside the Compose network, not
  `localhost`. URL-encode the password if it contains reserved URI characters.
- `DATABASE_SSL_MODE`: the backend default is `auto`, requiring TLS for
  non-loopback PostgreSQL hosts. Set `disable` only for the bundled private
  Compose PostgreSQL service, which does not enable TLS. Use `require` for a
  remote TLS-enabled PostgreSQL server.
- `JWT_SECRET_KEY`: fresh random value of at least 64 characters.
- `SUPABASE_URL`, `SUPABASE_KEY`: server-side credentials for the private
  Supabase Storage project.
- `CORS_ORIGINS`: exact public app origin, for example
  `https://music.example.com`.

Optional: `POSTGRES_DB`, `POSTGRES_USER`, `SUPABASE_BUCKET`,
`STORAGE_QUOTA_BYTES`, `STORAGE_UPLOAD_BLOCK_RATIO`, and the SMTP recovery
variables documented in `DEPLOYMENT_RUNBOOK.md`.

Set `ENVIRONMENT=production`. For email recovery, set `PUBLIC_APP_URL` to the
HTTPS site origin and supply all SMTP fields. Leave SMTP settings empty to
keep recovery email disabled.

## First deployment

Run these commands from the repository root. The `.env` values are loaded by
Docker Compose automatically; the preflight script itself reads exported
environment variables, so export them before running it:

```bash
set -a
. ./.env
set +a

chmod 600 .env
bash backend/scripts/preflight.sh
docker compose --env-file .env -f infrastructure/docker-compose.yml config --quiet
docker compose --env-file .env -f infrastructure/docker-compose.yml build
```

Take and verify a database backup before any schema change. Start PostgreSQL,
then run the migration command as a one-off container; migrations are not run
automatically when the API starts:

```bash
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d postgres
docker compose --env-file .env -f infrastructure/docker-compose.yml run --rm api python -m app.db.init_db
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d
docker compose --env-file .env -f infrastructure/docker-compose.yml ps
```

The migration wrapper applies the complete Alembic chain. Keep the migration
command separate from normal startup so operators can review backups and
release revisions before changing a real database.

## HTTPS reverse proxy

The Compose frontend listener is HTTP on loopback port 8080. A minimal Caddy
site block on the host is:

```caddyfile
music.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

Configure DNS to point the domain to the host and allow inbound HTTP/HTTPS at
the host firewall for Caddy's certificate issuance and public traffic. Do not
expose ports 5432, 8000 or 8080 publicly. Set `CORS_ORIGINS` and
`PUBLIC_APP_URL` to the exact HTTPS origin.

## Health and logs

- Frontend container health checks that Nginx serves the app shell.
- API container readiness checks PostgreSQL (`SELECT 1`) and confirms that
  Supabase credentials are configured. It does not prove Supabase Storage is
  reachable.
- PostgreSQL uses `pg_isready`.
- Docker JSON logs rotate at 10 MB with five files retained per service.
- FastAPI access records include a shared request ID, route, status and
  duration; Uvicorn's default query-bearing access logger is disabled.
  Nginx emits sanitized access records with the same request ID.
- Inspect with `docker compose --env-file .env -f infrastructure/docker-compose.yml ps` and
  `docker compose --env-file .env -f infrastructure/docker-compose.yml logs --tail 100 api frontend postgres`.

For a release, backup/restore and rollback sequence see
`DEPLOYMENT_RUNBOOK.md`. Rehearse the full process on staging before production.
