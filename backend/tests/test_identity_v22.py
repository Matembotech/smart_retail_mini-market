"""Tests for SDD v2.2 employee accounts, access control, and catalogue read gating."""

import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.core.time import utc_now
from app.db.session import get_db
from app.main import create_app
from app.modules.audit.models import AuditLog
from app.modules.catalogue import service as catalogue_service
from app.modules.identity import service
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    get_auth_context_allow_password_change,
    resolve_auth_context,
)
from app.modules.identity.models import (
    EmployeePermission,
    PermissionCode,
    User,
    UserRole,
)
from app.modules.identity.schemas import (
    AuthTokenResponse,
    ChangePasswordRequest,
    CreateEmployeeRequest,
    ResetPasswordRequest,
    UpdateEmployeeRequest,
)
from app.modules.identity.security import (
    create_access_token,
    generate_temporary_password,
    hash_password,
    normalize_identifier,
    normalize_username,
)


def _make_user(
    *,
    role: UserRole = UserRole.EMPLOYEE,
    perms: list[PermissionCode] | None = None,
    is_active: bool = True,
    must_change_password: bool = False,
    temporary_password_expires_at: datetime | None = None,
    username: str | None = None,
    created_by_user_id: uuid.UUID | None = None,
) -> User:
    now = utc_now()
    user = User(
        id=uuid.uuid4(),
        full_name="Shop Owner" if role == UserRole.OWNER else "Cashier One",
        email="owner@shop.co.tz" if role == UserRole.OWNER else "cashier@shop.co.tz",
        phone="+255700000001" if role == UserRole.OWNER else "+255700000002",
        username=username,
        password_hash=hash_password("SecretPass123!"),
        role=role.value,
        is_active=is_active,
        must_change_password=must_change_password,
        temporary_password_expires_at=temporary_password_expires_at,
        created_by_user_id=created_by_user_id,
        last_login_at=None,
        created_at=now,
        updated_at=now,
    )
    user.permissions = [
        EmployeePermission(user_id=user.id, permission_code=p.value) for p in (perms or [])
    ]
    return user


def _auth_for(user: User) -> AuthContext:
    return AuthContext(
        user=user,
        session_id=uuid.uuid4(),
        permissions=frozenset(service.get_effective_permissions(user)),
    )


# --------------------------------------------------------------------------- #
# Security helpers and schemas
# --------------------------------------------------------------------------- #
def test_username_normalization_and_login_identifier_detection() -> None:
    assert normalize_username("  Cashier_1 ") == "cashier_1"
    assert normalize_username("owner.admin") == "owner.admin"
    with pytest.raises(ValueError):
        normalize_username("1cashier")
    with pytest.raises(ValueError):
        normalize_username("ab")
    with pytest.raises(ValueError):
        normalize_username("bad name")

    assert normalize_identifier("Cashier_1") == ("username", "cashier_1")
    assert normalize_identifier("  Owner@Shop.co.tz ") == ("email", "owner@shop.co.tz")
    assert normalize_identifier("+255 712-345 678") == ("phone", "+255712345678")
    assert normalize_identifier("0712345678") == ("phone", "0712345678")


def test_temporary_passwords_are_strong_and_unique() -> None:
    generated = {generate_temporary_password() for _ in range(10)}
    assert len(generated) == 10
    for password in generated:
        assert len(password) >= 12
        assert any(ch.islower() for ch in password)
        assert any(ch.isupper() for ch in password)
        assert any(ch.isdigit() for ch in password)
        assert any(not ch.isalnum() for ch in password)


def test_permission_codes_include_v22_capabilities() -> None:
    values = {code.value for code in PermissionCode}
    assert {
        "view_products",
        "view_inventory",
        "apply_discount",
        "process_pos_sales",
        "manage_products_prices",
        "void_refund_sale",
        "view_dashboard_reports",
    }.issubset(values)
    assert {role.value for role in UserRole} == {"owner", "employee"}


def test_user_summary_exposes_profile_fields_without_secrets() -> None:
    creator_id = uuid.uuid4()
    login_time = utc_now()
    user = _make_user(
        role=UserRole.EMPLOYEE,
        perms=[PermissionCode.VIEW_PRODUCTS],
        is_active=False,
        must_change_password=True,
        username="cashier1",
        created_by_user_id=creator_id,
    )
    user.last_login_at = login_time
    summary = service.build_user_summary(user)
    dumped = summary.model_dump()

    assert dumped["username"] == "cashier1"
    assert dumped["account_status"] == "disabled"
    assert dumped["created_by_user_id"] == creator_id
    assert dumped["last_login_at"] == login_time
    assert dumped["must_change_password"] is True
    assert dumped["permissions"] == [PermissionCode.VIEW_PRODUCTS]
    assert "password_hash" not in dumped
    assert "password" not in dumped


# --------------------------------------------------------------------------- #
# Authentication dependency: forced password change
# --------------------------------------------------------------------------- #
def test_pending_password_change_blocks_protected_auth_unless_allowed(
    test_settings: Settings,
) -> None:
    user = _make_user(
        role=UserRole.EMPLOYEE,
        perms=[PermissionCode.VIEW_PRODUCTS],
        must_change_password=True,
    )
    session_id = uuid.uuid4()
    token, _ = create_access_token(
        user_id=user.id,
        role=user.role,
        session_id=session_id,
        settings=test_settings,
    )
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    fake_db = SimpleNamespace(
        get=lambda _model, _key: SimpleNamespace(
            user_id=user.id,
            revoked_at=None,
            expires_at=utc_now() + timedelta(minutes=5),
        ),
        scalar=lambda _stmt: user,
    )

    with pytest.raises(AppError) as blocked:
        resolve_auth_context(credentials, fake_db, test_settings)  # type: ignore[arg-type]
    assert blocked.value.code == ErrorCode.PASSWORD_CHANGE_REQUIRED

    allowed = resolve_auth_context(
        credentials,
        fake_db,  # type: ignore[arg-type]
        test_settings,
        allow_password_change_pending=True,
    )
    assert allowed.user.id == user.id


# --------------------------------------------------------------------------- #
# Service: employee creation, update, reset, change password, activity
# --------------------------------------------------------------------------- #
def test_temporary_credential_expiry_helper_handles_boundaries() -> None:
    now = utc_now()
    active = _make_user(
        must_change_password=True,
        temporary_password_expires_at=now + timedelta(minutes=5),
    )
    expired = _make_user(
        must_change_password=True,
        temporary_password_expires_at=now - timedelta(seconds=1),
    )
    explicit = _make_user(
        must_change_password=False,
        temporary_password_expires_at=now - timedelta(hours=1),
    )
    legacy = _make_user(must_change_password=True, temporary_password_expires_at=None)
    naive_expired = _make_user(
        must_change_password=True,
        temporary_password_expires_at=(now - timedelta(seconds=1)).replace(tzinfo=None),
    )

    assert service.temporary_credential_expired(active, now=now) is False
    assert service.temporary_credential_expired(expired, now=now) is True
    assert service.temporary_credential_expired(explicit, now=now) is False
    assert service.temporary_credential_expired(legacy, now=now) is False
    assert service.temporary_credential_expired(naive_expired, now=now) is True


def test_temporary_credential_status_reports_pending_expired_none() -> None:
    now = utc_now()
    pending = _make_user(
        must_change_password=True,
        temporary_password_expires_at=now + timedelta(hours=1),
    )
    expired = _make_user(
        must_change_password=True,
        temporary_password_expires_at=now - timedelta(minutes=1),
    )
    none = _make_user(must_change_password=False)

    assert service.temporary_credential_status(pending) == "pending"
    assert service.temporary_credential_status(expired) == "expired"
    assert service.temporary_credential_status(none) == "none"


def test_expire_temporary_credential_revokes_sessions_and_audits() -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee = _make_user(
        role=UserRole.EMPLOYEE,
        must_change_password=True,
        temporary_password_expires_at=utc_now() + timedelta(hours=1),
    )
    db = MagicMock()

    with (
        patch.object(service, "get_employee_or_404", return_value=employee),
        patch.object(service, "revoke_all_user_sessions", return_value=2) as revoke_mock,
        patch.object(service, "record_audit_event") as audit_mock,
    ):
        expired_employee, revoked, expired_at = service.expire_temporary_credential(
            db, owner=owner, user_id=employee.id
        )

    assert expired_employee is employee
    assert revoked == 2
    assert expired_at <= utc_now()
    assert employee.temporary_password_expires_at == expired_at
    assert service.temporary_credential_status(employee) == "expired"
    revoke_mock.assert_called_once_with(db, employee.id)
    assert audit_mock.call_args.kwargs["action"] == "employee.temporary_credential_expired"
    assert audit_mock.call_args.kwargs["actor_id"] == owner.id
    db.commit.assert_called_once()


def test_expire_temporary_credential_rejects_missing_pending_credential() -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee = _make_user(role=UserRole.EMPLOYEE)
    db = MagicMock()

    with (
        patch.object(service, "get_employee_or_404", return_value=employee),
        pytest.raises(AppError) as conflict,
    ):
        service.expire_temporary_credential(db, owner=owner, user_id=employee.id)

    assert conflict.value.code == ErrorCode.CONFLICT
    db.commit.assert_not_called()


def test_expired_temporary_credential_is_blocked_even_for_password_change(
    test_settings: Settings,
) -> None:
    user = _make_user(
        role=UserRole.EMPLOYEE,
        perms=[PermissionCode.VIEW_PRODUCTS],
        must_change_password=True,
        temporary_password_expires_at=utc_now() - timedelta(minutes=1),
    )
    session_id = uuid.uuid4()
    token, _ = create_access_token(
        user_id=user.id,
        role=user.role,
        session_id=session_id,
        settings=test_settings,
    )
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    fake_db = SimpleNamespace(
        get=lambda _model, _key: SimpleNamespace(
            user_id=user.id,
            revoked_at=None,
            expires_at=utc_now() + timedelta(minutes=5),
        ),
        scalar=lambda _stmt: user,
    )

    for allow_pending in (False, True):
        with pytest.raises(AppError) as blocked:
            resolve_auth_context(
                credentials,
                fake_db,  # type: ignore[arg-type]
                test_settings,
                allow_password_change_pending=allow_pending,
            )
        assert blocked.value.code == ErrorCode.TEMPORARY_PASSWORD_EXPIRED


def test_login_blocks_expired_temporary_credential() -> None:
    user = _make_user(
        role=UserRole.EMPLOYEE,
        username="cashier1",
        must_change_password=True,
        temporary_password_expires_at=utc_now() - timedelta(seconds=1),
    )
    db = MagicMock()
    db.scalar.return_value = user

    with (
        patch.object(service, "record_audit_event") as audit_mock,
        patch.object(service, "_issue_session_tokens") as issue_mock,
        pytest.raises(AppError) as expired,
    ):
        service.authenticate_user(
            db,
            identifier="cashier1",
            password="SecretPass123!",
            settings=_settings(),
        )

    assert expired.value.code == ErrorCode.TEMPORARY_PASSWORD_EXPIRED
    issue_mock.assert_not_called()
    assert user.last_login_at is None
    audit_mock.assert_called_once()
    assert audit_mock.call_args.kwargs["action"] == "auth.login_blocked_temp_credential_expired"
    db.commit.assert_called_once()


def test_login_allows_pending_temporary_credential_before_expiry() -> None:
    expires_at = utc_now() + timedelta(hours=2)
    user = _make_user(
        role=UserRole.EMPLOYEE,
        perms=[PermissionCode.PROCESS_POS_SALES],
        username="cashier1",
        must_change_password=True,
        temporary_password_expires_at=expires_at,
    )
    db = MagicMock()
    db.scalar.return_value = user

    with patch.object(service, "record_audit_event"):
        tokens = service.authenticate_user(
            db,
            identifier="cashier1",
            password="SecretPass123!",
            settings=_settings(),
        )

    assert tokens.user.must_change_password is True
    assert tokens.user.temporary_password_expires_at == expires_at
    assert user.last_login_at is not None
    db.commit.assert_called_once()


def _payload_without_password() -> CreateEmployeeRequest:
    return CreateEmployeeRequest(
        full_name="Cashier One",
        username="cashier1",
        permissions=[PermissionCode.PROCESS_POS_SALES, PermissionCode.VIEW_PRODUCTS],
    )


def test_create_employee_without_password_generates_temporary_credential() -> None:
    owner = _make_user(role=UserRole.OWNER)
    db = MagicMock()
    captured: dict[str, User] = {}

    def _capture_add(obj: object) -> None:
        if isinstance(obj, User):
            obj.id = uuid.uuid4()
            captured["employee"] = obj

    db.add.side_effect = _capture_add

    with (
        patch.object(service, "_ensure_identifier_available") as ensure_available,
        patch.object(service, "generate_temporary_password", return_value="TempPass123!@#"),
        patch.object(service, "hash_password", return_value="argon2-hash") as hash_mock,
        patch.object(service, "record_audit_event") as audit_mock,
        patch.object(
            service, "get_employee_or_404", side_effect=lambda _db, _id: captured["employee"]
        ),
    ):
        employee, temporary_password, notification = service.create_employee(
            db, owner=owner, payload=_payload_without_password(), settings=_settings()
        )

    assert temporary_password == "TempPass123!@#"
    assert employee is captured["employee"]
    assert notification.channel == "in_app"
    assert notification.kind == "employee_welcome"
    assert notification.recipient_email is None
    assert notification.recipient_user_id == employee.id
    assert notification.status == "sent"
    assert "cashier1" in notification.body
    assert "TempPass123!@#" in notification.body
    assert employee.created_by_user_id == owner.id
    assert employee.must_change_password is True
    assert employee.temporary_password_expires_at is not None
    remaining = employee.temporary_password_expires_at - utc_now()
    assert timedelta(hours=23, minutes=55) < remaining <= timedelta(hours=24)
    assert employee.username == "cashier1"
    assert employee.role == UserRole.EMPLOYEE.value
    hash_mock.assert_called_once_with("TempPass123!@#")
    ensure_available.assert_called_once()

    permission_rows = [
        call.args[0]
        for call in db.add.call_args_list
        if isinstance(call.args[0], EmployeePermission)
    ]
    assert {row.permission_code for row in permission_rows} == {
        "process_pos_sales",
        "view_products",
    }
    assert all(row.granted_by == owner.id for row in permission_rows)

    audit_after = audit_mock.call_args.kwargs["after_data"]
    assert audit_after["username"] == "cashier1"
    assert audit_after["must_change_password"] is True
    assert audit_after["temporary_password_expires_at"] is not None
    assert "TempPass123!@#" not in str(audit_after)
    db.commit.assert_called_once()


def test_create_employee_notifies_email_with_username_and_temporary_password() -> None:
    owner = _make_user(role=UserRole.OWNER)
    db = MagicMock()
    captured: dict[str, User] = {}

    def _capture_add(obj: object) -> None:
        if isinstance(obj, User):
            obj.id = uuid.uuid4()
            captured["employee"] = obj

    db.add.side_effect = _capture_add
    payload = _payload_without_password().model_copy(
        update={"email": "cashier@shop.co.tz"}
    )

    with (
        patch.object(service, "_ensure_identifier_available"),
        patch.object(service, "generate_temporary_password", return_value="TempPass123!@#"),
        patch.object(service, "hash_password", return_value="argon2-hash"),
        patch.object(service, "record_audit_event") as audit_mock,
        patch.object(
            service, "get_employee_or_404", side_effect=lambda _db, _id: captured["employee"]
        ),
    ):
        employee, temporary_password, notification = service.create_employee(
            db, owner=owner, payload=payload, settings=_settings()
        )

    assert temporary_password == "TempPass123!@#"
    assert notification.channel == "email"
    assert notification.kind == "employee_welcome"
    assert notification.recipient_email == "cashier@shop.co.tz"
    assert notification.recipient_user_id == employee.id
    assert notification.status == "sent"
    assert "cashier1" in notification.body
    assert "cashier@shop.co.tz" in notification.body
    assert "TempPass123!@#" in notification.body
    audit_after = audit_mock.call_args.kwargs["after_data"]
    assert audit_after["credentials_notification_channel"] == "email"
    assert audit_after["credentials_notification_status"] == "sent"
    assert audit_after["credentials_notification_recipient"] == "cashier@shop.co.tz"
    assert audit_after["credentials_delivery_mode"] == "outbox"
    assert audit_after["temporary_password_included"] is True
    assert "TempPass123!@#" not in str(audit_after)


def test_create_employee_with_explicit_password_does_not_require_change() -> None:
    owner = _make_user(role=UserRole.OWNER)
    db = MagicMock()
    captured: dict[str, User] = {}

    def _capture_add(obj: object) -> None:
        if isinstance(obj, User):
            obj.id = uuid.uuid4()
            captured["employee"] = obj

    db.add.side_effect = _capture_add
    payload = _payload_without_password().model_copy(update={"password": "KnownPass123!"})

    with (
        patch.object(service, "_ensure_identifier_available"),
        patch.object(service, "hash_password", return_value="argon2-hash") as hash_mock,
        patch.object(service, "record_audit_event"),
        patch.object(
            service, "get_employee_or_404", side_effect=lambda _db, _id: captured["employee"]
        ),
    ):
        employee, temporary_password, notification = service.create_employee(
            db, owner=owner, payload=payload, settings=_settings()
        )

    assert temporary_password is None
    assert "Temporary password:" not in notification.body
    assert "cashier1" in notification.body
    assert employee.must_change_password is False
    assert employee.temporary_password_expires_at is None
    hash_mock.assert_called_once_with("KnownPass123!")


def test_deactivating_employee_revokes_sessions_and_keeps_history() -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee = _make_user(role=UserRole.EMPLOYEE, username="cashier1")
    db = MagicMock()
    payload = UpdateEmployeeRequest(is_active=False, reason="Employment ended")

    with (
        patch.object(service, "get_employee_or_404", return_value=employee),
        patch.object(service, "revoke_all_user_sessions", return_value=2) as revoke_mock,
        patch.object(service, "record_audit_event") as audit_mock,
    ):
        updated = service.update_employee(db, owner=owner, user_id=employee.id, payload=payload)

    assert updated.is_active is False
    assert updated.account_status == "disabled"
    revoke_mock.assert_called_once_with(db, employee.id)
    db.delete.assert_not_called()
    audit_mock.assert_called_once()
    assert audit_mock.call_args.kwargs["action"] == "employee.deactivated"
    assert audit_mock.call_args.kwargs["after_data"]["revoked_sessions"] == 2


def test_reactivating_employee_is_a_distinct_audit_action() -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee = _make_user(
        role=UserRole.EMPLOYEE,
        username="cashier1",
        is_active=False,
    )
    db = MagicMock()
    payload = UpdateEmployeeRequest(is_active=True, reason="Employment restored")

    with (
        patch.object(service, "get_employee_or_404", return_value=employee),
        patch.object(service, "revoke_all_user_sessions") as revoke_mock,
        patch.object(service, "record_audit_event") as audit_mock,
    ):
        updated = service.update_employee(db, owner=owner, user_id=employee.id, payload=payload)

    assert updated.is_active is True
    assert updated.account_status == "active"
    revoke_mock.assert_not_called()
    audit_mock.assert_called_once()
    assert audit_mock.call_args.kwargs["action"] == "employee.reactivated"
    assert audit_mock.call_args.kwargs["after_data"]["account_status"] == "active"


def test_delete_employee_removes_account_and_audits() -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee = _make_user(
        role=UserRole.EMPLOYEE,
        username="cashier1",
        perms=[PermissionCode.VIEW_PRODUCTS, PermissionCode.PROCESS_POS_SALES],
    )
    db = MagicMock()
    db.scalar.return_value = 0

    with (
        patch.object(service, "get_employee_or_404", return_value=employee),
        patch.object(service, "revoke_all_user_sessions", return_value=2) as revoke_mock,
        patch.object(service, "record_audit_event") as audit_mock,
    ):
        employee_id, revoked, permissions = service.delete_employee(
            db, owner=owner, user_id=employee.id, reason="Left the shop"
        )

    assert employee_id == employee.id
    assert revoked == 2
    assert permissions == 2
    revoke_mock.assert_called_once_with(db, employee.id)
    db.delete.assert_called_once_with(employee)
    db.commit.assert_called_once()
    audit_mock.assert_called_once()
    assert audit_mock.call_args.kwargs["action"] == "employee.deleted"
    assert audit_mock.call_args.kwargs["entity_id"] == employee.id
    assert audit_mock.call_args.kwargs["reason"] == "Left the shop"
    assert audit_mock.call_args.kwargs["before_data"]["username"] == "cashier1"
    assert audit_mock.call_args.kwargs["after_data"]["deleted"] is True


def test_delete_employee_with_sales_history_is_blocked() -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee = _make_user(role=UserRole.EMPLOYEE, username="cashier1")
    db = MagicMock()
    db.scalar.return_value = 3

    with (
        patch.object(service, "get_employee_or_404", return_value=employee),
        patch.object(service, "revoke_all_user_sessions") as revoke_mock,
        patch.object(service, "record_audit_event") as audit_mock,
        pytest.raises(AppError) as exc,
    ):
        service.delete_employee(db, owner=owner, user_id=employee.id)

    assert exc.value.code == ErrorCode.CONFLICT
    assert "sales history" in exc.value.message.lower()
    revoke_mock.assert_not_called()
    audit_mock.assert_not_called()
    db.delete.assert_not_called()
    db.commit.assert_not_called()


def test_reset_password_generates_temporary_or_accepts_explicit_password() -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee = _make_user(role=UserRole.EMPLOYEE)
    db = MagicMock()
    custom_settings = _settings().model_copy(update={"temporary_password_expire_hours": 2})

    with (
        patch.object(service, "get_employee_or_404", return_value=employee),
        patch.object(service, "generate_temporary_password", return_value="TempReset123!"),
        patch.object(service, "hash_password", return_value="hash-one") as hash_mock,
        patch.object(service, "revoke_all_user_sessions", return_value=3),
        patch.object(service, "record_audit_event") as audit_mock,
    ):
        revoked, temp, must_change, temp_expires_at, notification = (
            service.reset_employee_password(
                db,
                owner=owner,
                user_id=employee.id,
                payload=ResetPasswordRequest(reason="Forgot password"),
                settings=custom_settings,
            )
        )

    assert (revoked, temp, must_change) == (3, "TempReset123!", True)
    assert notification.kind == "employee_password_reset"
    assert "TempReset123!" in notification.body
    assert temp_expires_at is not None
    assert timedelta(hours=1, minutes=55) < temp_expires_at - utc_now() <= timedelta(hours=2)
    assert employee.temporary_password_expires_at == temp_expires_at
    assert employee.password_hash == "hash-one"
    assert employee.must_change_password is True
    hash_mock.assert_called_once_with("TempReset123!")
    assert "TempReset123!" not in str(audit_mock.call_args.kwargs["after_data"])

    with (
        patch.object(service, "get_employee_or_404", return_value=employee),
        patch.object(service, "hash_password", return_value="hash-two") as hash_mock,
        patch.object(service, "revoke_all_user_sessions", return_value=1),
        patch.object(service, "record_audit_event"),
    ):
        revoked, temp, must_change, temp_expires_at, notification = (
            service.reset_employee_password(
                db,
                owner=owner,
                user_id=employee.id,
                payload=ResetPasswordRequest(new_password="NewSecret123!"),
                settings=_settings(),
            )
        )

    assert (revoked, temp, must_change, temp_expires_at) == (1, None, False, None)
    assert "Temporary password:" not in notification.body
    assert employee.temporary_password_expires_at is None
    assert employee.password_hash == "hash-two"
    assert employee.must_change_password is False
    hash_mock.assert_called_once_with("NewSecret123!")


def test_change_password_clears_flag_revokes_sessions_and_reissues_tokens() -> None:
    created_by = uuid.uuid4()
    user = _make_user(
        role=UserRole.EMPLOYEE,
        perms=[PermissionCode.PROCESS_POS_SALES],
        must_change_password=True,
        temporary_password_expires_at=utc_now() + timedelta(hours=1),
        username="cashier1",
        created_by_user_id=created_by,
    )
    auth = _auth_for(user)
    db = MagicMock()
    db.scalar.return_value = user
    issued = MagicMock(spec=AuthTokenResponse)
    new_session = SimpleNamespace(id=uuid.uuid4())
    payload = ChangePasswordRequest(
        current_password="TempPass123!@#", new_password="StrongNewPass123!"
    )

    with (
        patch.object(service, "verify_password", return_value=False),
    ):
        with pytest.raises(AppError) as wrong:
            service.change_password(db, auth=auth, payload=payload, settings=_settings())
        assert wrong.value.code == ErrorCode.UNAUTHORIZED

    with (
        patch.object(service, "verify_password", return_value=True),
        patch.object(service, "hash_password", return_value="new-argon2-hash") as hash_mock,
        patch.object(service, "revoke_all_user_sessions", return_value=2) as revoke_mock,
        patch.object(service, "_issue_session_tokens", return_value=(new_session, issued)),
        patch.object(service, "record_audit_event") as audit_mock,
    ):
        tokens = service.change_password(db, auth=auth, payload=payload, settings=_settings())

    assert tokens is issued
    assert user.must_change_password is False
    assert user.temporary_password_expires_at is None
    assert user.password_hash == "new-argon2-hash"
    hash_mock.assert_called_once_with("StrongNewPass123!")
    revoke_mock.assert_called_once_with(db, user.id)
    assert audit_mock.call_args.kwargs["action"] == "auth.password_changed"
    db.commit.assert_called_once()


def test_change_password_rejects_reusing_current_password() -> None:
    user = _make_user(role=UserRole.EMPLOYEE, must_change_password=True)
    db = MagicMock()
    db.scalar.return_value = user
    payload = ChangePasswordRequest(
        current_password="SamePassword123!", new_password="SamePassword123!"
    )
    with (
        patch.object(service, "verify_password", return_value=True),
        pytest.raises(AppError) as same,
    ):
        service.change_password(db, auth=_auth_for(user), payload=payload, settings=_settings())
    assert same.value.code == ErrorCode.VALIDATION_ERROR


def test_change_password_rejects_expired_temporary_credential() -> None:
    user = _make_user(
        role=UserRole.EMPLOYEE,
        must_change_password=True,
        temporary_password_expires_at=utc_now() - timedelta(minutes=1),
    )
    db = MagicMock()
    db.scalar.return_value = user
    payload = ChangePasswordRequest(
        current_password="SecretPass123!", new_password="StrongNewPass123!"
    )
    with (
        patch.object(service, "revoke_all_user_sessions", return_value=1) as revoke_mock,
        pytest.raises(AppError) as expired,
    ):
        service.change_password(db, auth=_auth_for(user), payload=payload, settings=_settings())
    assert expired.value.code == ErrorCode.TEMPORARY_PASSWORD_EXPIRED
    revoke_mock.assert_called_once_with(db, user.id)
    assert user.must_change_password is True
    db.commit.assert_called_once()


def test_list_employee_activity_checks_employee_and_returns_events() -> None:
    employee_id = uuid.uuid4()
    event = AuditLog(
        id=uuid.uuid4(),
        actor_id=employee_id,
        action="auth.login",
        entity_type="user",
        entity_id=str(employee_id),
        before_data=None,
        after_data={"device_info": "Android"},
        reason=None,
        correlation_id="corr-1",
        created_at=utc_now(),
    )
    db = MagicMock()
    db.scalars.return_value.all.return_value = [event]

    with patch.object(service, "get_employee_or_404") as get_employee:
        events = service.list_employee_activity(db, user_id=employee_id, limit=10, offset=5)

    get_employee.assert_called_once_with(db, employee_id)
    assert events == [event]


# --------------------------------------------------------------------------- #
# API routes
# --------------------------------------------------------------------------- #
def test_owner_creates_employee_api_returns_temp_password_once(
    test_settings: Settings,
) -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee = _make_user(
        role=UserRole.EMPLOYEE,
        perms=[PermissionCode.PROCESS_POS_SALES],
        must_change_password=True,
        temporary_password_expires_at=utc_now() + timedelta(hours=24),
        username="cashier1",
        created_by_user_id=owner.id,
    )
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(owner)

    notification = SimpleNamespace(
        id=uuid.uuid4(),
        channel="email",
        status="sent",
        recipient_email="cashier@shop.co.tz",
    )
    with (
        patch(
            "app.modules.identity.router.create_employee",
            return_value=(employee, "TempPass123!@#", notification),
        ) as mocked,
        TestClient(app) as client,
    ):
        response = client.post(
            "/api/v1/employees",
            json={
                "full_name": "Cashier One",
                "username": "cashier1",
                "permissions": ["process_pos_sales"],
            },
        )

    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "cashier1"
    assert body["must_change_password"] is True
    assert body["temporary_password"] == "TempPass123!@#"
    assert body["temporary_password_expires_at"] is not None
    assert body["created_by_user_id"] == str(owner.id)
    assert body["credentials_notification"]["channel"] == "email"
    assert body["credentials_notification"]["status"] == "sent"
    assert body["credentials_notification"]["recipient_email"] == "cashier@shop.co.tz"
    assert body["credentials_notification"]["delivery_mode"] == test_settings.email_delivery_mode
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"
    assert "password_hash" not in body
    mocked.assert_called_once()


def test_employee_cannot_create_employees(test_settings: Settings) -> None:
    employee = _make_user(role=UserRole.EMPLOYEE, perms=[PermissionCode.VIEW_PRODUCTS])
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(employee)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/employees",
            json={"full_name": "Another Employee", "username": "another1"},
        )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED


def test_delete_employee_api_owner_only_and_listed_in_swagger(
    test_settings: Settings,
) -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee_id = uuid.uuid4()
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(owner)

    with (
        patch(
            "app.modules.identity.router.delete_employee",
            return_value=(employee_id, 1, 2),
        ) as mocked,
        TestClient(app) as client,
    ):
        response = client.delete(
            f"/api/v1/employees/{employee_id}",
            params={"reason": "Left the shop"},
        )
        schema = client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    body = response.json()
    assert body["employee_id"] == str(employee_id)
    assert body["revoked_sessions"] == 1
    assert body["deleted_permissions"] == 2
    assert "deleted" in body["message"].lower()
    mocked.assert_called_once()
    assert mocked.call_args.kwargs["reason"] == "Left the shop"

    assert schema.status_code == 200
    paths = schema.json()["paths"]
    assert "delete" in paths["/api/v1/employees/{user_id}"]
    assert paths["/api/v1/employees/{user_id}"]["delete"]["tags"] == ["Employees"]

    employee = _make_user(role=UserRole.EMPLOYEE, username="cashier1")
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(employee)
    with TestClient(app) as client:
        denied = client.delete(f"/api/v1/employees/{employee_id}")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED


def test_register_cannot_create_extra_accounts_after_bootstrap(
    test_settings: Settings,
) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    with (
        patch(
            "app.modules.identity.router.bootstrap_owner",
            side_effect=AppError(
                ErrorCode.CONFLICT,
                "Owner account has already been initialized.",
                409,
            ),
        ),
        TestClient(app) as client,
    ):
        response = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Second User",
                "username": "second1",
                "password": "SecretPass123!",
            },
        )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == ErrorCode.CONFLICT


def test_reset_password_api_returns_temporary_credential_with_no_store(
    test_settings: Settings,
) -> None:
    owner = _make_user(role=UserRole.OWNER)
    expires_at = utc_now() + timedelta(hours=24)
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(owner)

    notification = SimpleNamespace(
        id=uuid.uuid4(),
        channel="in_app",
        status="sent",
        recipient_email=None,
    )
    with (
        patch(
            "app.modules.identity.router.reset_employee_password",
            return_value=(2, "TempReset123!", True, expires_at, notification),
        ) as mocked,
        TestClient(app) as client,
    ):
        response = client.post(
            f"/api/v1/employees/{uuid.uuid4()}/reset-password",
            json={"reason": "Forgot password"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["revoked_sessions"] == 2
    assert body["must_change_password"] is True
    assert body["temporary_password"] == "TempReset123!"
    assert body["temporary_password_expires_at"] is not None
    assert body["credentials_notification"]["channel"] == "in_app"
    assert body["credentials_notification"]["status"] == "sent"
    assert "Revoked 2 active session" in body["message"]
    assert "Temporary password expires at" in body["message"]
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"
    mocked.assert_called_once()
    assert mocked.call_args.kwargs["settings"] is test_settings


def test_temporary_credential_status_api_owner_only(test_settings: Settings) -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee = _make_user(
        role=UserRole.EMPLOYEE,
        must_change_password=True,
        temporary_password_expires_at=utc_now() + timedelta(hours=2),
    )
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(owner)

    with (
        patch("app.modules.identity.router.get_employee_or_404", return_value=employee),
        TestClient(app) as client,
    ):
        response = client.get(f"/api/v1/employees/{employee.id}/temporary-credential")

    assert response.status_code == 200
    body = response.json()
    assert body["employee_id"] == str(employee.id)
    assert body["status"] == "pending"
    assert body["must_change_password"] is True
    assert body["temporary_password_expires_at"] is not None
    assert "temporary_password" not in body

    employee_actor = _make_user(role=UserRole.EMPLOYEE, perms=[PermissionCode.VIEW_PRODUCTS])
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(employee_actor)
    with TestClient(app) as client:
        denied = client.get(f"/api/v1/employees/{employee.id}/temporary-credential")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED


def test_expire_temporary_credential_api_owner_only(test_settings: Settings) -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee = _make_user(
        role=UserRole.EMPLOYEE,
        must_change_password=True,
        temporary_password_expires_at=utc_now() + timedelta(hours=2),
    )
    expired_at = utc_now()
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(owner)

    with (
        patch(
            "app.modules.identity.router.expire_temporary_credential",
            return_value=(employee, 1, expired_at),
        ) as mocked,
        TestClient(app) as client,
    ):
        response = client.post(f"/api/v1/employees/{employee.id}/temporary-credential/expire")

    assert response.status_code == 200
    body = response.json()
    assert body["employee_id"] == str(employee.id)
    assert body["status"] == "expired"
    assert body["revoked_sessions"] == 1
    assert body["temporary_password_expires_at"] is not None
    assert "Revoked 1 active session" in body["message"]
    mocked.assert_called_once()
    assert mocked.call_args.kwargs["owner"] == owner

    employee_actor = _make_user(role=UserRole.EMPLOYEE, perms=[PermissionCode.VIEW_PRODUCTS])
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(employee_actor)
    with TestClient(app) as client:
        denied = client.post(f"/api/v1/employees/{employee.id}/temporary-credential/expire")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED


def test_employee_activity_api_owner_only(test_settings: Settings) -> None:
    owner = _make_user(role=UserRole.OWNER)
    employee_id = uuid.uuid4()
    event = AuditLog(
        id=uuid.uuid4(),
        actor_id=employee_id,
        action="auth.login",
        entity_type="user",
        entity_id=str(employee_id),
        before_data=None,
        after_data={"device_info": "Android"},
        reason=None,
        correlation_id="corr-1",
        created_at=utc_now(),
    )
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(owner)

    with (
        patch("app.modules.identity.router.list_employee_activity", return_value=[event]) as mocked,
        TestClient(app) as client,
    ):
        response = client.get(f"/api/v1/employees/{employee_id}/activity?limit=10&offset=0")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["action"] == "auth.login"
    assert body[0]["correlation_id"] == "corr-1"
    mocked.assert_called_once()

    employee = _make_user(role=UserRole.EMPLOYEE, perms=[PermissionCode.VIEW_PRODUCTS])
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(employee)
    with TestClient(app) as client:
        denied = client.get(f"/api/v1/employees/{employee_id}/activity")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED


def test_change_password_api_works_for_pending_first_login(
    test_settings: Settings,
) -> None:
    employee = _make_user(
        role=UserRole.EMPLOYEE,
        perms=[PermissionCode.PROCESS_POS_SALES],
        must_change_password=True,
        username="cashier1",
    )
    expected_user = employee
    expected_user.must_change_password = False
    expected = AuthTokenResponse(
        access_token="fresh-access",
        refresh_token="fresh-refresh-token-value",
        expires_in=900,
        user=service.build_user_summary(expected_user),
    )
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_auth_context_allow_password_change] = lambda: _auth_for(employee)

    with (
        patch("app.modules.identity.router.change_password", return_value=expected) as mocked,
        TestClient(app) as client,
    ):
        response = client.post(
            "/api/v1/auth/change-password",
            json={
                "current_password": "TempPass123!@#",
                "new_password": "StrongNewPass123!",
            },
        )
        invalid = client.post(
            "/api/v1/auth/change-password",
            json={"current_password": "TempPass123!@#", "new_password": "short"},
        )

    assert response.status_code == 200
    assert response.json()["access_token"] == "fresh-access"
    mocked.assert_called_once()
    assert invalid.status_code == 422


def test_login_response_prevents_credential_caching(test_settings: Settings) -> None:
    owner = _make_user(role=UserRole.OWNER)
    expected = AuthTokenResponse(
        access_token="fake-access",
        refresh_token="fake-refresh-token-value",
        expires_in=900,
        user=service.build_user_summary(owner),
    )
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_settings] = lambda: test_settings

    with (
        patch("app.modules.identity.router.authenticate_user", return_value=expected),
        TestClient(app) as client,
    ):
        response = client.post(
            "/api/v1/auth/login",
            json={"identifier": "owner@shop.co.tz", "password": "SecretPass123!"},
        )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"


def test_catalogue_reads_require_view_permission_and_alias_route_resolves(
    test_settings: Settings,
) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None

    employee = _make_user(role=UserRole.EMPLOYEE, perms=[])
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(employee)
    with TestClient(app) as client:
        denied = client.get("/api/v1/products")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    viewer = _make_user(role=UserRole.EMPLOYEE, perms=[PermissionCode.VIEW_PRODUCTS])
    app.dependency_overrides[get_auth_context] = lambda: _auth_for(viewer)
    with (
        patch.object(catalogue_service, "list_products", return_value=[]) as list_mock,
        TestClient(app) as client,
    ):
        allowed = client.get("/api/v1/products?search=soda")
    assert allowed.status_code == 200
    assert allowed.json() == []
    list_mock.assert_called_once()

    with (
        patch.object(
            catalogue_service,
            "resolve_barcode",
            side_effect=AppError(ErrorCode.NOT_FOUND, "Barcode not found.", 404),
        ) as resolve_mock,
        TestClient(app) as client,
    ):
        alias = client.get("/api/v1/barcodes/200123456789/resolve")
        legacy = client.get("/api/v1/barcodes/200123456789")
    assert alias.status_code == 404
    assert legacy.status_code == 404
    assert resolve_mock.call_count == 2
    assert resolve_mock.call_args.kwargs["barcode_value"] == "200123456789"


def _settings() -> Settings:
    return Settings(
        app_env="test",
        secret_key="test-secret-key-for-jwt-unit-tests-123456",
        access_token_expire_minutes=15,
        reauth_token_expire_minutes=5,
        _env_file=None,
    )
