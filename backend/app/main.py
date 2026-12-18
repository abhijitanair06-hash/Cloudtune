import logging
import re
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.limiter import limiter
from app.core.jwt import ACCESS_TOKEN_COOKIE

from app.api.routes.health import router as health_router
from app.api.routes.health_readiness import router as health_readiness_router
from app.api.routes.security import router as security_router
from app.api.routes.auth import router as auth_router
from app.api.routes.users import router as users_router
from app.api.routes.songs import router as songs_router
from app.api.routes.intelligence import router as intelligence_router
from app.api.routes.library import router as library_router
from app.api.routes.recommendations import router as recommendations_router
from app.api.routes.listener import router as listener_router
from app.api.routes.lyrics import router as lyrics_router
from app.api.routes.devices import router as devices_router
from app.api.routes.playback import router as playback_router
from app.api.routes.smart_playlists import router as smart_playlists_router
from app.api.routes.statistics import router as statistics_router

from app.core.config import settings

from app.core.errors import (
    CloudTuneError,
    cloudtune_error_handler,
)

from app.core.logging import setup_logging


setup_logging()

logger = logging.getLogger("cloudtune")
request_logger = logging.getLogger("cloudtune.requests")
_REQUEST_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")


app = FastAPI(
    title=settings.app_name,
    description="Personal cloud music streaming platform",
    version=settings.app_version,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# ============================================================
# CORS
# ============================================================

allowed_origins = [
    origin.strip().rstrip("/")
    for origin in settings.cors_origins.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.middleware("http")
async def correlate_and_log_requests(request: Request, call_next):
    # Nginx overwrites this header with its own $request_id. Validate its
    # format before trusting it; direct API calls get a server-generated ID.
    supplied_request_id = request.headers.get("x-request-id", "")
    request_id = (
        supplied_request_id
        if _REQUEST_ID_PATTERN.fullmatch(supplied_request_id)
        else uuid4().hex
    )
    request.state.request_id = request_id
    started_at = perf_counter()

    try:
        response = await call_next(request)
    except Exception:
        route = getattr(request.scope.get("route"), "path", "<pre-routing>")
        duration_ms = (perf_counter() - started_at) * 1000
        # Do not attach exception text: provider errors can contain connection
        # details. The server's error handler still records the traceback.
        request_logger.error(
            "request failed request_id=%s method=%s route=%s duration_ms=%.2f",
            request_id,
            request.method,
            route,
            duration_ms,
        )
        raise

    route = getattr(request.scope.get("route"), "path", "<pre-routing>")
    duration_ms = (perf_counter() - started_at) * 1000
    response.headers["X-Request-ID"] = request_id
    request_logger.info(
        "request completed request_id=%s method=%s route=%s status_code=%d duration_ms=%.2f",
        request_id,
        request.method,
        route,
        response.status_code,
        duration_ms,
    )
    return response


@app.middleware("http")
async def protect_cookie_authenticated_mutations(request: Request, call_next):
    # SameSite=Strict is the first CSRF layer. Check Origin too for browser
    # requests authenticated by the HttpOnly cookie. Bearer-authenticated API
    # clients (e.g. explicit scripts) keep their normal API workflow.
    unsafe_method = request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}
    has_cookie_session = bool(request.cookies.get(ACCESS_TOKEN_COOKIE))
    has_explicit_bearer = request.headers.get("authorization", "").lower().startswith("bearer ")
    if unsafe_method and has_cookie_session and not has_explicit_bearer:
        origin = (request.headers.get("origin") or "").rstrip("/")
        same_api_origin = str(request.base_url).rstrip("/")
        if not origin or (origin not in allowed_origins and origin != same_api_origin):
            return JSONResponse(
                status_code=403,
                content={"detail": "Request origin is not allowed for cookie-authenticated changes."},
            )
    return await call_next(request)


# ============================================================
# ERROR HANDLER
# ============================================================

app.add_exception_handler(
    CloudTuneError,
    cloudtune_error_handler,
)


# ============================================================
# ROUTES
# ============================================================

app.include_router(health_router)
app.include_router(health_readiness_router)
app.include_router(security_router)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(songs_router)
app.include_router(intelligence_router)
app.include_router(library_router)
app.include_router(recommendations_router)
app.include_router(listener_router)
app.include_router(lyrics_router)
app.include_router(devices_router)
app.include_router(playback_router)
app.include_router(smart_playlists_router)
app.include_router(statistics_router)


# ============================================================
# ROOT
# ============================================================

@app.get("/")
def root():
    logger.info(
        "Root endpoint requested"
    )

    return {
        "name": "CloudTune",
        "status": "alive",
        "message": "🎵 CloudTune backend is alive!",
    }