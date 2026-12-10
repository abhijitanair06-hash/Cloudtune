from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_db
from app.models.auth_session import UserAuthSession


ALGORITHM = "HS256"
AUTH_SESSION_DAYS = 30
AUTH_SESSION_MAX_AGE_SECONDS = AUTH_SESSION_DAYS * 24 * 60 * 60
AUTH_SESSION_TOUCH_INTERVAL = timedelta(minutes=5)
ACCESS_TOKEN_COOKIE = "cloudtune_access_token"

# Bearer tokens remain supported for API clients and Swagger. The browser app
# uses an HttpOnly cookie so JavaScript cannot read or export the JWT.
security = HTTPBearer(auto_error=False)


def create_access_token(data: dict, expires_at: datetime | None = None) -> str:
    to_encode = data.copy()
    expire = expires_at or (datetime.now(timezone.utc) + timedelta(days=AUTH_SESSION_DAYS))
    to_encode.update({"exp": expire})
    return jwt.encode(
        to_encode,
        settings.jwt_secret_key,
        algorithm=ALGORITHM,
    )


def _utc(value: datetime) -> datetime:
    # SQLite may return naive datetimes in unit tests; production PostgreSQL is tz-aware.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def session_is_active(session: UserAuthSession | None, now: datetime | None = None) -> bool:
    if session is None or session.revoked_at is not None or session.expires_at is None:
        return False
    current_time = now or datetime.now(timezone.utc)
    return _utc(session.expires_at) > current_time


def _unauthorized(detail: str = "Invalid or expired authentication session") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: AsyncSession = Depends(get_db),
):
    token = (
        credentials.credentials
        if credentials is not None
        else request.cookies.get(ACCESS_TOKEN_COOKIE)
    )
    if not token:
        raise _unauthorized("Authentication required")

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[ALGORITHM],
        )
        user_id = int(payload.get("sub"))
        username = payload.get("username")
        session_id = payload.get("sid")
    except (JWTError, TypeError, ValueError):
        raise _unauthorized()

    if not username or not session_id:
        # Stateless legacy tokens are deliberately rejected; login again to
        # create a revocable database-backed session.
        raise _unauthorized("Please sign in again to establish a secure session")

    result = await db.execute(
        select(UserAuthSession).where(
            UserAuthSession.session_id == str(session_id),
            UserAuthSession.user_id == user_id,
        )
    )
    auth_session = result.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if not session_is_active(auth_session, now):
        raise _unauthorized("This CloudTune session has been signed out or expired")

    # Update activity at most once every five minutes to avoid a write per API call.
    last_seen = getattr(auth_session, "last_seen_at", None)
    if last_seen is None or now - _utc(last_seen) >= AUTH_SESSION_TOUCH_INTERVAL:
        auth_session.last_seen_at = now
        await db.commit()

    return {
        "user_id": user_id,
        "username": username,
        "session_id": str(session_id),
    }
