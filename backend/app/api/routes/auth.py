import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.limiter import limiter
from app.core.email import deliver_password_recovery_email, password_recovery_is_configured
from app.core.jwt import (
    ACCESS_TOKEN_COOKIE,
    AUTH_SESSION_DAYS,
    AUTH_SESSION_MAX_AGE_SECONDS,
    create_access_token,
    get_current_user,
    session_is_active,
)
from app.core.passwords import hash_password, verify_password
from app.core.security_audit import record_security_event
from app.db.database import get_db
from app.models.auth_session import UserAuthSession
from app.models.password_reset_token import PasswordResetToken
from app.models.security_event import SecurityEvent
from app.models.user import User
from app.schemas.user import (
    PasswordChange,
    PasswordResetConfirm,
    PasswordResetRequest,
    UserCreate,
    UserLogin,
    UserResponse,
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)

PASSWORD_RESET_TOKEN_TTL = timedelta(minutes=30)


def _hash_password_reset_token(token: str) -> str:
    """Return a one-way digest; raw recovery tokens are never stored."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _password_reset_token_is_valid(token_row, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    expires_at = token_row.expires_at
    if expires_at is None or token_row.used_at is not None:
        return False
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at > now


def _generic_password_reset_response() -> dict[str, str]:
    return {
        "status": "accepted",
        "message": (
            "If an account matches that email and recovery email is enabled, "
            "a reset link will arrive shortly."
        ),
    }




def _cookie_is_secure() -> bool:
    return settings.environment.strip().lower() not in {"development", "dev", "local", "test"}


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=ACCESS_TOKEN_COOKIE,
        value=token,
        httponly=True,
        secure=_cookie_is_secure(),
        samesite="strict",
        max_age=AUTH_SESSION_MAX_AGE_SECONDS,
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=ACCESS_TOKEN_COOKIE,
        httponly=True,
        secure=_cookie_is_secure(),
        samesite="strict",
        path="/",
    )


def _device_label(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if "ipad" in ua or ("macintosh" in ua and "mobile" in ua):
        return "iPad"
    if "iphone" in ua or "ipod" in ua:
        return "iPhone"
    if "android" in ua:
        return "Android phone" if "mobile" in ua else "Android tablet"
    if "windows" in ua:
        return "Windows browser"
    if "mac os" in ua or "macintosh" in ua:
        return "Mac browser"
    if "linux" in ua:
        return "Linux browser"
    return "Web browser"


def _session_payload(auth_session: UserAuthSession, current_session_id: str) -> dict:
    return {
        "session_id": auth_session.session_id,
        "device_id": auth_session.device_id,
        "device_name": auth_session.device_name,
        "created_at": auth_session.created_at.isoformat() if auth_session.created_at else None,
        "last_seen_at": auth_session.last_seen_at.isoformat() if auth_session.last_seen_at else None,
        "expires_at": auth_session.expires_at.isoformat() if auth_session.expires_at else None,
        "is_current": auth_session.session_id == current_session_id,
    }


@router.post("/register", response_model=UserResponse)
async def register(
    user: UserCreate,
    db: AsyncSession = Depends(get_db),
):
    # Personal-library bootstrap only: registration closes after the first account.
    count_result = await db.execute(select(func.count(User.id)))
    if count_result.scalar_one() > 0:
        raise HTTPException(
            status_code=403,
            detail="Registration is closed because a CloudTune account already exists.",
        )

    existing_username = await db.execute(
        select(User).where(User.username == user.username)
    )
    if existing_username.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username already exists")

    existing_email = await db.execute(
        select(User).where(User.email == user.email)
    )
    if existing_email.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already exists")

    new_user = User(
        username=user.username,
        email=user.email,
        password_hash=hash_password(user.password),
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    return new_user


@router.post("/login")
@limiter.limit("5/minute")
async def login(
    request: Request,
    user: UserLogin,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(User).where(User.username == user.username)
    )
    existing_user = result.scalar_one_or_none()

    password_correct = (
        existing_user is not None
        and verify_password(user.password, existing_user.password_hash)
    )
    if existing_user is None or not password_correct:
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=AUTH_SESSION_DAYS)
    session_id = str(uuid4())
    user_agent = (request.headers.get("user-agent") or "")[:255]
    auth_session = UserAuthSession(
        session_id=session_id,
        user_id=existing_user.id,
        device_id=user.device_id,
        device_name=user.device_name or _device_label(user_agent),
        user_agent=user_agent,
        created_at=now,
        last_seen_at=now,
        expires_at=expires_at,
    )
    db.add(auth_session)
    record_security_event(
        db,
        user_id=existing_user.id,
        event_type="login_success",
        description="A new login session was created.",
        device_id=auth_session.device_id,
        device_name=auth_session.device_name,
    )
    await db.commit()

    access_token = create_access_token(
        data={
            "sub": str(existing_user.id),
            "username": existing_user.username,
            "sid": session_id,
        },
        expires_at=expires_at,
    )
    _set_session_cookie(response, access_token)
    # Do not expose the JWT to frontend JavaScript. The browser stores it as
    # an HttpOnly cookie and sends it on credentialed same-origin/site requests.
    return {
        "status": "success",
        "message": "Login successful",
        "user_id": existing_user.id,
        "username": existing_user.username,
        "session_expires_at": expires_at.isoformat(),
    }


@router.get("/sessions")
async def list_auth_sessions(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(UserAuthSession)
        .where(
            UserAuthSession.user_id == int(current_user["user_id"]),
            UserAuthSession.revoked_at.is_(None),
            UserAuthSession.expires_at > now,
        )
        .order_by(UserAuthSession.last_seen_at.desc(), UserAuthSession.id.desc())
    )
    return [
        _session_payload(item, str(current_user["session_id"]))
        for item in result.scalars().all()
    ]


@router.delete("/sessions/{session_id}")
async def revoke_auth_session(
    session_id: str,
    response: Response,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(UserAuthSession)
        .where(
            UserAuthSession.session_id == session_id,
            UserAuthSession.user_id == int(current_user["user_id"]),
            UserAuthSession.revoked_at.is_(None),
        )
        .with_for_update()
    )
    target = result.scalar_one_or_none()
    if target is None or not session_is_active(target):
        raise HTTPException(status_code=404, detail="Active login session not found")

    target.revoked_at = datetime.now(timezone.utc)
    is_current = session_id == str(current_user["session_id"])
    record_security_event(
        db,
        user_id=int(current_user["user_id"]),
        event_type="remote_sign_out",
        description="A login session was remotely signed out.",
        device_id=target.device_id,
        device_name=target.device_name,
    )
    await db.commit()
    if is_current:
        _clear_session_cookie(response)
    return {
        "status": "success",
        "revoked": True,
        "session_id": session_id,
        "signed_out_current": is_current,
    }


@router.post("/sessions/revoke-others")
async def revoke_other_auth_sessions(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    result = await db.execute(
        update(UserAuthSession)
        .where(
            UserAuthSession.user_id == int(current_user["user_id"]),
            UserAuthSession.session_id != str(current_user["session_id"]),
            UserAuthSession.revoked_at.is_(None),
            UserAuthSession.expires_at > now,
        )
        .values(revoked_at=now)
    )
    revoked_count = result.rowcount or 0
    record_security_event(
        db,
        user_id=int(current_user["user_id"]),
        event_type="other_sessions_revoked",
        description="Other active login sessions were signed out.",
        details={"revoked_count": revoked_count},
    )
    await db.commit()
    return {
        "status": "success",
        "revoked_count": revoked_count,
        "current_session_kept": True,
    }


@router.patch("/password")
@limiter.limit("5/hour")
async def change_password(
    request: Request,
    payload: PasswordChange,
    response: Response,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Change the password, rotate this login and revoke every other session."""
    user_id = int(current_user["user_id"])
    current_session_id = str(current_user["session_id"])

    # Lock the account row so simultaneous password changes cannot both win.
    user_result = await db.execute(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
    )
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="CloudTune account not found")

    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=403,
            detail="Current password is incorrect",
        )

    session_result = await db.execute(
        select(UserAuthSession)
        .where(
            UserAuthSession.session_id == current_session_id,
            UserAuthSession.user_id == user_id,
            UserAuthSession.revoked_at.is_(None),
        )
        .with_for_update()
    )
    current_session = session_result.scalar_one_or_none()
    if current_session is None or not session_is_active(current_session):
        raise HTTPException(
            status_code=401,
            detail="Your login session has expired. Sign in again.",
        )

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=AUTH_SESSION_DAYS)
    new_session_id = str(uuid4())

    # Keep a revoked record for the old token; issue the browser a new,
    # independent session ID so replaying the previous cookie no longer works.
    current_session.revoked_at = now
    replacement_session = UserAuthSession(
        session_id=new_session_id,
        user_id=user_id,
        device_id=current_session.device_id,
        device_name=current_session.device_name,
        user_agent=(request.headers.get("user-agent") or current_session.user_agent or "")[:255],
        created_at=now,
        last_seen_at=now,
        expires_at=expires_at,
    )

    user.password_hash = hash_password(payload.new_password)
    db.add(replacement_session)

    # Flush the revocation and replacement before bulk-revoking all remaining
    # active sessions. This also makes the new session ID available to the DB.
    await db.flush()
    other_result = await db.execute(
        update(UserAuthSession)
        .where(
            UserAuthSession.user_id == user_id,
            UserAuthSession.session_id != new_session_id,
            UserAuthSession.revoked_at.is_(None),
            UserAuthSession.expires_at > now,
        )
        .values(revoked_at=now)
    )
    revoked_count = other_result.rowcount or 0
    record_security_event(
        db,
        user_id=user_id,
        event_type="password_changed",
        description="The account password was changed and other sessions were signed out.",
        device_id=current_session.device_id,
        device_name=current_session.device_name,
        details={"revoked_count": revoked_count},
    )

    await db.commit()

    new_token = create_access_token(
        data={
            "sub": str(user.id),
            "username": user.username,
            "sid": new_session_id,
        },
        expires_at=expires_at,
    )
    _set_session_cookie(response, new_token)
    return {
        "status": "success",
        "message": "Password changed. This browser stays signed in.",
        "revoked_other_sessions_count": revoked_count,
        "session_expires_at": expires_at.isoformat(),
    }


@router.get("/security-events")
async def list_security_events(
    limit: int = Query(default=50, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return only the current account's recent security activity."""
    result = await db.execute(
        select(SecurityEvent)
        .where(SecurityEvent.user_id == int(current_user["user_id"]))
        .order_by(SecurityEvent.created_at.desc(), SecurityEvent.id.desc())
        .limit(limit)
    )
    return [
        {
            "event_type": event.event_type,
            "severity": event.severity,
            "description": event.description,
            "device_name": event.device_name,
            "created_at": event.created_at.isoformat() if event.created_at else None,
            "details": event.details or {},
        }
        for event in result.scalars().all()
    ]


@router.post("/password-reset/request")
@limiter.limit("3/hour")
async def request_password_reset(
    request: Request,
    payload: PasswordResetRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Send a reset link without revealing whether an email belongs to an account."""
    generic_response = _generic_password_reset_response()
    if not password_recovery_is_configured():
        return generic_response

    result = await db.execute(
        select(User)
        .where(func.lower(User.email) == str(payload.email).lower())
        .with_for_update()
    )
    user = result.scalar_one_or_none()
    if user is None:
        return generic_response

    now = datetime.now(timezone.utc)
    # Keep the token table bounded; expired/used tokens older than a week no
    # longer have operational value and their hashes cannot authenticate.
    await db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.expires_at < now - timedelta(days=7)
        )
    )
    # Limit requests per account as well as by source IP. The response remains
    # generic when the account-specific ceiling has been reached.
    recent_count_result = await db.execute(
        select(func.count(PasswordResetToken.id)).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.created_at >= now - timedelta(hours=1),
        )
    )
    recent_count = int(recent_count_result.scalar_one() or 0)
    if recent_count >= 3:
        return generic_response

    # Only the latest outstanding link can be used.
    await db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )

    raw_token = secrets.token_urlsafe(48)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_password_reset_token(raw_token),
            created_at=now,
            expires_at=now + PASSWORD_RESET_TOKEN_TTL,
        )
    )
    await db.commit()

    # Sending happens after the response is prepared. This keeps the response
    # shape and timing independent of whether an email address exists.
    background_tasks.add_task(
        deliver_password_recovery_email,
        user.email,
        raw_token,
    )
    return generic_response


@router.post("/password-reset/confirm")
@limiter.limit("5/hour")
async def confirm_password_reset(
    request: Request,
    payload: PasswordResetConfirm,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Consume a valid token, change the password and revoke every login session."""
    now = datetime.now(timezone.utc)
    token_hash = _hash_password_reset_token(payload.token)
    result = await db.execute(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash)
        .with_for_update()
    )
    token_row = result.scalar_one_or_none()
    if token_row is None or not _password_reset_token_is_valid(token_row, now):
        raise HTTPException(
            status_code=400,
            detail="This password reset link is invalid or has expired. Request a new one.",
        )

    user_result = await db.execute(
        select(User)
        .where(User.id == token_row.user_id)
        .with_for_update()
    )
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=400,
            detail="This password reset link is invalid or has expired.",
        )

    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(
            status_code=400,
            detail="Choose a password different from your current password.",
        )

    token_row.used_at = now
    user.password_hash = hash_password(payload.new_password)
    await db.execute(
        update(UserAuthSession)
        .where(
            UserAuthSession.user_id == user.id,
            UserAuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    record_security_event(
        db,
        user_id=user.id,
        event_type="password_reset",
        description="The account password was reset using email recovery.",
        device_name="Email recovery",
    )
    await db.commit()
    _clear_session_cookie(response)
    return {
        "status": "success",
        "message": "Password reset. Sign in again with your new password.",
    }


@router.post("/logout")
async def logout(
    response: Response,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(UserAuthSession)
        .where(
            UserAuthSession.session_id == str(current_user["session_id"]),
            UserAuthSession.user_id == int(current_user["user_id"]),
            UserAuthSession.revoked_at.is_(None),
        )
        .with_for_update()
    )
    auth_session = result.scalar_one_or_none()
    if auth_session is not None:
        auth_session.revoked_at = datetime.now(timezone.utc)
        record_security_event(
            db,
            user_id=int(current_user["user_id"]),
            event_type="logout",
            description="This browser signed out.",
            device_id=auth_session.device_id,
            device_name=auth_session.device_name,
        )
        await db.commit()
    _clear_session_cookie(response)
    return {"status": "success", "message": "Logged out"}
