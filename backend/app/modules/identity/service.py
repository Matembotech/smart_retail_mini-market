"""Identity & Access business logic (SDD §4.1–4.3, §13.1, §13.4)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Literal

from fastapi import status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.time import utc_now
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record_audit_event
from app.modules.identity.models import (
    EmployeePermission,
    PermissionCode,
    RefreshSession,
    User,
    UserRole,
)
from app.modules.identity.schemas import (
    AuthTokenResponse,
    BootstrapOwnerRequest,
    ChangePasswordRequest,
    CreateEmployeeRequest,
    ResetPasswordRequest,
    SetPermissionsRequest,
    UpdateEmployeeRequest,
    UserSummary,
)
from app.modules.identity.security import (
    create_access_token,
    generate_refresh_token,
    generate_temporary_password,
    hash_password,
    hash_refresh_token,
    normalize_identifier,
    verify_password,
)
from app.modules.notifications import service as notification_service
from app.modules.notifications.models import Notification, NotificationChannel
from app.modules.pos.models import Sale

if TYPE_CHECKING:
    from app.modules.identity.dependencies import AuthContext


def temporary_credential_expired(user: User, *, now: datetime | None = None) -> bool:
    """Return True when an account still needs a password change after its window elapsed."""
    if not bool(getattr(user, "must_change_password", False)):
        return False
    expires_at = getattr(user, "temporary_password_expires_at", None)
    if expires_at is None:
        # Legacy pending credentials created before expiry tracking remain valid until changed.
        return False
    current = now or utc_now()
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return expires_at <= current


def temporary_credential_status(user: User) -> Literal["none", "pending", "expired"]:
    """Describe an employee's temporary credential state without exposing any secret."""
    if not bool(getattr(user, "must_change_password", False)):
        return "none"
    return "expired" if temporary_credential_expired(user) else "pending"


def _temporary_password_deadline(settings: Settings) -> datetime:
    return utc_now() + timedelta(hours=settings.temporary_password_expire_hours)


def _temporary_password_expired_error() -> AppError:
    return AppError(
        ErrorCode.TEMPORARY_PASSWORD_EXPIRED,
        "The temporary password has expired. Ask the business owner to reset your password.",
        status.HTTP_403_FORBIDDEN,
    )


def get_effective_permissions(user: User) -> list[PermissionCode]:
    """Return effective permissions for a user. Owners automatically have all permissions."""
    if user.role == UserRole.OWNER:
        return list(PermissionCode)
    codes = {perm.permission_code for perm in user.permissions}
    return [code for code in PermissionCode if code.value in codes]


def build_user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        username=user.username,
        role=UserRole(user.role),
        is_active=user.is_active,
        account_status=user.account_status,
        is_owner=user.role == UserRole.OWNER,
        permissions=get_effective_permissions(user),
        created_by_user_id=user.created_by_user_id,
        last_login_at=user.last_login_at,
        must_change_password=bool(user.must_change_password),
        temporary_password_expires_at=getattr(user, "temporary_password_expires_at", None),
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _issue_session_tokens(
    db: Session,
    *,
    user: User,
    settings: Settings,
    device_info: str | None = None,
) -> tuple[RefreshSession, AuthTokenResponse]:
    raw_refresh, token_hash = generate_refresh_token()
    session = RefreshSession(
        user_id=user.id,
        token_hash=token_hash,
        device_info=device_info,
        expires_at=utc_now() + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(session)
    db.flush()

    access_token, expires_in = create_access_token(
        user_id=user.id,
        role=user.role,
        session_id=session.id,
        settings=settings,
    )
    return session, AuthTokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=build_user_summary(user),
    )


def _ensure_identifier_available(
    db: Session,
    *,
    email: str | None,
    phone: str | None,
    username: str | None = None,
    exclude_user_id: uuid.UUID | None = None,
) -> None:
    if email is not None:
        stmt = select(User.id).where(User.email == email)
        if exclude_user_id is not None:
            stmt = stmt.where(User.id != exclude_user_id)
        if db.scalar(stmt) is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                "An account with this email address already exists.",
                status.HTTP_409_CONFLICT,
            )
    if phone is not None:
        stmt = select(User.id).where(User.phone == phone)
        if exclude_user_id is not None:
            stmt = stmt.where(User.id != exclude_user_id)
        if db.scalar(stmt) is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                "An account with this phone number already exists.",
                status.HTTP_409_CONFLICT,
            )
    if username is not None:
        stmt = select(User.id).where(User.username == username)
        if exclude_user_id is not None:
            stmt = stmt.where(User.id != exclude_user_id)
        if db.scalar(stmt) is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                "An account with this username already exists.",
                status.HTTP_409_CONFLICT,
            )


def revoke_all_user_sessions(db: Session, user_id: uuid.UUID) -> int:
    """Immediately revoke every active refresh/access session for a user."""
    now = utc_now()
    result = db.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    return int(result.rowcount or 0)


def bootstrap_owner(
    db: Session,
    payload: BootstrapOwnerRequest,
    settings: Settings,
) -> AuthTokenResponse:
    """Create the initial shop owner account ONLY when the database has no users yet."""
    user_count = db.scalar(select(func.count(User.id))) or 0
    if user_count > 0:
        raise AppError(
            ErrorCode.CONFLICT,
            "Owner account has already been initialized.",
            status.HTTP_409_CONFLICT,
        )

    owner = User(
        full_name=payload.full_name.strip(),
        email=payload.email,
        phone=payload.phone,
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=UserRole.OWNER,
        is_active=True,
        must_change_password=False,
    )
    db.add(owner)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            ErrorCode.CONFLICT,
            "Owner account could not be initialized due to a conflict.",
            status.HTTP_409_CONFLICT,
        ) from exc

    session, token_response = _issue_session_tokens(
        db, user=owner, settings=settings, device_info=payload.device_info
    )
    record_audit_event(
        db,
        action="owner.bootstrapped",
        entity_type="user",
        entity_id=owner.id,
        actor_id=owner.id,
        after_data={
            "full_name": owner.full_name,
            "email": owner.email,
            "phone": owner.phone,
            "username": owner.username,
            "role": owner.role,
            "session_id": str(session.id),
        },
    )
    db.commit()
    db.refresh(owner)
    return token_response


def authenticate_user(
    db: Session,
    *,
    identifier: str,
    password: str,
    settings: Settings,
    device_info: str | None = None,
) -> AuthTokenResponse:
    """Authenticate an owner or employee by username, email, or phone + password."""
    try:
        field, normalized = normalize_identifier(identifier)
    except ValueError as exc:
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Invalid credentials.",
            status.HTTP_401_UNAUTHORIZED,
        ) from exc

    column = {
        "email": User.email,
        "phone": User.phone,
        "username": User.username,
    }[field]
    user = db.scalar(
        select(User).options(selectinload(User.permissions)).where(column == normalized)
    )

    if user is None or not verify_password(password, user.password_hash):
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Invalid credentials.",
            status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        record_audit_event(
            db,
            action="auth.login_blocked_disabled",
            entity_type="user",
            entity_id=user.id,
            actor_id=user.id,
            after_data={"device_info": device_info},
        )
        db.commit()
        raise AppError(
            ErrorCode.ACCOUNT_DISABLED,
            "This account has been deactivated. Contact the business owner.",
            status.HTTP_403_FORBIDDEN,
        )

    if temporary_credential_expired(user):
        record_audit_event(
            db,
            action="auth.login_blocked_temp_credential_expired",
            entity_type="user",
            entity_id=user.id,
            actor_id=user.id,
            after_data={"device_info": device_info},
        )
        db.commit()
        raise _temporary_password_expired_error()

    user.last_login_at = utc_now()
    session, token_response = _issue_session_tokens(
        db, user=user, settings=settings, device_info=device_info
    )
    record_audit_event(
        db,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        actor_id=user.id,
        after_data={"session_id": str(session.id), "device_info": device_info},
    )
    db.commit()
    return token_response


def rotate_refresh_session(
    db: Session,
    *,
    raw_refresh_token: str,
    settings: Settings,
    device_info: str | None = None,
) -> AuthTokenResponse:
    """Rotate a valid refresh token. Reusing a revoked token revokes all user sessions."""
    token_hash = hash_refresh_token(raw_refresh_token)
    session = db.scalar(
        select(RefreshSession)
        .options(selectinload(RefreshSession.user).selectinload(User.permissions))
        .where(RefreshSession.token_hash == token_hash)
    )
    if session is None:
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Invalid or expired refresh token.",
            status.HTTP_401_UNAUTHORIZED,
        )

    if session.revoked_at is not None:
        # Possible refresh token theft/replay: invalidate every session for this user.
        revoked_count = revoke_all_user_sessions(db, session.user_id)
        record_audit_event(
            db,
            action="auth.refresh_token_reuse_detected",
            entity_type="user",
            entity_id=session.user_id,
            actor_id=session.user_id,
            after_data={"revoked_sessions": revoked_count},
        )
        db.commit()
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Session invalidated. Please sign in again.",
            status.HTTP_401_UNAUTHORIZED,
        )

    now = utc_now()
    if session.expires_at <= now:
        session.revoked_at = now
        db.commit()
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Refresh token has expired. Please sign in again.",
            status.HTTP_401_UNAUTHORIZED,
        )

    user = session.user
    if not user.is_active:
        revoke_all_user_sessions(db, user.id)
        db.commit()
        raise AppError(
            ErrorCode.ACCOUNT_DISABLED,
            "This account has been deactivated. Contact the business owner.",
            status.HTTP_403_FORBIDDEN,
        )
    if temporary_credential_expired(user):
        revoke_all_user_sessions(db, user.id)
        db.commit()
        raise _temporary_password_expired_error()

    new_session, token_response = _issue_session_tokens(
        db,
        user=user,
        settings=settings,
        device_info=device_info or session.device_info,
    )
    session.revoked_at = now
    session.replaced_by_id = new_session.id
    db.commit()
    return token_response


def logout_user(
    db: Session,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    raw_refresh_token: str | None = None,
    all_sessions: bool = False,
) -> None:
    """Revoke the current session, a supplied refresh token, or all sessions for the user."""
    now = utc_now()
    if all_sessions:
        revoked = revoke_all_user_sessions(db, user_id)
        record_audit_event(
            db,
            action="auth.logout_all",
            entity_type="user",
            entity_id=user_id,
            actor_id=user_id,
            after_data={"revoked_sessions": revoked},
        )
        db.commit()
        return

    target_session = db.get(RefreshSession, session_id)
    if (
        target_session is not None
        and target_session.user_id == user_id
        and target_session.revoked_at is None
    ):
        target_session.revoked_at = now

    if raw_refresh_token:
        token_hash = hash_refresh_token(raw_refresh_token)
        rt_session = db.scalar(
            select(RefreshSession).where(
                RefreshSession.token_hash == token_hash,
                RefreshSession.user_id == user_id,
            )
        )
        if rt_session is not None and rt_session.revoked_at is None:
            rt_session.revoked_at = now

    record_audit_event(
        db,
        action="auth.logout",
        entity_type="user",
        entity_id=user_id,
        actor_id=user_id,
        after_data={"session_id": str(session_id)},
    )
    db.commit()


def list_employees(db: Session) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .options(selectinload(User.permissions))
            .where(User.role == UserRole.EMPLOYEE)
            .order_by(User.created_at.desc())
        ).all()
    )


def get_employee_or_404(db: Session, user_id: uuid.UUID) -> User:
    employee = db.scalar(
        select(User)
        .options(selectinload(User.permissions))
        .where(User.id == user_id, User.role == UserRole.EMPLOYEE)
    )
    if employee is None:
        raise AppError(
            ErrorCode.NOT_FOUND,
            "Employee account not found.",
            status.HTTP_404_NOT_FOUND,
        )
    return employee


def _notify_employee_credentials(
    db: Session,
    *,
    employee: User,
    temporary_password: str | None,
    temporary_password_expires_at: datetime | None,
    settings: Settings,
    event: Literal["created", "reset"],
) -> Notification:
    """Send the employee their login identifiers and (when generated) temporary password.

    Uses EMAIL when the employee has an email address, otherwise IN_APP. Delivery goes
    through the shared notification outbox (SMTP when configured, otherwise the local
    outbox). The temporary password is never written to the audit log.
    """
    identifiers: list[str] = []
    if employee.username:
        identifiers.append(f"Username: {employee.username}")
    if employee.email:
        identifiers.append(f"Email: {employee.email}")
    if employee.phone:
        identifiers.append(f"Phone: {employee.phone}")

    if event == "created":
        subject = f"Your {settings.app_name} account details"
        lines = [
            f"Hello {employee.full_name},",
            "",
            f"Your {settings.app_name} account has been created.",
        ]
    else:
        subject = f"Your {settings.app_name} password was reset"
        lines = [
            f"Hello {employee.full_name},",
            "",
            f"Your {settings.app_name} password was reset by the store owner.",
        ]

    lines.extend(["", "Sign in with any of these identifiers:"])
    lines.extend(f"- {identifier}" for identifier in identifiers)
    lines.append("")
    if temporary_password is not None:
        lines.append(f"Temporary password: {temporary_password}")
        if temporary_password_expires_at is not None:
            lines.append(
                f"This temporary password expires at: {temporary_password_expires_at.isoformat()}"
            )
        lines.append("You will be asked to choose a new password after your first sign-in.")
    else:
        lines.append(
            "Password: use the password shared with you by the store owner "
            "(not included in this message)."
        )
    lines.extend(["", "If you did not expect this, contact the store owner immediately."])
    body = "\n".join(lines)

    if employee.email:
        notification = notification_service.create_notification(
            db,
            channel=NotificationChannel.EMAIL,
            kind="employee_welcome" if event == "created" else "employee_password_reset",
            subject=subject,
            body=body,
            recipient_user_id=employee.id,
            recipient_email=employee.email,
        )
    else:
        notification = notification_service.create_notification(
            db,
            channel=NotificationChannel.IN_APP,
            kind="employee_welcome" if event == "created" else "employee_password_reset",
            subject=subject,
            body=body,
            recipient_user_id=employee.id,
        )
    notification_service.deliver_notification(db, notification, settings)
    return notification


def create_employee(
    db: Session,
    *,
    owner: User,
    payload: CreateEmployeeRequest,
    settings: Settings,
) -> tuple[User, str | None, Notification]:
    """Create an employee account. Returns (employee, temporary_password, notification).

    When no password is supplied, a strong temporary credential is generated, returned
    exactly once to the owner, and must be changed before ``temporary_password_expire_hours``.
    The employee is also notified (email when available, otherwise in-app) with their login
    identifiers and, when generated, the temporary password.
    """
    _ensure_identifier_available(
        db, email=payload.email, phone=payload.phone, username=payload.username
    )

    temporary_password: str | None = None
    temporary_password_expires_at: datetime | None = None
    if payload.password is None:
        temporary_password = generate_temporary_password()
        temporary_password_expires_at = _temporary_password_deadline(settings)
        raw_password = temporary_password
        must_change_password = True
    else:
        raw_password = payload.password
        must_change_password = False

    employee = User(
        full_name=payload.full_name.strip(),
        email=payload.email,
        phone=payload.phone,
        username=payload.username,
        password_hash=hash_password(raw_password),
        role=UserRole.EMPLOYEE,
        is_active=True,
        must_change_password=must_change_password,
        temporary_password_expires_at=temporary_password_expires_at,
        created_by_user_id=owner.id,
    )
    db.add(employee)
    db.flush()

    unique_perms = sorted({perm.value for perm in payload.permissions})
    for perm_code in unique_perms:
        db.add(
            EmployeePermission(
                user_id=employee.id,
                permission_code=perm_code,
                granted_by=owner.id,
            )
        )

    notification = _notify_employee_credentials(
        db,
        employee=employee,
        temporary_password=temporary_password,
        temporary_password_expires_at=temporary_password_expires_at,
        settings=settings,
        event="created",
    )

    record_audit_event(
        db,
        action="employee.created",
        entity_type="user",
        entity_id=employee.id,
        actor_id=owner.id,
        after_data={
            "full_name": employee.full_name,
            "email": employee.email,
            "phone": employee.phone,
            "username": employee.username,
            "permissions": unique_perms,
            "must_change_password": must_change_password,
            "temporary_password_expires_at": (
                temporary_password_expires_at.isoformat()
                if temporary_password_expires_at is not None
                else None
            ),
            "created_by_user_id": str(owner.id),
            "credentials_notification_id": (
                str(notification.id) if notification.id is not None else None
            ),
            "credentials_notification_channel": notification.channel,
            "credentials_notification_status": notification.status,
            "credentials_notification_recipient": notification.recipient_email,
            "credentials_delivery_mode": settings.email_delivery_mode,
            "temporary_password_included": temporary_password is not None,
        },
        reason=payload.reason,
    )
    db.commit()
    return get_employee_or_404(db, employee.id), temporary_password, notification


def update_employee(
    db: Session,
    *,
    owner: User,
    user_id: uuid.UUID,
    payload: UpdateEmployeeRequest,
) -> User:
    employee = get_employee_or_404(db, user_id)
    before = {
        "full_name": employee.full_name,
        "email": employee.email,
        "phone": employee.phone,
        "username": employee.username,
        "is_active": employee.is_active,
    }

    fields_set = payload.model_fields_set
    new_email = payload.email if "email" in fields_set else employee.email
    new_phone = payload.phone if "phone" in fields_set else employee.phone
    new_username = payload.username if "username" in fields_set else employee.username
    if not new_email and not new_phone and not new_username:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Employee must retain at least an email address, phone number, or username.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    _ensure_identifier_available(
        db,
        email=new_email if "email" in fields_set else None,
        phone=new_phone if "phone" in fields_set else None,
        username=new_username if "username" in fields_set else None,
        exclude_user_id=employee.id,
    )

    if "full_name" in fields_set and payload.full_name is not None:
        employee.full_name = payload.full_name.strip()
    if "email" in fields_set:
        employee.email = payload.email
    if "phone" in fields_set:
        employee.phone = payload.phone
    if "username" in fields_set:
        employee.username = payload.username

    revoked_sessions = 0
    if "is_active" in fields_set and payload.is_active is not None:
        was_active = employee.is_active
        employee.is_active = payload.is_active
        # Immediately revoke all sessions when employment ends (SDD §4.3, §13.1).
        if was_active and not payload.is_active:
            revoked_sessions = revoke_all_user_sessions(db, employee.id)

    after = {
        "full_name": employee.full_name,
        "email": employee.email,
        "phone": employee.phone,
        "username": employee.username,
        "is_active": employee.is_active,
        "account_status": employee.account_status,
        "revoked_sessions": revoked_sessions,
    }
    action = "employee.updated"
    if before["is_active"] and not employee.is_active:
        action = "employee.deactivated"
    elif not before["is_active"] and employee.is_active:
        action = "employee.reactivated"
    record_audit_event(
        db,
        action=action,
        entity_type="user",
        entity_id=employee.id,
        actor_id=owner.id,
        before_data=before,
        after_data=after,
        reason=payload.reason,
    )
    if action == "employee.deactivated":
        notif_subject = "Account deactivated"
        notif_body = "Your account was deactivated by the business owner."
    elif action == "employee.reactivated":
        notif_subject = "Account reactivated"
        notif_body = "Your account has been reactivated. You can sign in again."
    else:
        notif_subject = "Profile updated"
        notif_body = "Your employee profile details were updated by the business owner."
    if payload.reason:
        notif_body = f"{notif_body} Reason: {payload.reason}"
    notification_service.notify_user_in_app(
        db,
        recipient_user_id=employee.id,
        kind=action,
        subject=notif_subject,
        body=notif_body,
    )
    db.commit()
    return get_employee_or_404(db, employee.id)


def delete_employee(
    db: Session,
    *,
    owner: User,
    user_id: uuid.UUID,
    reason: str | None = None,
) -> tuple[uuid.UUID, int, int]:
    """Permanently delete an employee account that has no recorded sales.

    Sales retain a RESTRICT foreign key to the employee for attribution and audit
    integrity, so employees with sales history must be deactivated instead.
    """
    employee = get_employee_or_404(db, user_id)
    sale_count = (
        db.scalar(select(func.count()).select_from(Sale).where(Sale.employee_id == employee.id))
        or 0
    )
    if sale_count > 0:
        raise AppError(
            ErrorCode.CONFLICT,
            "Employee has recorded sales history and cannot be deleted. "
            "Deactivate the account instead.",
            status.HTTP_409_CONFLICT,
        )

    before = {
        "full_name": employee.full_name,
        "email": employee.email,
        "phone": employee.phone,
        "username": employee.username,
        "role": employee.role,
        "is_active": employee.is_active,
        "permissions": sorted(perm.permission_code for perm in employee.permissions),
        "sale_count": int(sale_count),
    }
    permissions_count = len(employee.permissions)
    revoked_sessions = revoke_all_user_sessions(db, employee.id)
    employee_id = employee.id
    db.delete(employee)
    record_audit_event(
        db,
        action="employee.deleted",
        entity_type="user",
        entity_id=employee_id,
        actor_id=owner.id,
        before_data=before,
        after_data={
            "deleted": True,
            "revoked_sessions": revoked_sessions,
            "deleted_permissions": permissions_count,
        },
        reason=reason,
    )
    db.commit()
    return employee_id, revoked_sessions, permissions_count


def set_employee_permissions(
    db: Session,
    *,
    owner: User,
    user_id: uuid.UUID,
    payload: SetPermissionsRequest,
) -> User:
    employee = get_employee_or_404(db, user_id)
    before_perms = sorted(perm.permission_code for perm in employee.permissions)
    target_perms = sorted({perm.value for perm in payload.permissions})

    existing_map = {perm.permission_code: perm for perm in employee.permissions}
    for code, perm_row in existing_map.items():
        if code not in target_perms:
            db.delete(perm_row)
    for code in target_perms:
        if code not in existing_map:
            db.add(
                EmployeePermission(
                    user_id=employee.id,
                    permission_code=code,
                    granted_by=owner.id,
                )
            )

    record_audit_event(
        db,
        action="employee.permissions_updated",
        entity_type="user",
        entity_id=employee.id,
        actor_id=owner.id,
        before_data={"permissions": before_perms},
        after_data={"permissions": target_perms},
        reason=payload.reason,
    )
    added = sorted(set(target_perms) - set(before_perms))
    removed = sorted(set(before_perms) - set(target_perms))
    parts: list[str] = []
    if added:
        parts.append("Added: " + ", ".join(p.replace("_", " ") for p in added))
    if removed:
        parts.append("Removed: " + ", ".join(p.replace("_", " ") for p in removed))
    if not parts:
        parts.append("Your assigned permissions were reviewed by the owner.")
    if payload.reason:
        parts.append(f"Reason: {payload.reason}")
    notification_service.notify_user_in_app(
        db,
        recipient_user_id=employee.id,
        kind="employee.permissions_updated",
        subject="Permissions updated",
        body=". ".join(parts),
    )
    db.commit()
    return get_employee_or_404(db, employee.id)


def expire_temporary_credential(
    db: Session,
    *,
    owner: User,
    user_id: uuid.UUID,
) -> tuple[User, int, datetime]:
    """Immediately invalidate an employee's pending temporary credential.

    Used when the owner wants to cancel a shared temporary password (for example if it was
    exposed). All active sessions are revoked; the owner can issue a fresh credential via
    ``reset_employee_password``.
    """
    employee = get_employee_or_404(db, user_id)
    if temporary_credential_status(employee) == "none":
        raise AppError(
            ErrorCode.CONFLICT,
            "Employee does not have a pending temporary credential to expire.",
            status.HTTP_409_CONFLICT,
        )

    expired_at = utc_now()
    employee.temporary_password_expires_at = expired_at
    revoked_count = revoke_all_user_sessions(db, employee.id)
    record_audit_event(
        db,
        action="employee.temporary_credential_expired",
        entity_type="user",
        entity_id=employee.id,
        actor_id=owner.id,
        after_data={
            "temporary_password_expires_at": expired_at.isoformat(),
            "revoked_sessions": revoked_count,
        },
    )
    notification_service.notify_user_in_app(
        db,
        recipient_user_id=employee.id,
        kind="employee.temporary_credential_expired",
        subject="Temporary password expired",
        body=(
            "Your temporary password was invalidated by the owner. "
            "Contact the owner for a new password."
        ),
    )
    db.commit()
    return get_employee_or_404(db, employee.id), revoked_count, expired_at


def reset_employee_password(
    db: Session,
    *,
    owner: User,
    user_id: uuid.UUID,
    payload: ResetPasswordRequest,
    settings: Settings,
) -> tuple[int, str | None, bool, datetime | None, Notification]:
    """Reset an employee password and deliver a fresh one-time credential when omitted.

    Returns (revoked_session_count, temporary_password_if_generated, must_change_password,
    temporary_password_expires_at, credentials_notification). The employee is notified
    (email when available, otherwise in-app) with their login identifiers and, when
    generated, the new temporary password.
    """
    employee = get_employee_or_404(db, user_id)
    temporary_password: str | None = None
    temporary_password_expires_at: datetime | None = None
    if payload.new_password is None:
        temporary_password = generate_temporary_password()
        temporary_password_expires_at = _temporary_password_deadline(settings)
        raw_password = temporary_password
        must_change_password = True
    else:
        raw_password = payload.new_password
        must_change_password = False

    employee.password_hash = hash_password(raw_password)
    employee.must_change_password = must_change_password
    employee.temporary_password_expires_at = temporary_password_expires_at
    revoked_count = revoke_all_user_sessions(db, employee.id)
    notification = _notify_employee_credentials(
        db,
        employee=employee,
        temporary_password=temporary_password,
        temporary_password_expires_at=temporary_password_expires_at,
        settings=settings,
        event="reset",
    )
    record_audit_event(
        db,
        action="employee.password_reset",
        entity_type="user",
        entity_id=employee.id,
        actor_id=owner.id,
        after_data={
            "revoked_sessions": revoked_count,
            "must_change_password": must_change_password,
            "temporary_password_expires_at": (
                temporary_password_expires_at.isoformat()
                if temporary_password_expires_at is not None
                else None
            ),
            "delivery": "owner_response_no_store",
            "temporary_password_included": temporary_password is not None,
            "credentials_notification_id": (
                str(notification.id) if notification.id is not None else None
            ),
            "credentials_notification_channel": notification.channel,
            "credentials_notification_status": notification.status,
            "credentials_notification_recipient": notification.recipient_email,
            "credentials_delivery_mode": settings.email_delivery_mode,
        },
        reason=payload.reason,
    )
    db.commit()
    return (
        revoked_count,
        temporary_password,
        must_change_password,
        temporary_password_expires_at,
        notification,
    )


def change_password(
    db: Session,
    *,
    auth: AuthContext,
    payload: ChangePasswordRequest,
    settings: Settings,
) -> AuthTokenResponse:
    """Change the authenticated user's password, clear first-login flag, and re-issue tokens."""
    user = db.scalar(
        select(User).options(selectinload(User.permissions)).where(User.id == auth.user.id)
    )
    if user is None or not verify_password(payload.current_password, user.password_hash):
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Current password is incorrect.",
            status.HTTP_401_UNAUTHORIZED,
        )
    if temporary_credential_expired(user):
        revoke_all_user_sessions(db, user.id)
        db.commit()
        raise _temporary_password_expired_error()
    if payload.new_password == payload.current_password:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "New password must be different from the current password.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.temporary_password_expires_at = None
    revoked_count = revoke_all_user_sessions(db, user.id)
    session, token_response = _issue_session_tokens(
        db, user=user, settings=settings, device_info=payload.device_info
    )
    record_audit_event(
        db,
        action="auth.password_changed",
        entity_type="user",
        entity_id=user.id,
        actor_id=user.id,
        after_data={
            "revoked_sessions": revoked_count,
            "session_id": str(session.id),
            "must_change_password": False,
        },
    )
    db.commit()
    return token_response


def list_employee_activity(
    db: Session,
    *,
    user_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[AuditLog]:
    """Return audit events performed by, or recorded about, a specific employee."""
    get_employee_or_404(db, user_id)
    stmt = (
        select(AuditLog)
        .where(
            or_(
                AuditLog.actor_id == user_id,
                (AuditLog.entity_type == "user") & (AuditLog.entity_id == str(user_id)),
            )
        )
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt).all())
