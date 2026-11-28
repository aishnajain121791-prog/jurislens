"""Pydantic schemas for authentication, 2FA, and user profiles."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    """Payload to register a new user account."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class LoginRequest(BaseModel):
    """Payload to authenticate an existing user."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, min_length=6, max_length=12)


class ForgotPasswordRequest(BaseModel):
    """Payload to initiate a password reset email."""

    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Payload to complete a password reset using a single-use token."""

    token: str = Field(min_length=10, max_length=256)
    new_password: str = Field(min_length=1, max_length=128)


class VerifyEmailRequest(BaseModel):
    """Payload to verify a user's email address."""

    token: str = Field(min_length=10, max_length=256)


class TwoFactorVerifyRequest(BaseModel):
    """Payload containing a 6-digit TOTP verification code."""

    code: str = Field(min_length=6, max_length=12)


class TwoFactorDisableRequest(BaseModel):
    """Payload to disable TOTP 2FA after verifying password and current code."""

    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=12)


class UserResponse(BaseModel):
    """Public user profile returned to authenticated clients."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    is_verified: bool
    is_2fa_enabled: bool
    created_at: datetime


class AuthResponse(BaseModel):
    """Response returned on successful authentication or registration."""

    user: UserResponse
    message: str


class MessageResponse(BaseModel):
    """Generic status message response."""

    message: str


class TwoFactorSetupResponse(BaseModel):
    """Response returned when initializing TOTP two-factor setup."""

    secret: str
    provisioning_uri: str


class AdminOverviewResponse(BaseModel):
    """Real database counts exposed only to admin users."""

    total_users: int
    active_sessions: int
