import re

from pydantic import BaseModel, EmailStr, Field, field_validator


DEVICE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{12,64}$")


class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str


class UserLogin(BaseModel):
    username: str
    password: str
    device_id: str | None = Field(default=None, min_length=12, max_length=64)
    device_name: str | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("device_id")
    @classmethod
    def validate_device_id(cls, value: str | None) -> str | None:
        if value is not None and not DEVICE_ID_PATTERN.fullmatch(value):
            raise ValueError("Invalid browser identity")
        return value

    @field_validator("device_name")
    @classmethod
    def clean_device_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())[:100]
        if not cleaned:
            raise ValueError("Device name cannot be blank")
        return cleaned


class UserResponse(BaseModel):
    id: int
    username: str
    email: EmailStr

    class Config:
        from_attributes = True


class UsernameUpdate(BaseModel):
    username: str = Field(min_length=3, max_length=32)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        value = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", value):
            raise ValueError(
                "Username must be 3-32 characters and contain only "
                "letters, numbers, dots, underscores or hyphens."
            )
        return value
