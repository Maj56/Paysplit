from datetime import datetime
from uuid import UUID

from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    ConfigDict
)


class AuthBaseSchema(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True
    )


class RegisterRequest(AuthBaseSchema):
    email: EmailStr
    password: str = Field(
        min_length=8,
        max_length=128
    )


class RegisterResponse(AuthBaseSchema):
    message: str
    user_id: UUID
    email: EmailStr
    email_verified: bool


class EmailOTPVerifyRequest(AuthBaseSchema):
    email: EmailStr
    otp: str = Field(
        min_length=6,
        max_length=6,
        pattern=r"^[0-9]{6}$"
    )


class EmailOTPResendRequest(AuthBaseSchema):
    email: EmailStr


class EmailOTPResponse(AuthBaseSchema):
    message: str


class PasswordResetRequest(AuthBaseSchema):
    email: EmailStr


class PasswordResetConfirmRequest(AuthBaseSchema):
    email: EmailStr

    otp: str = Field(
        min_length=6,
        max_length=6,
        pattern=r"^[0-9]{6}$"
    )

    new_password: str = Field(
        min_length=8,
        max_length=128
    )


class UserResponse(AuthBaseSchema):
    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True
    )

    id: UUID
    email: EmailStr
    is_email_verified: bool
    full_name: str | None
    kyc_status: str
    is_active: bool
    created_at: datetime


class LoginRequest(AuthBaseSchema):
    email: EmailStr
    password: str = Field(
        min_length=8,
        max_length=128
    )


class TokenResponse(AuthBaseSchema):
    access_token: str
    token_type: str