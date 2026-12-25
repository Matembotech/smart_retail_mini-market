"""Tests confirming Swagger UI and OpenAPI integration."""

from fastapi.testclient import TestClient


def test_swagger_ui_and_root_redirect(client: TestClient) -> None:
    root = client.get("/", follow_redirects=False)
    assert root.status_code == 307
    assert root.headers["location"] == "/docs"

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "swagger-ui" in docs.text.lower()
    assert "persistAuthorization" in docs.text


def test_openapi_schema_exposes_bearer_auth_and_routes(client: TestClient) -> None:
    resp = client.get("/api/v1/openapi.json")
    assert resp.status_code == 200
    schema = resp.json()

    schemes = schema["components"]["securitySchemes"]
    assert "BearerAuth" in schemes
    assert schemes["BearerAuth"]["type"] == "http"
    assert schemes["BearerAuth"]["scheme"] == "bearer"

    paths = schema["paths"]
    for expected in (
        "/health",
        "/health/ready",
        "/api/v1/status",
        "/api/v1/auth/register",
        "/api/v1/auth/bootstrap-owner",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
        "/api/v1/auth/change-password",
        "/api/v1/auth/reauthenticate",
        "/api/v1/me",
        "/api/v1/employees",
        "/api/v1/employees/{user_id}",
        "/api/v1/employees/{user_id}/permissions",
        "/api/v1/employees/{user_id}/activity",
        "/api/v1/employees/{user_id}/temporary-credential",
        "/api/v1/employees/{user_id}/temporary-credential/expire",
        "/api/v1/employees/{user_id}/reset-password",
        "/api/v1/categories",
        "/api/v1/categories/{category_id}",
        "/api/v1/units",
        "/api/v1/units/{unit_id}",
        "/api/v1/products",
        "/api/v1/products/{product_id}",
        "/api/v1/products/{product_id}/unit-conversions",
        "/api/v1/products/{product_id}/unit-conversions/{conversion_id}",
        "/api/v1/products/{product_id}/barcodes",
        "/api/v1/products/{product_id}/barcodes/{barcode_id}",
        "/api/v1/barcodes/{barcode_value}",
        "/api/v1/barcodes/{barcode_value}/resolve",
        "/api/v1/inventory",
        "/api/v1/inventory/{product_id}",
        "/api/v1/inventory/{product_id}/reorder-level",
        "/api/v1/inventory/adjust",
        "/api/v1/inventory/movements",
        "/api/v1/inventory/low-stock",
        "/api/v1/suppliers",
        "/api/v1/suppliers/{supplier_id}",
        "/api/v1/purchases",
        "/api/v1/purchases/{purchase_id}",
        "/api/v1/purchases/{purchase_id}/receive",
        "/api/v1/purchases/{purchase_id}/cancel",
        "/api/v1/sales",
        "/api/v1/sales/drafts",
        "/api/v1/sales/{sale_id}",
        "/api/v1/sales/{sale_id}/items",
        "/api/v1/sales/{sale_id}/discount",
        "/api/v1/sales/{sale_id}/complete",
        "/api/v1/sales/{sale_id}/receipt",
        "/api/v1/sales/{sale_id}/void",
        "/api/v1/sales/{sale_id}/refund",
        "/api/v1/sales/{sale_id}/payment-attempts",
        "/api/v1/sales/{sale_id}/payments",
        "/api/v1/payments/{payment_id}/provider-callback",
        "/api/v1/payments/{payment_id}/reconcile",
        "/api/v1/sync/sales",
        "/api/v1/sync/operations",
        "/api/v1/sync/operations/{operation_id}",
        "/api/v1/sync/operations/{operation_id}/resolve",
        "/api/v1/expense-categories",
        "/api/v1/expense-categories/{category_id}",
        "/api/v1/expenses",
        "/api/v1/expenses/{expense_id}",
        "/api/v1/expenses/summary",
        "/api/v1/dashboard/summary",
        "/api/v1/reports/monthly",
        "/api/v1/reports/monthly/generate",
        "/api/v1/reports/monthly/process-pending",
        "/api/v1/reports/monthly/{report_id}",
        "/api/v1/reports/monthly/{report_id}/retry",
        "/api/v1/reports/monthly/{report_id}/download",
        "/api/v1/notifications",
        "/api/v1/notifications/{notification_id}",
        "/api/v1/notifications/{notification_id}/retry",
        "/api/v1/notifications/process-due",
        "/api/v1/scheduler/status",
        "/api/v1/scheduler/run",
        "/api/v1/monitoring/operations",
        "/api/v1/audit-logs",
    ):
        assert expected in paths, f"Missing OpenAPI route: {expected}"

    # Protected route declares BearerAuth security requirement for Swagger Authorize button.
    me_security = paths["/api/v1/me"]["get"].get("security", [])
    assert {"BearerAuth": []} in me_security
    products_security = paths["/api/v1/products"]["get"].get("security", [])
    assert {"BearerAuth": []} in products_security

    # New Stage 4–9 request schemas document operational fields.
    components = schema["components"]["schemas"]
    conversion_create = components["UnitConversionCreateRequest"]["properties"]
    assert "selling_price" in conversion_create
    report_request = components["MonthlyReportGenerateRequest"]["properties"]
    assert "send_email" in report_request
    assert report_request["send_email"]["default"] is True

    # Catalogue pack-price changes document the re-authentication header requirement.
    conversion_post = paths["/api/v1/products/{product_id}/unit-conversions"]["post"]
    assert "X-Reauth-Token" in conversion_post.get("description", "")

    # Provider callback documents the HMAC signature header.
    callback_post = paths["/api/v1/payments/{payment_id}/provider-callback"]["post"]
    callback_headers = {
        param["name"].lower()
        for param in callback_post.get("parameters", [])
        if param.get("in") == "header"
    }
    assert "x-provider-signature" in callback_headers

    # Inventory adjustment and payment examples are usable directly in Swagger.
    adjustment_schema = components["StockAdjustmentRequest"]
    assert "example" in adjustment_schema or "examples" in adjustment_schema
    payment_schema = components["PaymentAttemptRequest"]
    assert "example" in payment_schema or "examples" in payment_schema
