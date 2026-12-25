"""Pydantic schemas for owner dashboard, monthly reports and operational monitoring."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.modules.reporting.models import ReportDeliveryStatus, ReportStatus


# --------------------------------------------------------------------------- #
# Monthly reports
# --------------------------------------------------------------------------- #
class MonthlyReportGenerateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "year": 2026,
                "month": 12,
                "reason": "Monthly owner report",
            }
        }
    )

    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    reason: str | None = Field(default=None, max_length=255)
    send_email: bool = True


class ReportSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    period_year: int
    period_month: int
    period_label: str
    status: ReportStatus
    delivery_status: ReportDeliveryStatus
    send_email: bool
    file_reference: str | None = None
    generated_at: datetime | None = None
    generated_by_user_id: uuid.UUID | None = None
    generation_attempts: int
    last_error: str | None = None
    last_delivery_error: str | None = None
    created_at: datetime
    updated_at: datetime


class ReportDetailResponse(ReportSummaryResponse):
    content: dict[str, Any] | None = None


class ReportListResponse(BaseModel):
    items: list[ReportSummaryResponse]
    total: int
    limit: int
    offset: int


# --------------------------------------------------------------------------- #
# Owner dashboard summary
# --------------------------------------------------------------------------- #
class PeriodInfo(BaseModel):
    start_date: date
    end_date: date
    start_at: datetime
    end_at: datetime
    timezone: str
    currency: str


class SalesSummaryResponse(BaseModel):
    gross_sales: Decimal
    discounts_total: Decimal
    refunds_total: Decimal
    voided_total: Decimal
    net_sales: Decimal
    cost_of_goods_sold: Decimal
    estimated_gross_margin: Decimal
    completed_transactions: int
    voided_transactions: int
    refunded_transactions: int
    draft_transactions: int
    total_transactions: int
    average_transaction_value: Decimal
    sales_with_pending_payment: int


class PaymentMethodSummaryResponse(BaseModel):
    method: str
    status: str
    transaction_count: int
    total_amount: Decimal


class LowStockProductSummary(BaseModel):
    product_id: uuid.UUID
    product_name: str
    base_unit_symbol: str
    on_hand_base_qty: Decimal
    reorder_level: Decimal
    is_low_stock: bool


class InventorySummaryResponse(BaseModel):
    product_count: int
    total_base_quantity: Decimal
    total_stock_value: Decimal
    low_stock_count: int
    low_stock_products: list[LowStockProductSummary]


class PurchaseSummaryResponse(BaseModel):
    purchase_count: int
    total_cost: Decimal


class ExpenseCategoryTotalResponse(BaseModel):
    category_id: uuid.UUID | None = None
    category_name: str
    expense_count: int
    total_amount: Decimal


class ExpenseSummaryResponse(BaseModel):
    expense_count: int
    total_amount: Decimal
    by_category: list[ExpenseCategoryTotalResponse]


class EmployeeActivitySummaryResponse(BaseModel):
    employee_id: uuid.UUID
    employee_name: str | None
    sales_count: int
    gross_sales: Decimal
    discounts_total: Decimal
    net_sales: Decimal
    void_count: int
    refund_count: int


class SyncSummaryResponse(BaseModel):
    pending: int
    synced: int
    conflict: int
    failed: int


class DashboardSummaryResponse(BaseModel):
    period: PeriodInfo
    sales: SalesSummaryResponse
    payments_by_method: list[PaymentMethodSummaryResponse]
    inventory: InventorySummaryResponse
    purchases: PurchaseSummaryResponse
    expenses: ExpenseSummaryResponse
    employee_activity: list[EmployeeActivitySummaryResponse]
    sync: SyncSummaryResponse
    generated_at: datetime


# --------------------------------------------------------------------------- #
# Operational monitoring / audit
# --------------------------------------------------------------------------- #
class MonitoringOverviewResponse(BaseModel):
    database: str
    pending_payments: int
    failed_payments: int
    pending_notifications: int
    failed_notifications: int
    pending_reports: int
    failed_reports: int
    sync_conflicts: int
    failed_sync_operations: int
    unresolved_stock_conflicts: int
    generated_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    before_data: dict[str, Any] | None
    after_data: dict[str, Any] | None
    reason: str | None
    correlation_id: str | None
    created_at: datetime


class AuditLogListResponse(BaseModel):
    items: list[AuditLogResponse]
    total: int
    limit: int
    offset: int


__all__ = [
    "AuditLogListResponse",
    "AuditLogResponse",
    "DashboardSummaryResponse",
    "ExpenseCategoryTotalResponse",
    "ExpenseSummaryResponse",
    "ReportDetailResponse",
    "ReportListResponse",
    "ReportSummaryResponse",
    "SalesSummaryResponse",
    "validate_period_bounds",
]


def validate_period_bounds(year: int, month: int) -> None:
    """Validate year/month range for report generation (kept for service reuse)."""
    if year < 2000 or year > 2100:
        raise ValueError("year must be between 2000 and 2100.")
    if month < 1 or month > 12:
        raise ValueError("month must be between 1 and 12.")
