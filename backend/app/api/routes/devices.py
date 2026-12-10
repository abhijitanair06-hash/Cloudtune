from datetime import datetime, timezone
import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.jwt import get_current_user
from app.core.security_audit import record_security_event
from app.db.database import get_db
from app.models.auth_session import UserAuthSession
from app.models.playback_state import PlaybackState
from app.models.user_device import UserDevice


router = APIRouter(prefix="/api/devices", tags=["Device Inventory"])
DEVICE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{12,64}$")


class DeviceRegister(BaseModel):
    device_id: str = Field(min_length=12, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    device_name: str = Field(default="CloudTune device", min_length=1, max_length=100)
    platform: str = Field(default="web", min_length=2, max_length=32)

    @field_validator("device_name")
    @classmethod
    def clean_device_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())[:100]
        if not cleaned:
            raise ValueError("Device name cannot be blank")
        return cleaned

    @field_validator("platform")
    @classmethod
    def clean_platform(cls, value: str) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9 _-]", "", value.lower()).strip()[:32]
        return cleaned or "web"


class DeviceRename(BaseModel):
    device_name: str = Field(min_length=1, max_length=100)

    @field_validator("device_name")
    @classmethod
    def clean_device_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())[:100]
        if not cleaned:
            raise ValueError("Device name cannot be blank")
        return cleaned


def _user_id(current_user: dict) -> int:
    return int(current_user["user_id"])


def _device_payload(device: UserDevice) -> dict:
    return {
        "device_id": device.device_id,
        "device_name": device.device_name,
        "platform": device.platform,
        "created_at": device.created_at.isoformat() if device.created_at else None,
        "last_seen_at": device.last_seen_at.isoformat() if device.last_seen_at else None,
    }


async def require_active_device(
    db: AsyncSession,
    user_id: int,
    device_id: str,
) -> UserDevice:
    """Validate a playback-sync identity and touch its last-seen timestamp."""
    if not DEVICE_ID_PATTERN.fullmatch(device_id or ""):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "device_sync_access_revoked",
                "message": "This browser is not registered for playback sync.",
            },
        )

    result = await db.execute(
        select(UserDevice).where(
            UserDevice.user_id == user_id,
            UserDevice.device_id == device_id,
            UserDevice.revoked_at.is_(None),
        )
    )
    device = result.scalar_one_or_none()
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "device_sync_access_revoked",
                "message": "This browser was removed from playback sync. Replace its sync ID to reconnect.",
            },
        )

    device.last_seen_at = datetime.now(timezone.utc)
    return device


@router.get("")
async def list_devices(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(UserDevice)
        .where(
            UserDevice.user_id == _user_id(current_user),
            UserDevice.revoked_at.is_(None),
        )
        .order_by(UserDevice.last_seen_at.desc(), UserDevice.id.desc())
    )
    return [_device_payload(device) for device in result.scalars().all()]


@router.post("/register")
async def register_device(
    payload: DeviceRegister,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_id = _user_id(current_user)
    result = await db.execute(
        select(UserDevice)
        .where(
            UserDevice.user_id == user_id,
            UserDevice.device_id == payload.device_id,
        )
        .with_for_update()
    )
    device = result.scalar_one_or_none()
    is_new_device = device is None
    now = datetime.now(timezone.utc)

    if device is not None and device.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "device_sync_access_revoked",
                "message": "This browser was forgotten. Replace its local sync ID to register it again.",
            },
        )

    if device is None:
        device = UserDevice(
            user_id=user_id,
            device_id=payload.device_id,
            device_name=payload.device_name,
            platform=payload.platform,
            created_at=now,
            last_seen_at=now,
        )
        db.add(device)
    else:
        # Preserve a name the user chose in Device Inventory.
        device.platform = payload.platform
        device.last_seen_at = now

    if is_new_device:
        record_security_event(
            db,
            user_id=user_id,
            event_type="device_registered",
            description="A browser was registered for playback sync.",
            device_id=device.device_id,
            device_name=device.device_name,
        )

    try:
        await db.commit()
    except IntegrityError:
        # Two tabs may try to register a new browser identity at once.
        await db.rollback()
        result = await db.execute(
            select(UserDevice).where(
                UserDevice.user_id == user_id,
                UserDevice.device_id == payload.device_id,
            )
        )
        device = result.scalar_one_or_none()
        if device is None or device.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Device registration changed. Refresh and try again.",
            )
        device.last_seen_at = now
        await db.commit()

    await db.refresh(device)
    return _device_payload(device)


@router.patch("/{device_id}")
async def rename_device(
    device_id: str,
    payload: DeviceRename,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_id = _user_id(current_user)
    result = await db.execute(
        select(UserDevice)
        .where(
            UserDevice.user_id == user_id,
            UserDevice.device_id == device_id,
            UserDevice.revoked_at.is_(None),
        )
        .with_for_update()
    )
    device = result.scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    device.device_name = payload.device_name
    device.last_seen_at = datetime.now(timezone.utc)

    state_result = await db.execute(
        select(PlaybackState)
        .where(
            PlaybackState.user_id == user_id,
            PlaybackState.device_id == device_id,
        )
        .with_for_update()
    )
    state = state_result.scalar_one_or_none()
    if state is not None:
        state.device_name = payload.device_name
        state.version = int(state.version or 1) + 1
        state.updated_at = datetime.now(timezone.utc)

    session_result = await db.execute(
        select(UserAuthSession).where(
            UserAuthSession.user_id == user_id,
            UserAuthSession.device_id == device_id,
            UserAuthSession.revoked_at.is_(None),
        )
    )
    for auth_session in session_result.scalars().all():
        auth_session.device_name = payload.device_name

    record_security_event(
        db,
        user_id=user_id,
        event_type="device_renamed",
        description="A playback-sync browser was renamed.",
        device_id=device.device_id,
        device_name=device.device_name,
    )
    await db.commit()
    await db.refresh(device)
    return _device_payload(device)


@router.delete("/{device_id}")
async def forget_device(
    device_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove a browser from playback sync without claiming to revoke its login."""
    user_id = _user_id(current_user)
    result = await db.execute(
        select(UserDevice)
        .where(
            UserDevice.user_id == user_id,
            UserDevice.device_id == device_id,
        )
        .with_for_update()
    )
    device = result.scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    now = datetime.now(timezone.utc)
    if device.revoked_at is None:
        device.revoked_at = now

    state_result = await db.execute(
        select(PlaybackState)
        .where(PlaybackState.user_id == user_id)
        .with_for_update()
    )
    state = state_result.scalar_one_or_none()
    cleared_playback_state = bool(state is not None and state.device_id == device_id)
    if cleared_playback_state:
        # Do not offer a handoff from a browser the user just forgot.
        await db.delete(state)

    record_security_event(
        db,
        user_id=user_id,
        event_type="device_forgotten",
        severity="warning",
        description="A browser was removed from playback sync.",
        device_id=device.device_id,
        device_name=device.device_name,
        details={"playback_state_cleared": cleared_playback_state},
    )
    await db.commit()
    return {
        "status": "success",
        "device_id": device_id,
        "forgotten": True,
        "playback_state_cleared": cleared_playback_state,
        "scope": "playback_sync_only",
    }
