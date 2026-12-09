"""Pydantic schemas for admin setup, authentication, password recovery, and profile management."""

import re
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.core.security import validate_password_strength
from app.schemas.common import UTCDatetime
from app.schemas.teacher import TeacherOut


class SetupStatusResponse(BaseModel):
    setup_required: bool
    admin_exists: bool


class AdminSetupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, v: str) -> str:
        clean = v.strip()
        if len(clean) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return clean

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        clean = v.strip()
        if not re.match(r"^[a-zA-Z0-9._-]{3,64}$", clean):
            raise ValueError(
                "Username must be 3-64 characters and contain only letters, numbers, dots, underscores, or hyphens."
            )
        return clean

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return validate_password_strength(v)

    @model_validator(mode="after")
    def passwords_match(self) -> "AdminSetupRequest":
        if self.password != self.confirm_password:
            raise ValueError("Confirm Password must match Password.")
        return self


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=4, max_length=128)
    remember_me: bool = False


class TeacherLoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=120, description="Teacher ID or Email")
    password: str = Field(..., min_length=4, max_length=128)
    remember_me: bool = False


class AdminOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: UTCDatetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    role: str = "admin"
    admin: AdminOut


class TeacherTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    role: str = "teacher"
    must_change_password: bool
    teacher: TeacherOut


class AdminProfileUpdate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=4, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        return validate_password_strength(v)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    email_sent: bool
    smtp_configured: bool
    message: str


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        return validate_password_strength(v)

    @model_validator(mode="after")
    def passwords_match(self) -> "ResetPasswordRequest":
        if self.new_password != self.confirm_password:
            raise ValueError("Confirm New Password must match New Password.")
        return self
