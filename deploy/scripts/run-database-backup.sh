#!/usr/bin/env bash
set -euo pipefail

APP_ROOT="${CLOUDTUNE_ROOT:-/opt/cloudtune}"
ENV_FILE="$APP_ROOT/.env"
COMPOSE_FILE="$APP_ROOT/infrastructure/docker-compose.yml"

if [[ ! -r "$ENV_FILE" ]]; then
    echo "CloudTune Compose environment file is not readable: $ENV_FILE" >&2
    exit 2
fi
if [[ ! -f "$COMPOSE_FILE" ]]; then
    echo "CloudTune Compose file was not found: $COMPOSE_FILE" >&2
    exit 2
fi
if ! command -v docker >/dev/null 2>&1; then
    echo "Docker CLI is not installed or is not on PATH." >&2
    exit 2
fi
if ! docker compose version >/dev/null 2>&1; then
    echo "Docker Compose v2 is required." >&2
    exit 2
fi

exec docker compose \
    --env-file "$ENV_FILE" \
    -f "$COMPOSE_FILE" \
    run --rm -T backup
