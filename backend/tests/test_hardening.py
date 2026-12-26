"""Tests for Stage 10 hardening: DELETE products/categories (incl. 409 CONFLICT),
POST /products/{id}/image (mocked Cloudinary), POST /notifications/{id}/read & read-all."""

import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import status
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.time import utc_now
from app.db.session import get_db
from app.main import create_app
from app.modules.catalogue import service as catalogue_service
from app.modules.identity.dependencies import AuthContext, get_auth_context
from app.modules.identity.models import PermissionCode, UserRole

# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _make_owner_auth() -> AuthContext:
    user = SimpleNamespace(
        id=uuid.uuid4(),
        role=UserRole.OWNER,
        is_active=True,
        full_name="Test Owner",
    )
    return AuthContext(
        user=user,  # type: ignore[arg-type]
        session_id=uuid.uuid4(),
        permissions=frozenset({PermissionCode.MANAGE_PRODUCTS_PRICES}),
    )


def _make_app(test_settings: Settings):
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_auth_context] = lambda: _make_owner_auth()
    return app


# --------------------------------------------------------------------------- #
# DELETE /products/{id}
# --------------------------------------------------------------------------- #


def test_delete_product_success(test_settings: Settings) -> None:
    product_id = uuid.uuid4()
    app = _make_app(test_settings)

    product_obj = SimpleNamespace(id=product_id, image_public_id=None)

    with (
        patch.object(catalogue_service, "get_product_or_404", return_value=product_obj),
        patch.object(
            catalogue_service,
            "delete_product",
            return_value="smart-retail/products/product-abc-1234",
        ),
        TestClient(app) as client,
    ):
        response = client.delete(f"/api/v1/products/{product_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Product deleted."
    assert body["product_id"] == str(product_id)


def test_delete_product_409_conflict(test_settings: Settings) -> None:
    product_id = uuid.uuid4()
    app = _make_app(test_settings)

    with patch.object(
        catalogue_service,
        "delete_product",
        side_effect=AppError(
            ErrorCode.CONFLICT,
            "Cannot delete this product because it is referenced by existing "
            "sales, purchases, or inventory records. Deactivate it instead.",
            status.HTTP_409_CONFLICT,
        ),
    ), TestClient(app) as client:
        response = client.delete(f"/api/v1/products/{product_id}")

    assert response.status_code == 409
    body = response.json()
    assert body["error"]["code"] == ErrorCode.CONFLICT
    assert "referenced by existing" in body["error"]["message"]


def test_delete_product_not_found(test_settings: Settings) -> None:
    product_id = uuid.uuid4()
    app = _make_app(test_settings)

    with patch.object(
        catalogue_service,
        "delete_product",
        side_effect=AppError(
            ErrorCode.PRODUCT_NOT_FOUND, "Product not found.", 404
        ),
    ), TestClient(app) as client:
        response = client.delete(f"/api/v1/products/{product_id}")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == ErrorCode.PRODUCT_NOT_FOUND


# --------------------------------------------------------------------------- #
# DELETE /categories/{id}
# --------------------------------------------------------------------------- #


def test_delete_category_success(test_settings: Settings) -> None:
    category_id = uuid.uuid4()
    app = _make_app(test_settings)

    with patch.object(
        catalogue_service,
        "delete_category",
        return_value=None,
    ), TestClient(app) as client:
        response = client.delete(f"/api/v1/categories/{category_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Category deleted."
    assert body["category_id"] == str(category_id)


def test_delete_category_409_conflict(test_settings: Settings) -> None:
    category_id = uuid.uuid4()
    app = _make_app(test_settings)

    with patch.object(
        catalogue_service,
        "delete_category",
        side_effect=AppError(
            ErrorCode.CONFLICT,
            "Cannot delete this category because products still belong to it. "
            "Move those products or deactivate the category instead.",
            status.HTTP_409_CONFLICT,
        ),
    ), TestClient(app) as client:
        response = client.delete(f"/api/v1/categories/{category_id}")

    assert response.status_code == 409
    body = response.json()
    assert body["error"]["code"] == ErrorCode.CONFLICT
    assert "products still belong to it" in body["error"]["message"]


# --------------------------------------------------------------------------- #
# POST /products/{id}/image (mocked Cloudinary)
# --------------------------------------------------------------------------- #


def test_upload_product_image_success(test_settings: Settings) -> None:
    product_id = uuid.uuid4()
    now = utc_now()
    app = _make_app(test_settings)

    uploaded = SimpleNamespace(
        url="https://res.cloudinary.com/demo/image/upload/product-new.png",
        public_id="smart-retail/products/product-new-5678",
    )

    # Product-like object with all fields ProductDetailResponse needs,
    # including image_public_id that the endpoint accesses.
    product_obj = SimpleNamespace(
        id=product_id,
        name="Test Product",
        description=None,
        category_id=uuid.uuid4(),
        category=SimpleNamespace(id=uuid.uuid4(), name="Beverages", is_active=True),
        base_unit_id=uuid.uuid4(),
        base_unit=SimpleNamespace(
            id=uuid.uuid4(), name="Piece", symbol="pc", unit_kind="piece"
        ),
        cost_price=Decimal("500.00"),
        base_selling_price=Decimal("800.00"),
        image_url="https://old.cloudinary.com/image.png",
        image_public_id="smart-retail/products/product-abc-1234",
        is_active=True,
        created_at=now,
        updated_at=now,
        unit_conversions=[],
        barcodes=[],
    )

    fake_db = SimpleNamespace(commit=lambda: None, refresh=lambda x: None)
    app.dependency_overrides[get_db] = lambda: fake_db

    with (
        patch.object(catalogue_service, "get_product_or_404", return_value=product_obj),
        patch(
            "app.modules.catalogue.cloudinary_service.upload_product_image",
            return_value=uploaded,
        ),
        TestClient(app) as client,
    ):
        response = client.post(
            f"/api/v1/products/{product_id}/image",
            files={"file": ("test.png", b"fake-image-data", "image/png")},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["image_url"] == "https://res.cloudinary.com/demo/image/upload/product-new.png"


def test_upload_product_image_rejects_bad_format(test_settings: Settings) -> None:
    product_id = uuid.uuid4()
    product_obj = SimpleNamespace(id=product_id, image_public_id=None)
    app = _make_app(test_settings)

    fake_db = SimpleNamespace(commit=lambda: None, refresh=lambda x: None)
    app.dependency_overrides[get_db] = lambda: fake_db

    with patch.object(catalogue_service, "get_product_or_404", return_value=product_obj), \
         TestClient(app) as client:
        response = client.post(
            f"/api/v1/products/{product_id}/image",
            files={"file": ("test.txt", b"not an image", "text/plain")},
        )

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == ErrorCode.VALIDATION_ERROR


# --------------------------------------------------------------------------- #
# POST /notifications/{id}/read & POST /notifications/read-all
# --------------------------------------------------------------------------- #


def test_mark_notification_read_success(test_settings: Settings) -> None:
    from app.modules.notifications import service as notification_service
    from app.modules.notifications.models import Notification, NotificationStatus

    notification_id = uuid.uuid4()
    now = utc_now()
    notification = Notification(
        id=notification_id,
        channel="in_app",
        kind="system",
        recipient_user_id=uuid.uuid4(),
        subject="Test notification",
        body="Hello",
        status=NotificationStatus.SENT,
        attempts=1,
        max_attempts=1,
        sent_at=now,
        created_at=now,
        updated_at=now,
    )
    app = _make_app(test_settings)

    with patch.object(
        notification_service, "mark_notification_read", return_value=notification
    ), TestClient(app) as client:
        response = client.post(f"/api/v1/notifications/{notification_id}/read")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(notification_id)
    assert body["subject"] == "Test notification"


def test_mark_notification_read_not_found(test_settings: Settings) -> None:
    from app.modules.notifications import service as notification_service

    notification_id = uuid.uuid4()
    app = _make_app(test_settings)

    with patch.object(
        notification_service,
        "mark_notification_read",
        side_effect=AppError(
            ErrorCode.NOT_FOUND, "Notification not found.", 404
        ),
    ), TestClient(app) as client:
        response = client.post(f"/api/v1/notifications/{notification_id}/read")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == ErrorCode.NOT_FOUND


def test_mark_all_notifications_read(test_settings: Settings) -> None:
    from app.modules.notifications import service as notification_service

    app = _make_app(test_settings)

    with patch.object(
        notification_service,
        "mark_all_notifications_read",
        return_value=3,
    ), TestClient(app) as client:
        response = client.post("/api/v1/notifications/read-all")

    assert response.status_code == 200
    body = response.json()
    assert body["updated"] == 3
    assert body["message"] == "Notifications marked as read."


# --------------------------------------------------------------------------- #
# DELETE endpoints require owner
# --------------------------------------------------------------------------- #


def test_delete_endpoints_require_owner(test_settings: Settings) -> None:
    employee = SimpleNamespace(
        id=uuid.uuid4(),
        role=UserRole.EMPLOYEE,
        is_active=True,
        full_name="Test Employee",
    )
    employee_auth = AuthContext(
        user=employee,  # type: ignore[arg-type]
        session_id=uuid.uuid4(),
        permissions=frozenset(),
    )

    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_auth_context] = lambda: employee_auth

    with TestClient(app) as client:
        response = client.delete(f"/api/v1/products/{uuid.uuid4()}")

    assert response.status_code == 403
    body = response.json()
    assert body["error"]["code"] == ErrorCode.PERMISSION_DENIED
