"""FastAPI authentication and server-side RBAC dependencies (SDD §4.2, §13.1, NFR-002)."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.core.time import utc_now
from app.db.session import get_db
from app.modules.identity.models import PermissionCode, RefreshSession, User, UserRole
from app.modules.identity.security import decode_token
from app.modules.identity.service import get_effective_permissions, temporary_credential_expired

_bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description=(
        "Paste the JWT `access_token` returned by `POST /api/v1/auth/login`, "
        "`POST /api/v1/auth/register`, or `POST /api/v1/auth/bootstrap-owner`."
    ),
)


@dataclass(frozen=True)
class AuthContext:
    user: User
    session_id: uuid.UUID
    permissions: frozenset[PermissionCode]

    @property
    def is_owner(self) -> bool:
        return self.user.role == UserRole.OWNER

    def has_permission(self, permission: PermissionCode) -> bool:
        return self.is_owner or permission in self.permissions


def resolve_auth_context(
    credentials: HTTPAuthorizationCredentials | None,
    db: Session,
    settings: Settings,
    *,
    allow_password_change_pending: bool = False,
) -> AuthContext:
    """Validate Bearer JWT, confirm backing session is active, and load user permissions."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Authentication token is required.",
            status.HTTP_401_UNAUTHORIZED,
        )

    try:
        payload = decode_token(credentials.credentials, settings, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Invalid or expired authentication token.",
            status.HTTP_401_UNAUTHORIZED,
        ) from exc

    session = db.get(RefreshSession, session_id)
    if (
        session is None
        or session.user_id != user_id
        or session.revoked_at is not None
        or session.expires_at <= utc_now()
    ):
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Session is no longer active. Please sign in again.",
            status.HTTP_401_UNAUTHORIZED,
        )

    user = db.scalar(select(User).options(selectinload(User.permissions)).where(User.id == user_id))
    if user is None:
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Account not found.",
            status.HTTP_401_UNAUTHORIZED,
        )
    if not user.is_active:
        raise AppError(
            ErrorCode.ACCOUNT_DISABLED,
            "This account has been deactivated. Contact the business owner.",
            status.HTTP_403_FORBIDDEN,
        )
    if user.must_change_password:
        if temporary_credential_expired(user):
            raise AppError(
                ErrorCode.TEMPORARY_PASSWORD_EXPIRED,
                "The temporary password has expired. "
                "Ask the business owner to reset your password.",
                status.HTTP_403_FORBIDDEN,
            )
        if not allow_password_change_pending:
            raise AppError(
                ErrorCode.PASSWORD_CHANGE_REQUIRED,
                "You must change your temporary password before continuing.",
                status.HTTP_403_FORBIDDEN,
            )

    return AuthContext(
        user=user,
        session_id=session_id,
        permissions=frozenset(get_effective_permissions(user)),
    )


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Authenticate requests; blocks accounts pending a mandatory password change."""
    return resolve_auth_context(credentials, db, settings)


def get_auth_context_allow_password_change(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Authenticate requests allowed before a temporary password is changed
    (e.g. change-password, logout, me)."""
    return resolve_auth_context(credentials, db, settings, allow_password_change_pending=True)


def get_current_user(auth: AuthContext = Depends(get_auth_context)) -> User:
    return auth.user


def require_owner(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
    """Restrict an endpoint strictly to the business owner."""
    if not auth.is_owner:
        raise AppError(
            ErrorCode.PERMISSION_DENIED,
            "Owner access is required for this action.",
            status.HTTP_403_FORBIDDEN,
        )
    return auth


def require_permission(permission: PermissionCode) -> Callable[..., AuthContext]:
    """Enforce a specific employee capability server-side (owners always pass)."""

    def _checker(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if not auth.has_permission(permission):
            raise AppError(
                ErrorCode.PERMISSION_DENIED,
                f"Missing required permission: {permission.value}.",
                status.HTTP_403_FORBIDDEN,
            )
        return auth

    return _checker


def require_any_permission(*permissions: PermissionCode) -> Callable[..., AuthContext]:
    """Allow owners or employees granted at least one of the listed capabilities."""

    def _checker(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if not any(auth.has_permission(permission) for permission in permissions):
            allowed = ", ".join(permission.value for permission in permissions)
            raise AppError(
                ErrorCode.PERMISSION_DENIED,
                f"Missing required permission. One of these is required: {allowed}.",
                status.HTTP_403_FORBIDDEN,
            )
        return auth

    return _checker


def verify_reauth_token(
    x_reauth_token: str | None,
    *,
    auth: AuthContext,
    settings: Settings,
) -> None:
    """Validate a short-lived X-Reauth-Token matching the current user/session (SDD §4.3)."""
    if not x_reauth_token:
        raise AppError(
            ErrorCode.REAUTH_REQUIRED,
            "Re-authentication is required for this sensitive action.",
            status.HTTP_403_FORBIDDEN,
        )
    try:
        payload = decode_token(x_reauth_token, settings, expected_type="reauth")
        if payload["sub"] != str(auth.user.id) or payload["sid"] != str(auth.session_id):
            raise jwt.InvalidTokenError("Reauth token does not match current session.")
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AppError(
            ErrorCode.REAUTH_REQUIRED,
            "Re-authentication token is invalid or expired.",
            status.HTTP_403_FORBIDDEN,
        ) from exc


def require_reauth(
    x_reauth_token: str | None = Header(default=None, alias="X-Reauth-Token"),
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Require a valid short-lived X-Reauth-Token matching the current user/session (SDD §4.3)."""
    verify_reauth_token(x_reauth_token, auth=auth, settings=settings)
    return auth
