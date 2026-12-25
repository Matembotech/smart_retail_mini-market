"""Pydantic schemas for authentication, user profiles, and employee permissions."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.modules.identity.models import PermissionCode, UserRole
from app.modules.identity.security import normalize_email, normalize_phone, normalize_username

_MIN_PASSWORD_LENGTH = 8
_MAX_PASSWORD_LENGTH = 128


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str | None = None
    phone: str | None = None
    username: str | None = None
    role: UserRole
    is_active: bool
    account_status: Literal["active", "disabled"] = "active"
    is_owner: bool
    permissions: list[PermissionCode]
    created_by_user_id: uuid.UUID | None = None
    last_login_at: datetime | None = None
    must_change_password: bool = False
    temporary_password_expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary


class ReauthResponse(BaseModel):
    reauth_token: str
    expires_in: int


class BootstrapOwnerRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    username: str | None = Field(default=None, max_length=64)
    password: str = Field(min_length=_MIN_PASSWORD_LENGTH, max_length=_MAX_PASSWORD_LENGTH)
    device_info: str | None = Field(default=None, max_length=255)

    @field_validator("email", mode="after")
    @classmethod
    def _clean_email(cls, value: EmailStr | None) -> str | None:
        return normalize_email(str(value)) if value is not None else None

    @field_validator("phone", mode="after")
    @classmethod
    def _clean_phone(cls, value: str | None) -> str | None:
        return normalize_phone(value) if value is not None else None

    @field_validator("username", mode="after")
    @classmethod
    def _clean_username(cls, value: str | None) -> str | None:
        return normalize_username(value) if value is not None else None

    @model_validator(mode="after")
    def _require_identifier(self) -> "BootstrapOwnerRequest":
        if not self.email and not self.phone and not self.username:
            raise ValueError("Provide at least an email address, a phone number, or a username.")
        return self


class RegisterRequest(BootstrapOwnerRequest):
    """Public self-registration payload for the initial business owner account."""


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "identifier": "cashier1",
                "password": "TempPass123!@#",
                "device_info": "Swagger UI",
            }
        }
    )

    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=_MAX_PASSWORD_LENGTH)
    device_info: str | None = Field(default=None, max_length=255)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=256)
    device_info: str | None = Field(default=None, max_length=255)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=256)
    all_sessions: bool = False


class ReauthenticateRequest(BaseModel):
    password: str = Field(min_length=1, max_length=_MAX_PASSWORD_LENGTH)


class CreateEmployeeRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "full_name": "Cashier One",
                "username": "cashier1",
                "permissions": ["view_products", "process_pos_sales"],
                "reason": "New shop assistant",
            }
        }
    )

    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    username: str | None = Field(default=None, max_length=64)
    password: str | None = Field(
        default=None, min_length=_MIN_PASSWORD_LENGTH, max_length=_MAX_PASSWORD_LENGTH
    )
    permissions: list[PermissionCode] = Field(default_factory=list)
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("email", mode="after")
    @classmethod
    def _clean_email(cls, value: EmailStr | None) -> str | None:
        return normalize_email(str(value)) if value is not None else None

    @field_validator("phone", mode="after")
    @classmethod
    def _clean_phone(cls, value: str | None) -> str | None:
        return normalize_phone(value) if value is not None else None

    @field_validator("username", mode="after")
    @classmethod
    def _clean_username(cls, value: str | None) -> str | None:
        return normalize_username(value) if value is not None else None

    @model_validator(mode="after")
    def _require_identifier(self) -> "CreateEmployeeRequest":
        if not self.email and not self.phone and not self.username:
            raise ValueError("Provide at least an email address, a phone number, or a username.")
        return self


class UpdateEmployeeRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    username: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("email", mode="after")
    @classmethod
    def _clean_email(cls, value: EmailStr | None) -> str | None:
        return normalize_email(str(value)) if value is not None else None

    @field_validator("phone", mode="after")
    @classmethod
    def _clean_phone(cls, value: str | None) -> str | None:
        return normalize_phone(value) if value is not None else None

    @field_validator("username", mode="after")
    @classmethod
    def _clean_username(cls, value: str | None) -> str | None:
        return normalize_username(value) if value is not None else None


class SetPermissionsRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "permissions": ["view_products", "process_pos_sales", "apply_discount"],
                "reason": "Allow cashier to apply approved discounts",
            }
        }
    )

    permissions: list[PermissionCode]
    reason: str | None = Field(default=None, max_length=255)


class DeleteEmployeeResponse(BaseModel):
    message: str
    employee_id: uuid.UUID
    revoked_sessions: int
    deleted_permissions: int


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "reason": "Lost temporary password - issue a new one",
            }
        }
    )

    new_password: str | None = Field(
        default=None, min_length=_MIN_PASSWORD_LENGTH, max_length=_MAX_PASSWORD_LENGTH
    )
    reason: str | None = Field(default=None, max_length=255)


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "current_password": "TempPass123!@#",
                "new_password": "StrongNewPass123!",
                "device_info": "Swagger UI",
            }
        }
    )

    current_password: str = Field(min_length=1, max_length=_MAX_PASSWORD_LENGTH)
    new_password: str = Field(min_length=_MIN_PASSWORD_LENGTH, max_length=_MAX_PASSWORD_LENGTH)
    device_info: str | None = Field(default=None, max_length=255)


class TemporaryCredentialStatusResponse(BaseModel):
    employee_id: uuid.UUID
    status: Literal["none", "pending", "expired"]
    must_change_password: bool
    temporary_password_expires_at: datetime | None = None


class ExpireTemporaryCredentialResponse(BaseModel):
    message: str
    employee_id: uuid.UUID
    status: Literal["expired"] = "expired"
    revoked_sessions: int
    temporary_password_expires_at: datetime


class CredentialsNotificationInfo(BaseModel):
    """Delivery metadata for the employee's login-details notification (never the secret)."""

    notification_id: uuid.UUID | None = None
    channel: Literal["email", "in_app"] | None = None
    status: Literal["pending", "sent", "failed"] | None = None
    recipient_email: str | None = None
    delivery_mode: Literal["outbox", "smtp"] | None = None


class EmployeeCreatedResponse(UserSummary):
    temporary_password: str | None = None
    credentials_notification: CredentialsNotificationInfo | None = None


class ResetPasswordResponse(BaseModel):
    message: str
    revoked_sessions: int
    must_change_password: bool
    temporary_password: str | None = None
    temporary_password_expires_at: datetime | None = None
    credentials_notification: CredentialsNotificationInfo | None = None


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action: str
    entity_type: str
    entity_id: str | None = None
    before_data: dict[str, Any] | None = None
    after_data: dict[str, Any] | None = None
    reason: str | None = None
    correlation_id: str | None = None
    created_at: datetime


class MessageResponse(BaseModel):
    message: str
