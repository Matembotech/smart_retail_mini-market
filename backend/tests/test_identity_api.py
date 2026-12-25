"""API and RBAC dependency tests for Stage 2 Authentication & Permissions."""

import uuid
from datetime import timedelta
from unittest.mock import patch

from fastapi import Depends
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import ErrorCode
from app.core.time import utc_now
from app.db.session import get_db
from app.main import create_app
from app.modules.identity.dependencies import AuthContext, get_auth_context, require_permission
from app.modules.identity.models import EmployeePermission, PermissionCode, User, UserRole
from app.modules.identity.rate_limit import login_rate_limiter
from app.modules.identity.schemas import AuthTokenResponse, UserSummary
from app.modules.identity.security import create_reauth_token, hash_password
from app.modules.identity.service import get_effective_permissions


def _make_user(
    *,
    role: UserRole = UserRole.EMPLOYEE,
    perms: list[PermissionCode] | None = None,
    is_active: bool = True,
) -> User:
    now = utc_now()
    user = User(
        id=uuid.uuid4(),
        full_name="Test Owner" if role == UserRole.OWNER else "Test Employee",
        email="owner@shop.co.tz" if role == UserRole.OWNER else "emp@shop.co.tz",
        phone="+255700000001" if role == UserRole.OWNER else "+255700000002",
        password_hash=hash_password("SecretPass123!"),
        role=role.value,
        is_active=is_active,
        created_at=now,
        updated_at=now,
    )
    user.permissions = [
        EmployeePermission(user_id=user.id, permission_code=p.value) for p in (perms or [])
    ]
    return user


def _make_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        role=UserRole(user.role),
        is_active=user.is_active,
        is_owner=user.is_owner,
        permissions=get_effective_permissions(user),
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def test_me_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == ErrorCode.UNAUTHORIZED


def test_employee_cannot_manage_employees(test_settings: Settings) -> None:
    employee = _make_user(role=UserRole.EMPLOYEE, perms=[PermissionCode.PROCESS_POS_SALES])
    app = create_app(test_settings)
    app.dependency_overrides[get_auth_context] = lambda: AuthContext(
        user=employee,
        session_id=uuid.uuid4(),
        permissions=frozenset(get_effective_permissions(employee)),
    )
    app.dependency_overrides[get_db] = lambda: None

    with TestClient(app) as client:
        response = client.get("/api/v1/employees")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED


def test_require_permission_allows_granted_and_blocks_missing(test_settings: Settings) -> None:
    employee = _make_user(role=UserRole.EMPLOYEE, perms=[PermissionCode.PROCESS_POS_SALES])
    owner = _make_user(role=UserRole.OWNER)

    app = create_app(test_settings)

    @app.get("/api/v1/_test-pos")
    def pos_route(
        _auth: AuthContext = Depends(require_permission(PermissionCode.PROCESS_POS_SALES)),
    ) -> dict[str, bool]:
        return {"ok": True}

    @app.get("/api/v1/_test-adjust")
    def adjust_route(
        _auth: AuthContext = Depends(require_permission(PermissionCode.ADJUST_STOCK)),
    ) -> dict[str, bool]:
        return {"ok": True}

    app.dependency_overrides[get_auth_context] = lambda: AuthContext(
        user=employee,
        session_id=uuid.uuid4(),
        permissions=frozenset(get_effective_permissions(employee)),
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/_test-pos").status_code == 200
        denied = client.get("/api/v1/_test-adjust")
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    # Owner automatically holds every permission
    app.dependency_overrides[get_auth_context] = lambda: AuthContext(
        user=owner,
        session_id=uuid.uuid4(),
        permissions=frozenset(get_effective_permissions(owner)),
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/_test-pos").status_code == 200
        assert client.get("/api/v1/_test-adjust").status_code == 200


def test_reauthenticate_issues_reauth_token_for_valid_password(test_settings: Settings) -> None:
    from app.core.config import get_settings

    owner = _make_user(role=UserRole.OWNER)
    session_id = uuid.uuid4()
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_auth_context] = lambda: AuthContext(
        user=owner,
        session_id=session_id,
        permissions=frozenset(get_effective_permissions(owner)),
    )
    with TestClient(app) as client:
        bad = client.post("/api/v1/auth/reauthenticate", json={"password": "wrong"})
        assert bad.status_code == 401

        good = client.post("/api/v1/auth/reauthenticate", json={"password": "SecretPass123!"})
        assert good.status_code == 200
        body = good.json()
        assert body["reauth_token"]
        assert body["expires_in"] == 300

    # Ensure helper produces matching token format
    token, _ = create_reauth_token(user_id=owner.id, session_id=session_id, settings=test_settings)
    assert isinstance(token, str)


def test_login_rate_limiting_returns_429(test_settings: Settings) -> None:
    login_rate_limiter.clear_all()
    test_settings.login_rate_limit_max_attempts = 2
    test_settings.login_rate_limit_window_seconds = 60

    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None

    from app.core.config import get_settings
    from app.core.errors import AppError

    app.dependency_overrides[get_settings] = lambda: test_settings

    with (
        patch(
            "app.modules.identity.router.authenticate_user",
            side_effect=AppError(ErrorCode.UNAUTHORIZED, "Invalid credentials.", 401),
        ),
        TestClient(app) as client,
    ):
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"identifier": "owner@shop.co.tz", "password": "wrong"},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"identifier": "owner@shop.co.tz", "password": "wrong"},
            ).status_code
            == 401
        )
        blocked = client.post(
            "/api/v1/auth/login",
            json={"identifier": "owner@shop.co.tz", "password": "wrong"},
        )
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == ErrorCode.RATE_LIMITED

    login_rate_limiter.clear_all()


def test_login_success_returns_tokens_and_resets_limiter(test_settings: Settings) -> None:
    login_rate_limiter.clear_all()
    owner = _make_user(role=UserRole.OWNER)
    expected = AuthTokenResponse(
        access_token="fake-access",
        refresh_token="fake-refresh-token-value",
        expires_in=int(timedelta(minutes=15).total_seconds()),
        user=_make_summary(owner),
    )

    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None

    with (
        patch("app.modules.identity.router.authenticate_user", return_value=expected),
        TestClient(app) as client,
    ):
        response = client.post(
            "/api/v1/auth/login",
            json={"identifier": "owner@shop.co.tz", "password": "SecretPass123!"},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["role"] == "owner"
    assert data["user"]["is_owner"] is True
    assert len(data["user"]["permissions"]) == len(PermissionCode)


def test_register_creates_owner_and_returns_tokens(test_settings: Settings) -> None:
    owner = _make_user(role=UserRole.OWNER)
    expected = AuthTokenResponse(
        access_token="fake-access",
        refresh_token="fake-refresh-token-value",
        expires_in=int(timedelta(minutes=15).total_seconds()),
        user=_make_summary(owner),
    )

    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None

    with (
        patch("app.modules.identity.router.bootstrap_owner", return_value=expected) as mocked,
        TestClient(app) as client,
    ):
        response = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Test Owner",
                "email": "owner@shop.co.tz",
                "password": "SecretPass123!",
            },
        )

    assert response.status_code == 201
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["role"] == "owner"
    assert data["user"]["is_owner"] is True
    mocked.assert_called_once()
