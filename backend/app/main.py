"""FastAPI application factory and entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.api.health import router as health_router
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import CorrelationIdMiddleware, SecurityHeadersMiddleware
from app.db.session import dispose_engine
from app.modules.scheduler import service as scheduler_service

logger = logging.getLogger("app.main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = getattr(app.state, "settings", None) or get_settings()
    logger.info(
        "application_starting",
        extra={
            "extra_fields": {
                "service": settings.app_name,
                "version": settings.app_version,
                "environment": settings.app_env,
                "scheduler_active": settings.scheduler_active,
            }
        },
    )
    scheduler_service.start_background_scheduler(settings)
    try:
        yield
    finally:
        await scheduler_service.stop_background_scheduler()
        dispose_engine()
        logger.info("application_stopped")


OPENAPI_TAGS = [
    {
        "name": "Health",
        "description": "Liveness and PostgreSQL readiness probes for monitoring and orchestration.",
    },
    {
        "name": "Meta",
        "description": "API version metadata, localization defaults, and registered modules.",
    },
    {
        "name": "Authentication",
        "description": (
            "Business owner onboarding (one-time initial setup), login with username/email/phone, "
            "token refresh rotation, logout, mandatory first-login password change, "
            "re-authentication, and current user profile (`/me`)."
        ),
    },
    {
        "name": "Employees",
        "description": (
            "Owner-only employee account management: individual profiles, permission assignment, "
            "activation/deactivation, permanent deletion (for employees without sales history), "
            "temporary credential creation/reset, and employee activity."
        ),
    },
    {
        "name": "Catalogue",
        "description": (
            "Categories, units of measure, products with pricing, per-product unit "
            "conversions, internal Code 128/manufacturer barcodes, and barcode resolution "
            "for the POS."
        ),
    },
    {
        "name": "Inventory",
        "description": (
            "Base-unit stock balances, append-only stock movements, audited stock "
            "adjustments (re-authentication required), reorder levels and low-stock alerts."
        ),
    },
    {
        "name": "Purchasing",
        "description": (
            "Suppliers, purchase orders with transaction units and goods receiving "
            "converted into base units, updating stock and weighted-average cost."
        ),
    },
    {
        "name": "POS",
        "description": (
            "Current sale drafts, barcode and manual item entry, server-authoritative "
            "totals, permission-gated discounts, sale completion, receipts, and audited "
            "void/refund corrections with compensating stock movements."
        ),
    },
    {
        "name": "Payments",
        "description": (
            "Cash confirmation with tendered/change, electronic payment attempts that stay "
            "pending until HMAC-signed provider callbacks or owner-authorised reconciliation, "
            "split payments, and atomic sale completion."
        ),
    },
    {
        "name": "Sync",
        "description": (
            "Idempotent offline sale synchronisation using client transaction IDs, conflict "
            "detection for price/stock/payment differences, sync status tracking and "
            "owner-authorised conflict resolution."
        ),
    },
    {
        "name": "Finance",
        "description": "Expense categories and operating expense records with audit trail.",
    },
    {
        "name": "Reporting",
        "description": (
            "Owner dashboard aggregates and monthly reports generated from persisted data, "
            "with file download and owner email delivery status tracking."
        ),
    },
    {
        "name": "Notifications",
        "description": (
            "Self-contained delivery outbox (optional SMTP), delivery attempts, retry and "
            "status tracking for in-app and owner email notifications."
        ),
    },
    {
        "name": "Scheduler",
        "description": (
            "In-process scheduled worker: automatic monthly report generation after the "
            "configured cut-off, pending report processing, due notification retries, plus "
            "owner-only status and manual run endpoints."
        ),
    },
    {
        "name": "Monitoring",
        "description": (
            "Owner-only operational overview of pending/failed payments, notification "
            "backlog, report jobs and sync conflict queues."
        ),
    },
    {
        "name": "Audit",
        "description": "Owner-only query of the immutable audit trail for sensitive actions.",
    },
]


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI modular monolith application."""
    cfg = settings or get_settings()
    configure_logging(
        level=cfg.log_level,
        json_logs=cfg.is_production_like or not cfg.debug,
    )

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Modular monolith REST API for Smart Retail Management (single shop, "
            "Tanzania context: `TZS`, `Africa/Dar_es_Salaam`).\n\n"
            "### Testing Protected Endpoints in Swagger UI\n"
            "1. First time only: call **`POST /api/v1/auth/register`** to create the "
            "business owner account (the legacy `POST /api/v1/auth/bootstrap-owner` route is "
            "also available).\n"
            "2. Otherwise call **`POST /api/v1/auth/login`** with your username, email, or phone "
            "and password.\n"
            "3. Copy the returned `access_token`.\n"
            "4. Click **Authorize** (top-right), paste the `access_token` (without the `Bearer ` "
            "prefix), and click **Authorize**.\n"
            "5. Test **`GET /api/v1/me`**, **`/api/v1/employees`**, and other protected routes.\n\n"
            "### Employee Accounts\n"
            "Owners create employee accounts via **`POST /api/v1/employees`**. When `password` is "
            "omitted, a strong temporary password is generated and returned once in the "
            "owner-only response (`Cache-Control: no-store`). The employee also receives a "
            "notification (email when an email address is set, otherwise in-app) with their "
            "login identifiers and the temporary password when generated; delivery uses "
            "`EMAIL_DELIVERY_MODE=smtp` when configured, otherwise the local outbox. The "
            "employee must call **`POST /api/v1/auth/change-password`** before the "
            "temporary credential expires "
            "(default 24 hours, configurable via `TEMPORARY_PASSWORD_EXPIRE_HOURS`) and before "
            "using other protected endpoints. Owners can issue a fresh temporary credential at "
            "any time via **`POST /api/v1/employees/{user_id}/reset-password`**.\n"
            "Owners can permanently remove an employee account with "
            "**`DELETE /api/v1/employees/{user_id}`** (optional `reason` query parameter); "
            "the employee's sessions and permissions are removed and the action is audited. "
            "Employees who already recorded sales cannot be hard-deleted and should be "
            "deactivated with **`PATCH /api/v1/employees/{user_id}`** (`is_active=false`).\n\n"
            "### Testing Temporary Employee Credentials in Swagger UI\n"
            "1. Call **`POST /api/v1/auth/login`** as the owner, copy `access_token`, and click "
            "**Authorize**.\n"
            "2. Call **`POST /api/v1/employees`** using the pre-filled example (no `password` "
            "field). The response returns `temporary_password` once plus "
            "`temporary_password_expires_at` and a `credentials_notification` delivery summary; "
            "the notification body is visible under **`GET /api/v1/notifications`** (owner) "
            "and in the local outbox when SMTP is not configured.\n"
            "3. Click **Authorize** again and switch to the employee: call "
            "**`POST /api/v1/auth/login`** with that username and `temporary_password`, then "
            "paste the new `access_token`.\n"
            "4. Call **`GET /api/v1/me`** to see `must_change_password=true`; other protected "
            "routes such as **`GET /api/v1/products`** return **403 "
            "`PASSWORD_CHANGE_REQUIRED`**.\n"
            "5. Call **`POST /api/v1/auth/change-password`** with the temporary password and a "
            "new personal password. Fresh tokens are returned and the account is unlocked.\n"
            "6. To test expiry without waiting: switch back to the owner token, inspect "
            "**`GET /api/v1/employees/{user_id}/temporary-credential`**, then call "
            "**`POST /api/v1/employees/{user_id}/temporary-credential/expire`** to invalidate "
            "the credential immediately. Logging in with the old temporary password then "
            "returns **403 `TEMPORARY_PASSWORD_EXPIRED`**. Issue a new credential with "
            "**`POST /api/v1/employees/{user_id}/reset-password`**.\n\n"
            "### Stage 4–9 Testing Flow (Inventory → POS → Payments → Sync → Reports)\n"
            "1. **Owner/authorised stock operator:** edit the pre-filled examples under "
            "**Inventory** (`POST /api/v1/inventory/adjust`, needs `X-Reauth-Token` from "
            "`POST /api/v1/auth/reauthenticate`) or **Purchasing** (`POST /api/v1/suppliers`, "
            "`POST /api/v1/purchases`, `POST /api/v1/purchases/{id}/receive`).\n"
            "2. **Cashier (`process_pos_sales`):** `POST /api/v1/sales/drafts` → "
            "`PATCH /api/v1/sales/{id}/items` with `barcode_value` or `product_id` → optional "
            "`POST /api/v1/sales/{id}/discount` (`apply_discount`) → "
            "`POST /api/v1/sales/{id}/payment-attempts` with `method: cash` and "
            "`amount_tendered`; confirmed payment auto-completes the sale and deducts stock. "
            "Electronic methods stay `pending`; confirm via `POST "
            "/api/v1/payments/{id}/provider-callback` signed with `X-Provider-Signature` "
            "(HMAC-SHA256 of raw body using `PAYMENT_CALLBACK_SECRET`) or owner "
            "`POST /api/v1/payments/{id}/reconcile` (needs `X-Reauth-Token`).\n"
            "3. **Receipt/corrections:** `GET /api/v1/sales/{id}/receipt`; owner or "
            "`void_refund_sale` users call `POST /api/v1/sales/{id}/void` or `/refund` with "
            "`X-Reauth-Token`.\n"
            "4. **Offline sync:** `POST /api/v1/sync/sales` with a unique "
            "`client_transaction_id`/`idempotency_key`; retries replay the same result, "
            "conflicts return **409 `SYNC_CONFLICT`** with `operation_id` for owner resolution at "
            "`POST /api/v1/sync/operations/{id}/resolve` (needs `X-Reauth-Token`).\n"
            "5. **Owner dashboard/expenses/reports:** `POST /api/v1/expense-categories`, "
            "`POST /api/v1/expenses`, `GET /api/v1/dashboard/summary`, "
            "`POST /api/v1/reports/monthly/generate`, then poll "
            "`GET /api/v1/reports/monthly/{id}` and inspect `GET /api/v1/notifications`. "
            "The background scheduler automatically generates the previous month's report "
            "after the configured cut-off and retries due notifications; inspect it with "
            "`GET /api/v1/scheduler/status` or trigger a cycle now with "
            "`POST /api/v1/scheduler/run` (owner only). "
            "`GET /api/v1/monitoring/operations` and `GET /api/v1/audit-logs` give owners "
            "operational and audit visibility."
        ),
        openapi_tags=OPENAPI_TAGS,
        openapi_url=f"{cfg.api_v1_prefix}/openapi.json" if cfg.docs_enabled else None,
        docs_url="/docs" if cfg.docs_enabled else None,
        redoc_url="/redoc" if cfg.docs_enabled else None,
        swagger_ui_parameters={
            "persistAuthorization": True,
            "displayRequestDuration": True,
            "filter": True,
            "tryItOutEnabled": True,
            "docExpansion": "list",
        },
        lifespan=lifespan,
    )
    app.state.settings = cfg

    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, is_production_like=cfg.is_production_like)
    if cfg.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    register_exception_handlers(app)

    if cfg.docs_enabled:

        @app.get("/", include_in_schema=False)
        def redirect_root_to_docs() -> RedirectResponse:
            return RedirectResponse(url="/docs")

    app.include_router(health_router)
    app.include_router(api_v1_router, prefix=cfg.api_v1_prefix)

    return app


app = create_app()
