"""Authentication, current-user profile, and owner employee management routes (SDD §10.2)."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    get_auth_context_allow_password_change,
    require_owner,
)
from app.modules.identity.rate_limit import login_rate_limiter
from app.modules.identity.schemas import (
    AuditEventResponse,
    AuthTokenResponse,
    BootstrapOwnerRequest,
    ChangePasswordRequest,
    CreateEmployeeRequest,
    CredentialsNotificationInfo,
    DeleteEmployeeResponse,
    EmployeeCreatedResponse,
    ExpireTemporaryCredentialResponse,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    ReauthenticateRequest,
    ReauthResponse,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    ResetPasswordResponse,
    SetPermissionsRequest,
    TemporaryCredentialStatusResponse,
    UpdateEmployeeRequest,
    UserSummary,
)
from app.modules.identity.security import create_reauth_token, verify_password
from app.modules.identity.service import (
    authenticate_user,
    bootstrap_owner,
    build_user_summary,
    change_password,
    create_employee,
    delete_employee,
    expire_temporary_credential,
    get_employee_or_404,
    list_employee_activity,
    list_employees,
    logout_user,
    reset_employee_password,
    rotate_refresh_session,
    set_employee_permissions,
    temporary_credential_status,
    update_employee,
)
from app.modules.notifications.models import Notification

router = APIRouter()


def _prevent_credential_caching(response: Response) -> None:
    """Ensure tokens and one-time temporary credentials are never stored by intermediaries."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def _credentials_notification_info(
    notification: Notification, settings: Settings
) -> CredentialsNotificationInfo:
    return CredentialsNotificationInfo(
        notification_id=notification.id,
        channel=notification.channel,
        status=notification.status,
        recipient_email=notification.recipient_email,
        delivery_mode=settings.email_delivery_mode,
    )


@router.post(
    "/auth/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Authentication"],
    summary="Register the initial business owner account",
    description=(
        "Public self-registration for the single-shop business owner. Succeeds only while "
        "no user accounts exist. Once initialized, additional accounts are created by the "
        "owner via the `/employees` endpoints and login uses `/auth/login`."
    ),
)
def register_endpoint(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    _prevent_credential_caching(response)
    return bootstrap_owner(db, payload, settings)


@router.post(
    "/auth/bootstrap-owner",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Authentication"],
    summary="One-time setup for the initial business owner account",
)
def bootstrap_owner_endpoint(
    payload: BootstrapOwnerRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    _prevent_credential_caching(response)
    return bootstrap_owner(db, payload, settings)


@router.post(
    "/auth/login",
    response_model=AuthTokenResponse,
    tags=["Authentication"],
    summary="Authenticate owner or employee with username/email/phone and password",
)
def login_endpoint(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    _prevent_credential_caching(response)
    client_host = request.client.host if request.client else "unknown"
    rate_key = f"{client_host}:{payload.identifier.strip().lower()}"

    login_rate_limiter.max_attempts = settings.login_rate_limit_max_attempts
    login_rate_limiter.window_seconds = settings.login_rate_limit_window_seconds

    if not login_rate_limiter.is_allowed(rate_key):
        raise AppError(
            ErrorCode.RATE_LIMITED,
            "Too many failed login attempts. Please wait and try again.",
            status.HTTP_429_TOO_MANY_REQUESTS,
        )

    try:
        tokens = authenticate_user(
            db,
            identifier=payload.identifier,
            password=payload.password,
            settings=settings,
            device_info=payload.device_info,
        )
    except AppError as exc:
        if exc.code == ErrorCode.UNAUTHORIZED:
            login_rate_limiter.record_failure(rate_key)
        raise

    login_rate_limiter.reset(rate_key)
    return tokens


@router.post(
    "/auth/refresh",
    response_model=AuthTokenResponse,
    tags=["Authentication"],
    summary="Rotate refresh token and issue a new access token",
)
def refresh_endpoint(
    payload: RefreshRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    _prevent_credential_caching(response)
    return rotate_refresh_session(
        db,
        raw_refresh_token=payload.refresh_token,
        settings=settings,
        device_info=payload.device_info,
    )


@router.post(
    "/auth/logout",
    response_model=MessageResponse,
    tags=["Authentication"],
    summary="Revoke current session or all sessions",
)
def logout_endpoint(
    payload: LogoutRequest,
    auth: AuthContext = Depends(get_auth_context_allow_password_change),
    db: Session = Depends(get_db),
) -> MessageResponse:
    logout_user(
        db,
        user_id=auth.user.id,
        session_id=auth.session_id,
        raw_refresh_token=payload.refresh_token,
        all_sessions=payload.all_sessions,
    )
    return MessageResponse(message="Signed out successfully.")


@router.post(
    "/auth/reauthenticate",
    response_model=ReauthResponse,
    tags=["Authentication"],
    summary="Re-verify password for sensitive actions (SDD §4.3, §13.1)",
)
def reauthenticate_endpoint(
    payload: ReauthenticateRequest,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> ReauthResponse:
    if not verify_password(payload.password, auth.user.password_hash):
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Invalid password.",
            status.HTTP_401_UNAUTHORIZED,
        )
    token, expires_in = create_reauth_token(
        user_id=auth.user.id,
        session_id=auth.session_id,
        settings=settings,
    )
    return ReauthResponse(reauth_token=token, expires_in=expires_in)


@router.post(
    "/auth/change-password",
    response_model=AuthTokenResponse,
    tags=["Authentication"],
    summary="Change own password (required after temporary credential) and issue new tokens",
    description=(
        "Verifies the current password, stores the new password hash, clears the mandatory "
        "password-change flag, revokes all existing sessions, and returns fresh tokens for a "
        "new session. Available to accounts still pending a temporary-password change."
    ),
)
def change_password_endpoint(
    payload: ChangePasswordRequest,
    response: Response,
    auth: AuthContext = Depends(get_auth_context_allow_password_change),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    _prevent_credential_caching(response)
    return change_password(db, auth=auth, payload=payload, settings=settings)


@router.get(
    "/me",
    response_model=UserSummary,
    tags=["Authentication"],
    summary="Get current authenticated user and granted permissions",
)
def me_endpoint(
    auth: AuthContext = Depends(get_auth_context_allow_password_change),
) -> UserSummary:
    return build_user_summary(auth.user)


@router.get(
    "/employees",
    response_model=list[UserSummary],
    tags=["Employees"],
    summary="List all employee accounts and their permissions (owner only)",
)
def list_employees_endpoint(
    _owner: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> list[UserSummary]:
    return [build_user_summary(emp) for emp in list_employees(db)]


@router.post(
    "/employees",
    response_model=EmployeeCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Employees"],
    summary="Create an employee account with configured permissions (owner only)",
    description=(
        "Creates an individual employee account linked to the owner. If `password` is omitted, "
        "a strong temporary password is generated and returned exactly once in this owner-only "
        "response with `Cache-Control: no-store`. The employee also receives a notification "
        "(email when an email address is set, otherwise in-app) containing their login "
        "identifiers and, when generated, the temporary password; the notification is audited "
        "without storing the password in the audit log. The employee must change it via "
        "`POST /api/v1/auth/change-password` before it expires, and must do so before "
        "accessing other protected endpoints."
    ),
)
def create_employee_endpoint(
    payload: CreateEmployeeRequest,
    response: Response,
    owner: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmployeeCreatedResponse:
    _prevent_credential_caching(response)
    employee, temporary_password, notification = create_employee(
        db, owner=owner.user, payload=payload, settings=settings
    )
    summary = build_user_summary(employee)
    return EmployeeCreatedResponse(
        **summary.model_dump(),
        temporary_password=temporary_password,
        credentials_notification=_credentials_notification_info(notification, settings),
    )


@router.get(
    "/employees/{user_id}",
    response_model=UserSummary,
    tags=["Employees"],
    summary="Get employee details and permissions (owner only)",
)
def get_employee_endpoint(
    user_id: uuid.UUID,
    _owner: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> UserSummary:
    return build_user_summary(get_employee_or_404(db, user_id))


@router.patch(
    "/employees/{user_id}",
    response_model=UserSummary,
    tags=["Employees"],
    summary="Update or deactivate an employee account (owner only)",
)
def update_employee_endpoint(
    user_id: uuid.UUID,
    payload: UpdateEmployeeRequest,
    owner: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> UserSummary:
    employee = update_employee(db, owner=owner.user, user_id=user_id, payload=payload)
    return build_user_summary(employee)


@router.delete(
    "/employees/{user_id}",
    response_model=DeleteEmployeeResponse,
    tags=["Employees"],
    summary="Permanently delete an employee account (owner only)",
    description=(
        "Permanently deletes an employee account, revokes all active sessions, and removes "
        "the employee's granted permissions. The action is recorded in the audit log. "
        "Employees with recorded sales history cannot be hard-deleted because sales must "
        "retain their employee attribution; deactivate those accounts with "
        "`PATCH /api/v1/employees/{user_id}` (`is_active=false`) instead. The business owner "
        "account cannot be deleted through this route."
    ),
)
def delete_employee_endpoint(
    user_id: uuid.UUID,
    reason: str | None = Query(default=None, max_length=255),
    owner: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> DeleteEmployeeResponse:
    employee_id, revoked_sessions, deleted_permissions = delete_employee(
        db, owner=owner.user, user_id=user_id, reason=reason
    )
    return DeleteEmployeeResponse(
        message=f"Employee account deleted. Revoked {revoked_sessions} active session(s).",
        employee_id=employee_id,
        revoked_sessions=revoked_sessions,
        deleted_permissions=deleted_permissions,
    )


@router.put(
    "/employees/{user_id}/permissions",
    response_model=UserSummary,
    tags=["Employees"],
    summary="Replace an employee's granted capabilities (owner only)",
)
def set_employee_permissions_endpoint(
    user_id: uuid.UUID,
    payload: SetPermissionsRequest,
    owner: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> UserSummary:
    employee = set_employee_permissions(db, owner=owner.user, user_id=user_id, payload=payload)
    return build_user_summary(employee)


@router.get(
    "/employees/{user_id}/activity",
    response_model=list[AuditEventResponse],
    tags=["Employees"],
    summary="View audit activity performed by or about an employee (owner only)",
)
def employee_activity_endpoint(
    user_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _owner: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> list[AuditEventResponse]:
    events = list_employee_activity(db, user_id=user_id, limit=limit, offset=offset)
    return [AuditEventResponse.model_validate(event) for event in events]


@router.get(
    "/employees/{user_id}/temporary-credential",
    response_model=TemporaryCredentialStatusResponse,
    tags=["Employees"],
    summary="Check an employee's temporary credential status (owner only)",
    description=(
        "Shows whether the employee has a `pending`, `expired`, or `none` (no temporary "
        "credential) status and when the temporary credential expires. Never reveals the "
        "password. Useful for verifying the credential handoff lifecycle in Swagger UI."
    ),
)
def temporary_credential_status_endpoint(
    user_id: uuid.UUID,
    _owner: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> TemporaryCredentialStatusResponse:
    employee = get_employee_or_404(db, user_id)
    return TemporaryCredentialStatusResponse(
        employee_id=employee.id,
        status=temporary_credential_status(employee),
        must_change_password=bool(employee.must_change_password),
        temporary_password_expires_at=getattr(employee, "temporary_password_expires_at", None),
    )


@router.post(
    "/employees/{user_id}/temporary-credential/expire",
    response_model=ExpireTemporaryCredentialResponse,
    tags=["Employees"],
    summary="Immediately expire an employee's pending temporary credential (owner only)",
    description=(
        "Cancels a pending temporary credential immediately and revokes all active employee "
        "sessions. Login with the old temporary password then fails with "
        "`TEMPORARY_PASSWORD_EXPIRED` until the owner issues a new credential via "
        "`POST /api/v1/employees/{user_id}/reset-password`. Use this to test the expiry "
        "flow in Swagger UI without waiting for the configured window."
    ),
)
def expire_temporary_credential_endpoint(
    user_id: uuid.UUID,
    owner: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> ExpireTemporaryCredentialResponse:
    employee, revoked, expired_at = expire_temporary_credential(
        db, owner=owner.user, user_id=user_id
    )
    return ExpireTemporaryCredentialResponse(
        message=(
            f"Temporary credential expired. Revoked {revoked} active session(s). "
            "Issue a new credential with reset-password if needed."
        ),
        employee_id=employee.id,
        revoked_sessions=revoked,
        temporary_password_expires_at=expired_at,
    )


@router.post(
    "/employees/{user_id}/reset-password",
    response_model=ResetPasswordResponse,
    tags=["Employees"],
    summary="Reset an employee's password and revoke active sessions (owner only)",
    description=(
        "If `new_password` is omitted, a strong temporary password is generated, returned "
        "exactly once in this owner-only response with `Cache-Control: no-store`, and expires "
        "after the configured window; the employee must change it via "
        "`POST /api/v1/auth/change-password`. The employee is also notified (email when "
        "available, otherwise in-app) with their login identifiers and the new temporary "
        "password when generated; the notification is audited without storing the password "
        "in the audit log."
    ),
)
def reset_employee_password_endpoint(
    user_id: uuid.UUID,
    payload: ResetPasswordRequest,
    response: Response,
    owner: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResetPasswordResponse:
    _prevent_credential_caching(response)
    (
        revoked,
        temporary_password,
        must_change,
        temporary_password_expires_at,
        notification,
    ) = reset_employee_password(
        db, owner=owner.user, user_id=user_id, payload=payload, settings=settings
    )
    message = f"Password reset. Revoked {revoked} active session(s)."
    if must_change:
        message += " Employee must change the temporary password before continuing."
        if temporary_password_expires_at is not None:
            message += (
                f" Temporary password expires at {temporary_password_expires_at.isoformat()}."
            )
    return ResetPasswordResponse(
        message=message,
        revoked_sessions=revoked,
        must_change_password=must_change,
        temporary_password=temporary_password,
        temporary_password_expires_at=temporary_password_expires_at,
        credentials_notification=_credentials_notification_info(notification, settings),
    )
