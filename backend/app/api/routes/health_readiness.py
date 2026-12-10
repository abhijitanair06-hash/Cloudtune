from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_db


router = APIRouter(prefix="/api/healthz", tags=["Health Probes"])


def _storage_configuration_present(
    supabase_url: str | None = None,
    supabase_key: str | None = None,
) -> bool:
    """Check validated server-side settings without exposing their values."""
    url = supabase_url if supabase_url is not None else getattr(settings, "supabase_url", "")
    key = supabase_key if supabase_key is not None else getattr(settings, "supabase_key", "")
    return bool(str(url or "").strip() and str(key or "").strip())


async def _database_probe(db: AsyncSession) -> bool:
    try:
        await db.execute(text("SELECT 1"))
        return True
    except Exception:
        # Do not leak connection strings, provider errors or credentials in health output.
        return False


@router.get("/live")
async def liveness_probe():
    """Process liveness only; intentionally independent from external services."""
    return {"status": "alive"}


@router.get("/ready")
async def readiness_probe(
    db: AsyncSession = Depends(get_db),
):
    """Readiness for traffic: DB probe plus required private storage configuration."""
    database_ready = await _database_probe(db)
    storage_configured = _storage_configuration_present()

    checks = {
        "database": "ok" if database_ready else "unavailable",
        "storage_configuration": "present" if storage_configured else "missing",
    }
    if not database_ready or not storage_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "dependencies_not_ready",
                "message": "CloudTune is not ready to serve requests.",
                "checks": checks,
            },
        )

    return {
        "status": "ready",
        "checks": checks,
    }
