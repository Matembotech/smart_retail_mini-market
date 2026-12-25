"""Central /api/v1 router registering all domain module routers (SDD §5.3, §10.2)."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings
from app.modules.catalogue.router import router as catalogue_router
from app.modules.finance.router import router as finance_router
from app.modules.identity.router import router as identity_router
from app.modules.inventory.router import router as inventory_router
from app.modules.notifications.router import router as notifications_router
from app.modules.payments.router import router as payments_router
from app.modules.pos.router import router as pos_router
from app.modules.purchasing.router import router as purchasing_router
from app.modules.reporting.router import router as reporting_router
from app.modules.scheduler.router import router as scheduler_router
from app.modules.sync.router import router as sync_router

api_v1_router = APIRouter()

REGISTERED_MODULES = [
    "identity",
    "catalogue",
    "inventory",
    "purchasing",
    "pos",
    "payments",
    "sync",
    "finance",
    "reporting",
    "notifications",
    "scheduler",
    "audit",
]


class ApiStatusResponse(BaseModel):
    api_version: str
    service: str
    app_version: str
    environment: str
    timezone: str
    currency: str
    supported_languages: list[str]
    modules: list[str]


@api_v1_router.get("/status", response_model=ApiStatusResponse, tags=["Meta"])
def api_status() -> ApiStatusResponse:
    """Returns API version metadata and registered modular monolith boundaries."""
    settings = get_settings()
    return ApiStatusResponse(
        api_version="v1",
        service=settings.app_name,
        app_version=settings.app_version,
        environment=settings.app_env,
        timezone=settings.app_timezone,
        currency=settings.default_currency,
        supported_languages=settings.supported_languages,
        modules=REGISTERED_MODULES,
    )


# Stage 2: Identity & Access (/auth, /me, /employees)
api_v1_router.include_router(identity_router)

# Stage 3: Catalogue & Units (/categories, /units, /products, /barcodes)
api_v1_router.include_router(catalogue_router)

# Stage 4: Inventory & Purchasing (/inventory, /suppliers, /purchases)
api_v1_router.include_router(inventory_router)
api_v1_router.include_router(purchasing_router)

# Stage 5–6: POS & Payments (/sales, /payment-attempts, /payments)
api_v1_router.include_router(pos_router)
api_v1_router.include_router(payments_router)

# Stage 7: Offline POS & Sync (/sync)
api_v1_router.include_router(sync_router)

# Stage 8: Expenses (/expense-categories, /expenses)
api_v1_router.include_router(finance_router)

# Stage 9–10: Dashboard, Reports, Monitoring, Audit, Notifications, Scheduler
api_v1_router.include_router(reporting_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(scheduler_router)
