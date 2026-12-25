"""Reporting business logic: dashboard aggregates, monthly reports and delivery orchestration."""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.core.money import to_decimal_money, to_decimal_quantity
from app.core.time import utc_now
from app.db.session import get_session_factory
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record_audit_event
from app.modules.catalogue.models import Category, Product
from app.modules.finance.models import Expense, ExpenseCategory
from app.modules.identity.models import User, UserRole
from app.modules.inventory import service as inventory_service
from app.modules.inventory.models import InventoryBalance, StockMovement
from app.modules.notifications import service as notification_service
from app.modules.notifications.models import (
    Notification,
    NotificationChannel,
    NotificationStatus,
)
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.pos.models import Sale, SaleCorrection, SaleItem, SaleStatus
from app.modules.purchasing.models import Purchase, Supplier
from app.modules.reporting.models import (
    Report,
    ReportDeliveryStatus,
    ReportStatus,
)
from app.modules.reporting.pdf import render_monthly_report_pdf
from app.modules.reporting.schemas import (
    AuditLogListResponse,
    AuditLogResponse,
    DashboardSummaryResponse,
    EmployeeActivitySummaryResponse,
    ExpenseCategoryTotalResponse,
    ExpenseSummaryResponse,
    InventorySummaryResponse,
    LowStockProductSummary,
    MonitoringOverviewResponse,
    PaymentMethodSummaryResponse,
    PeriodInfo,
    PurchaseSummaryResponse,
    ReportDetailResponse,
    ReportListResponse,
    ReportSummaryResponse,
    SalesSummaryResponse,
    SyncSummaryResponse,
    validate_period_bounds,
)
from app.modules.sync.models import SyncOperation
from app.modules.sync.schemas import SyncStatus

_ZERO_MONEY = Decimal("0.00")
_ZERO_QTY = Decimal("0.0000")
_MONTH_LABELS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def _tz(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:  # pragma: no cover - fallback when tzdata is missing
        return ZoneInfo("UTC")


def month_bounds(year: int, month: int, tz_name: str) -> tuple[datetime, datetime]:
    """Return UTC [start, end) boundaries for a local calendar month."""
    validate_period_bounds(year, month)
    tz = _tz(tz_name)
    start_local = datetime(year, month, 1, tzinfo=tz)
    if month == 12:
        end_local = datetime(year + 1, 1, 1, tzinfo=tz)
    else:
        end_local = datetime(year, month + 1, 1, tzinfo=tz)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def day_bounds(start_date: date, end_date: date, tz_name: str) -> tuple[datetime, datetime]:
    """Return UTC [start, end) boundaries for an inclusive local date range."""
    if end_date < start_date:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "end_date must be on or after start_date.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    tz = _tz(tz_name)
    start_local = datetime.combine(start_date, time.min, tzinfo=tz)
    end_local = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=tz)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def _money_str(value: Any) -> str:
    return str(to_decimal_money(Decimal(str(value or 0))))


def _qty_str(value: Any) -> str:
    return str(to_decimal_quantity(Decimal(str(value or 0))))


def _sale_period_filter(start_at: datetime, end_at: datetime):
    effective_at = func.coalesce(Sale.completed_at, Sale.created_at)
    return (effective_at >= start_at, effective_at < end_at)


# --------------------------------------------------------------------------- #
# Aggregates
# --------------------------------------------------------------------------- #
def _sales_metrics(db: Session, start_at: datetime, end_at: datetime) -> dict[str, Decimal | int]:
    period_filter = _sale_period_filter(start_at, end_at)
    completed_like = (SaleStatus.COMPLETED.value, SaleStatus.REFUNDED.value)
    row = db.execute(
        select(
            func.count(Sale.id),
            func.coalesce(
                func.sum(case((Sale.status.in_(completed_like), Sale.subtotal), else_=0)), 0
            ),
            func.coalesce(
                func.sum(case((Sale.status.in_(completed_like), Sale.discount_total), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((Sale.status == SaleStatus.VOIDED.value, Sale.grand_total), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(
                    case((Sale.status == SaleStatus.COMPLETED.value, Sale.grand_total), else_=0)
                ),
                0,
            ),
            func.coalesce(
                func.sum(case((Sale.status == SaleStatus.COMPLETED.value, 1), else_=0)), 0
            ),
            func.coalesce(func.sum(case((Sale.status == SaleStatus.VOIDED.value, 1), else_=0)), 0),
            func.coalesce(
                func.sum(case((Sale.status == SaleStatus.REFUNDED.value, 1), else_=0)), 0
            ),
            func.coalesce(func.sum(case((Sale.status == SaleStatus.DRAFT.value, 1), else_=0)), 0),
        ).where(*period_filter)
    ).one()

    gross_sales = to_decimal_money(Decimal(str(row[1] or 0)))
    discounts = to_decimal_money(Decimal(str(row[2] or 0)))
    voided_total = to_decimal_money(Decimal(str(row[3] or 0)))
    refunds_row = db.scalar(
        select(func.coalesce(func.sum(SaleCorrection.amount), 0)).where(
            SaleCorrection.correction_type == "refund",
            SaleCorrection.created_at >= start_at,
            SaleCorrection.created_at < end_at,
        )
    )
    refunds = to_decimal_money(Decimal(str(refunds_row or 0)))
    net_sales = to_decimal_money(gross_sales - discounts - refunds)

    cogs_row = db.scalar(
        select(
            func.coalesce(
                func.sum(
                    SaleItem.quantity * SaleItem.factor_to_base * SaleItem.cost_price_snapshot
                ),
                0,
            )
        )
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(
            *period_filter,
            Sale.status == SaleStatus.COMPLETED.value,
        )
    )
    cogs = to_decimal_money(Decimal(str(cogs_row or 0)))
    margin = to_decimal_money(net_sales - cogs)

    completed_count = int(row[5] or 0)
    average = (
        to_decimal_money(net_sales / Decimal(completed_count))
        if completed_count > 0
        else _ZERO_MONEY
    )
    pending_sales = db.scalar(
        select(func.count(func.distinct(Payment.sale_id))).where(
            Payment.status == PaymentStatus.PENDING.value,
            Payment.created_at >= start_at,
            Payment.created_at < end_at,
        )
    )
    return {
        "gross_sales": gross_sales,
        "discounts_total": discounts,
        "refunds_total": refunds,
        "voided_total": voided_total,
        "net_sales": net_sales,
        "cost_of_goods_sold": cogs,
        "estimated_gross_margin": margin,
        "completed_transactions": completed_count,
        "voided_transactions": int(row[6] or 0),
        "refunded_transactions": int(row[7] or 0),
        "draft_transactions": int(row[8] or 0),
        "total_transactions": int(row[0] or 0),
        "average_transaction_value": average,
        "sales_with_pending_payment": int(pending_sales or 0),
    }


def _payments_by_method(
    db: Session, start_at: datetime, end_at: datetime
) -> list[PaymentMethodSummaryResponse]:
    rows = db.execute(
        select(
            Payment.method,
            Payment.status,
            func.count(Payment.id),
            func.coalesce(func.sum(Payment.amount), 0),
        )
        .where(Payment.created_at >= start_at, Payment.created_at < end_at)
        .group_by(Payment.method, Payment.status)
        .order_by(Payment.method.asc(), Payment.status.asc())
    ).all()
    return [
        PaymentMethodSummaryResponse(
            method=str(row[0]),
            status=str(row[1]),
            transaction_count=int(row[2] or 0),
            total_amount=to_decimal_money(Decimal(str(row[3] or 0))),
        )
        for row in rows
    ]


def _inventory_summary(db: Session, *, low_stock_limit: int = 10) -> InventorySummaryResponse:
    summary = inventory_service.stock_value_summary(db)
    low_stock_count = (
        db.scalar(
            select(func.count(InventoryBalance.id)).where(
                InventoryBalance.reorder_level > 0,
                InventoryBalance.on_hand_base_qty <= InventoryBalance.reorder_level,
            )
        )
        or 0
    )
    low_rows = inventory_service.list_low_stock(db, limit=low_stock_limit)
    low_products: list[LowStockProductSummary] = []
    for balance in low_rows:
        product = balance.product
        base_unit = getattr(product, "base_unit", None)
        low_products.append(
            LowStockProductSummary(
                product_id=balance.product_id,
                product_name=product.name,
                base_unit_symbol=getattr(base_unit, "symbol", ""),
                on_hand_base_qty=balance.on_hand_base_qty,
                reorder_level=balance.reorder_level,
                is_low_stock=True,
            )
        )
    return InventorySummaryResponse(
        product_count=int(summary["product_count"]),
        total_base_quantity=to_decimal_quantity(Decimal(str(summary["total_base_quantity"]))),
        total_stock_value=to_decimal_money(Decimal(str(summary["total_stock_value"]))),
        low_stock_count=int(low_stock_count),
        low_stock_products=low_products,
    )


def _purchase_summary(db: Session, start_at: datetime, end_at: datetime) -> PurchaseSummaryResponse:
    row = db.execute(
        select(
            func.count(Purchase.id),
            func.coalesce(func.sum(Purchase.total_cost), 0),
        ).where(
            Purchase.created_at >= start_at,
            Purchase.created_at < end_at,
            Purchase.status != "cancelled",
        )
    ).one()
    return PurchaseSummaryResponse(
        purchase_count=int(row[0] or 0),
        total_cost=to_decimal_money(Decimal(str(row[1] or 0))),
    )


def _expense_summary(db: Session, start_at: datetime, end_at: datetime) -> ExpenseSummaryResponse:
    rows = db.execute(
        select(
            ExpenseCategory.id,
            ExpenseCategory.name,
            func.count(Expense.id),
            func.coalesce(func.sum(Expense.amount), 0),
        )
        .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
        .where(Expense.spent_at >= start_at, Expense.spent_at < end_at)
        .group_by(ExpenseCategory.id, ExpenseCategory.name)
        .order_by(func.sum(Expense.amount).desc())
    ).all()
    by_category = [
        ExpenseCategoryTotalResponse(
            category_id=row[0],
            category_name=str(row[1]),
            expense_count=int(row[2] or 0),
            total_amount=to_decimal_money(Decimal(str(row[3] or 0))),
        )
        for row in rows
    ]
    total = to_decimal_money(sum((item.total_amount for item in by_category), _ZERO_MONEY))
    count = sum(item.expense_count for item in by_category)
    return ExpenseSummaryResponse(
        expense_count=count,
        total_amount=total,
        by_category=by_category,
    )


def _employee_activity(
    db: Session, start_at: datetime, end_at: datetime
) -> list[EmployeeActivitySummaryResponse]:
    period_filter = _sale_period_filter(start_at, end_at)
    completed_like = (SaleStatus.COMPLETED.value, SaleStatus.REFUNDED.value)
    rows = db.execute(
        select(
            Sale.employee_id,
            User.full_name,
            func.count(Sale.id),
            func.coalesce(
                func.sum(case((Sale.status.in_(completed_like), Sale.subtotal), else_=0)), 0
            ),
            func.coalesce(
                func.sum(case((Sale.status.in_(completed_like), Sale.discount_total), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((Sale.status.in_(completed_like), Sale.grand_total), else_=0)),
                0,
            ),
            func.coalesce(func.sum(case((Sale.status == SaleStatus.VOIDED.value, 1), else_=0)), 0),
            func.coalesce(
                func.sum(case((Sale.status == SaleStatus.REFUNDED.value, 1), else_=0)), 0
            ),
        )
        .join(User, User.id == Sale.employee_id)
        .where(*period_filter)
        .group_by(Sale.employee_id, User.full_name)
        .order_by(func.sum(Sale.grand_total).desc())
    ).all()
    return [
        EmployeeActivitySummaryResponse(
            employee_id=row[0],
            employee_name=row[1],
            sales_count=int(row[2] or 0),
            gross_sales=to_decimal_money(Decimal(str(row[3] or 0))),
            discounts_total=to_decimal_money(Decimal(str(row[4] or 0))),
            net_sales=to_decimal_money(Decimal(str(row[5] or 0))),
            void_count=int(row[6] or 0),
            refund_count=int(row[7] or 0),
        )
        for row in rows
    ]


def _sync_summary(db: Session) -> SyncSummaryResponse:
    rows = db.execute(
        select(SyncOperation.status, func.count(SyncOperation.id)).group_by(SyncOperation.status)
    ).all()
    counts = {str(row[0]): int(row[1] or 0) for row in rows}
    return SyncSummaryResponse(
        pending=counts.get(SyncStatus.PENDING.value, 0),
        synced=counts.get(SyncStatus.SYNCED.value, 0),
        conflict=counts.get(SyncStatus.CONFLICT.value, 0),
        failed=counts.get(SyncStatus.FAILED.value, 0),
    )


def dashboard_summary(
    db: Session,
    *,
    start_date: date | None,
    end_date: date | None,
    settings: Settings,
) -> DashboardSummaryResponse:
    local_today = utc_now().astimezone(_tz(settings.app_timezone)).date()
    effective_start = start_date or local_today
    effective_end = end_date or effective_start
    start_at, end_at = day_bounds(effective_start, effective_end, settings.app_timezone)
    sales_raw = _sales_metrics(db, start_at, end_at)
    return DashboardSummaryResponse(
        period=PeriodInfo(
            start_date=effective_start,
            end_date=effective_end,
            start_at=start_at,
            end_at=end_at,
            timezone=settings.app_timezone,
            currency=settings.default_currency,
        ),
        sales=SalesSummaryResponse(**sales_raw),
        payments_by_method=_payments_by_method(db, start_at, end_at),
        inventory=_inventory_summary(db),
        purchases=_purchase_summary(db, start_at, end_at),
        expenses=_expense_summary(db, start_at, end_at),
        employee_activity=_employee_activity(db, start_at, end_at),
        sync=_sync_summary(db),
        generated_at=utc_now(),
    )


# --------------------------------------------------------------------------- #
# Report content generation (SDD §14.2)
# --------------------------------------------------------------------------- #
def _stock_section(db: Session, start_at: datetime, end_at: datetime) -> dict[str, Any]:
    opening_rows = db.execute(
        select(
            StockMovement.product_id, func.coalesce(func.sum(StockMovement.base_quantity_delta), 0)
        )
        .where(StockMovement.created_at < start_at)
        .group_by(StockMovement.product_id)
    ).all()
    opening_map = {row[0]: Decimal(str(row[1] or 0)) for row in opening_rows}

    closing_rows = db.execute(
        select(
            StockMovement.product_id, func.coalesce(func.sum(StockMovement.base_quantity_delta), 0)
        )
        .where(StockMovement.created_at < end_at)
        .group_by(StockMovement.product_id)
    ).all()
    closing_map = {row[0]: Decimal(str(row[1] or 0)) for row in closing_rows}

    movement_rows = db.execute(
        select(
            StockMovement.movement_type,
            func.count(StockMovement.id),
            func.coalesce(func.sum(StockMovement.base_quantity_delta), 0),
        )
        .where(StockMovement.created_at >= start_at, StockMovement.created_at < end_at)
        .group_by(StockMovement.movement_type)
        .order_by(StockMovement.movement_type.asc())
    ).all()
    by_type = [
        {
            "movement_type": str(row[0]),
            "movement_count": int(row[1] or 0),
            "net_base_quantity_delta": _qty_str(row[2]),
        }
        for row in movement_rows
    ]
    period_products = set(
        db.scalars(
            select(StockMovement.product_id)
            .where(StockMovement.created_at >= start_at, StockMovement.created_at < end_at)
            .distinct()
        ).all()
    )
    products = list(
        db.scalars(
            select(Product).options(selectinload(Product.base_unit)).order_by(Product.name.asc())
        ).all()
    )
    opening_snapshot: list[dict[str, Any]] = []
    closing_snapshot: list[dict[str, Any]] = []
    for product in products:
        opening_qty = to_decimal_quantity(opening_map.get(product.id, _ZERO_QTY))
        closing_qty = to_decimal_quantity(closing_map.get(product.id, _ZERO_QTY))
        if opening_qty == 0 and closing_qty == 0 and product.id not in period_products:
            continue
        base_unit = getattr(product, "base_unit", None)
        entry_base = {
            "product_id": str(product.id),
            "product_name": product.name,
            "base_unit_symbol": getattr(base_unit, "symbol", ""),
            "cost_price": _money_str(product.cost_price),
        }
        opening_snapshot.append(
            {
                **entry_base,
                "base_quantity": _qty_str(opening_qty),
                "estimated_value": _money_str(
                    Decimal(opening_qty) * Decimal(product.cost_price or 0)
                ),
            }
        )
        closing_snapshot.append(
            {
                **entry_base,
                "base_quantity": _qty_str(closing_qty),
                "estimated_value": _money_str(
                    Decimal(closing_qty) * Decimal(product.cost_price or 0)
                ),
            }
        )

    by_type_map = {
        item["movement_type"]: Decimal(item["net_base_quantity_delta"]) for item in by_type
    }
    return {
        "opening_snapshot": opening_snapshot,
        "closing_snapshot": closing_snapshot,
        "movements_in_period": {
            "by_type": by_type,
            "receipts_base_qty": _qty_str(by_type_map.get("receipt", _ZERO_QTY)),
            "sales_deductions_base_qty": _qty_str(abs(by_type_map.get("sale", _ZERO_QTY))),
            "adjustments_net_base_qty": _qty_str(by_type_map.get("adjustment", _ZERO_QTY)),
            "refunds_base_qty": _qty_str(by_type_map.get("refund", _ZERO_QTY)),
            "voids_base_qty": _qty_str(by_type_map.get("void", _ZERO_QTY)),
        },
        "valuation_note": (
            "Stock snapshots are reconstructed from append-only stock movements and valued "
            "at the product's current cost price."
        ),
    }


def _top_products(db: Session, start_at: datetime, end_at: datetime) -> list[dict[str, Any]]:
    period_filter = _sale_period_filter(start_at, end_at)
    rows = db.execute(
        select(
            SaleItem.product_id,
            SaleItem.product_name_snapshot,
            func.coalesce(func.sum(SaleItem.quantity), 0),
            func.coalesce(func.sum(SaleItem.quantity * SaleItem.factor_to_base), 0),
            func.coalesce(func.sum(SaleItem.line_total), 0),
        )
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(
            *period_filter,
            Sale.status.in_((SaleStatus.COMPLETED.value, SaleStatus.REFUNDED.value)),
        )
        .group_by(SaleItem.product_id, SaleItem.product_name_snapshot)
        .order_by(func.sum(SaleItem.line_total).desc())
        .limit(10)
    ).all()
    return [
        {
            "product_id": str(row[0]),
            "product_name": row[1],
            "quantity_sold": _qty_str(row[2]),
            "base_quantity_sold": _qty_str(row[3]),
            "revenue": _money_str(row[4]),
        }
        for row in rows
    ]


def _category_performance(
    db: Session, start_at: datetime, end_at: datetime
) -> list[dict[str, Any]]:
    period_filter = _sale_period_filter(start_at, end_at)
    rows = db.execute(
        select(
            Category.id,
            Category.name,
            func.coalesce(func.sum(SaleItem.line_total), 0),
            func.coalesce(func.sum(SaleItem.quantity * SaleItem.factor_to_base), 0),
        )
        .select_from(SaleItem)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .join(Product, Product.id == SaleItem.product_id)
        .join(Category, Category.id == Product.category_id)
        .where(
            *period_filter,
            Sale.status.in_((SaleStatus.COMPLETED.value, SaleStatus.REFUNDED.value)),
        )
        .group_by(Category.id, Category.name)
        .order_by(func.sum(SaleItem.line_total).desc())
    ).all()
    return [
        {
            "category_id": str(row[0]),
            "category_name": row[1],
            "revenue": _money_str(row[2]),
            "base_quantity_sold": _qty_str(row[3]),
        }
        for row in rows
    ]


def _purchases_section(db: Session, start_at: datetime, end_at: datetime) -> dict[str, Any]:
    summary = _purchase_summary(db, start_at, end_at)
    supplier_rows = db.execute(
        select(
            Supplier.id,
            Supplier.name,
            func.count(Purchase.id),
            func.coalesce(func.sum(Purchase.total_cost), 0),
        )
        .join(Supplier, Supplier.id == Purchase.supplier_id)
        .where(
            Purchase.created_at >= start_at,
            Purchase.created_at < end_at,
            Purchase.status != "cancelled",
        )
        .group_by(Supplier.id, Supplier.name)
        .order_by(func.sum(Purchase.total_cost).desc())
    ).all()
    return {
        "purchase_count": summary.purchase_count,
        "total_cost": _money_str(summary.total_cost),
        "by_supplier": [
            {
                "supplier_id": str(row[0]),
                "supplier_name": row[1],
                "purchase_count": int(row[2] or 0),
                "total_cost": _money_str(row[3]),
            }
            for row in supplier_rows
        ],
    }


def _exceptions_section(db: Session, start_at: datetime, end_at: datetime) -> dict[str, int]:
    correction_rows = db.execute(
        select(SaleCorrection.correction_type, func.count(SaleCorrection.id))
        .where(
            SaleCorrection.created_at >= start_at,
            SaleCorrection.created_at < end_at,
        )
        .group_by(SaleCorrection.correction_type)
    ).all()
    corrections = {str(row[0]): int(row[1] or 0) for row in correction_rows}
    discounted_sales = (
        db.scalar(
            select(func.count(Sale.id)).where(
                *_sale_period_filter(start_at, end_at),
                Sale.discount_total > 0,
                Sale.status.in_((SaleStatus.COMPLETED.value, SaleStatus.REFUNDED.value)),
            )
        )
        or 0
    )
    stock_adjustments = (
        db.scalar(
            select(func.count(StockMovement.id)).where(
                StockMovement.movement_type == "adjustment",
                StockMovement.created_at >= start_at,
                StockMovement.created_at < end_at,
            )
        )
        or 0
    )
    sync_conflicts = (
        db.scalar(
            select(func.count(SyncOperation.id)).where(
                SyncOperation.status == SyncStatus.CONFLICT.value,
                SyncOperation.created_at >= start_at,
                SyncOperation.created_at < end_at,
            )
        )
        or 0
    )
    failed_payments = (
        db.scalar(
            select(func.count(Payment.id)).where(
                Payment.status.in_((PaymentStatus.FAILED.value, PaymentStatus.EXPIRED.value)),
                Payment.created_at >= start_at,
                Payment.created_at < end_at,
            )
        )
        or 0
    )
    return {
        "voided_sales": corrections.get("void", 0),
        "refunded_sales": corrections.get("refund", 0),
        "discounted_sales": int(discounted_sales),
        "stock_adjustments": int(stock_adjustments),
        "sync_conflicts": int(sync_conflicts),
        "failed_or_expired_payments": int(failed_payments),
    }


def generate_report_payload(
    db: Session, *, year: int, month: int, settings: Settings
) -> dict[str, Any]:
    """Build the persisted monthly report payload from authoritative database records."""
    validate_period_bounds(year, month)
    start_at, end_at = month_bounds(year, month, settings.app_timezone)
    sales_raw = _sales_metrics(db, start_at, end_at)
    payments = _payments_by_method(db, start_at, end_at)
    expenses = _expense_summary(db, start_at, end_at)
    employees = _employee_activity(db, start_at, end_at)
    label = f"{_MONTH_LABELS[month - 1]} {year}"
    return {
        "report": {
            "title": f"Monthly Report — {label}",
            "period": {
                "year": year,
                "month": month,
                "label": label,
                "start_at": start_at.isoformat(),
                "end_at": end_at.isoformat(),
                "timezone": settings.app_timezone,
            },
            "currency": settings.default_currency,
            "business_name": settings.app_name,
            "generated_at": utc_now().isoformat(),
        },
        "stock": _stock_section(db, start_at, end_at),
        "sales": {
            "gross_sales": _money_str(sales_raw["gross_sales"]),
            "discounts": _money_str(sales_raw["discounts_total"]),
            "refunds": _money_str(sales_raw["refunds_total"]),
            "voids": _money_str(sales_raw["voided_total"]),
            "net_sales": _money_str(sales_raw["net_sales"]),
            "completed_transactions": sales_raw["completed_transactions"],
            "voided_transactions": sales_raw["voided_transactions"],
            "refunded_transactions": sales_raw["refunded_transactions"],
            "draft_transactions": sales_raw["draft_transactions"],
        },
        "payments": {
            "by_method_and_status": [
                {
                    "method": item.method,
                    "status": item.status,
                    "transaction_count": item.transaction_count,
                    "total_amount": _money_str(item.total_amount),
                }
                for item in payments
            ],
            "confirmed_total": _money_str(
                sum(
                    (
                        item.total_amount
                        for item in payments
                        if item.status == PaymentStatus.CONFIRMED.value
                    ),
                    _ZERO_MONEY,
                )
            ),
            "pending_total": _money_str(
                sum(
                    (
                        item.total_amount
                        for item in payments
                        if item.status == PaymentStatus.PENDING.value
                    ),
                    _ZERO_MONEY,
                )
            ),
        },
        "top_selling_products": _top_products(db, start_at, end_at),
        "category_performance": _category_performance(db, start_at, end_at),
        "purchases": _purchases_section(db, start_at, end_at),
        "expenses": {
            "expense_count": expenses.expense_count,
            "total_amount": _money_str(expenses.total_amount),
            "by_category": [
                {
                    "category_id": str(item.category_id) if item.category_id else None,
                    "category_name": item.category_name,
                    "expense_count": item.expense_count,
                    "total_amount": _money_str(item.total_amount),
                }
                for item in expenses.by_category
            ],
        },
        "profitability": {
            "net_sales": _money_str(sales_raw["net_sales"]),
            "cost_of_goods_sold": _money_str(sales_raw["cost_of_goods_sold"]),
            "estimated_gross_margin": _money_str(sales_raw["estimated_gross_margin"]),
            "cost_basis": (
                "Sale item cost_price_snapshot (base-unit cost) multiplied by base quantity; "
                "estimated only."
            ),
        },
        "employee_activity": [
            {
                "employee_id": str(item.employee_id),
                "employee_name": item.employee_name,
                "sales_count": item.sales_count,
                "gross_sales": _money_str(item.gross_sales),
                "discounts_total": _money_str(item.discounts_total),
                "net_sales": _money_str(item.net_sales),
                "void_count": item.void_count,
                "refund_count": item.refund_count,
            }
            for item in employees
        ],
        "exception_summary": _exceptions_section(db, start_at, end_at),
    }


# --------------------------------------------------------------------------- #
# Report lifecycle and delivery
# --------------------------------------------------------------------------- #
def report_summary_response(report: Report) -> ReportSummaryResponse:
    return ReportSummaryResponse(
        id=report.id,
        period_year=report.period_year,
        period_month=report.period_month,
        period_label=f"{_MONTH_LABELS[report.period_month - 1]} {report.period_year}",
        status=ReportStatus(report.status),
        delivery_status=ReportDeliveryStatus(report.delivery_status),
        send_email=report.send_email,
        file_reference=report.file_reference,
        generated_at=report.generated_at,
        generated_by_user_id=report.generated_by_user_id,
        generation_attempts=report.generation_attempts,
        last_error=report.last_error,
        last_delivery_error=report.last_delivery_error,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def report_detail_response(report: Report) -> ReportDetailResponse:
    return ReportDetailResponse(
        **report_summary_response(report).model_dump(),
        content=report.content,
    )


def get_report_or_404(db: Session, report_id: uuid.UUID) -> Report:
    report = db.scalar(
        select(Report).options(selectinload(Report.notifications)).where(Report.id == report_id)
    )
    if report is None:
        raise AppError(ErrorCode.NOT_FOUND, "Report not found.", status.HTTP_404_NOT_FOUND)
    return report


def get_report_by_period(db: Session, year: int, month: int) -> Report | None:
    return db.scalar(
        select(Report)
        .options(selectinload(Report.notifications))
        .where(Report.period_year == year, Report.period_month == month)
    )


def list_reports(
    db: Session,
    *,
    status_filter: ReportStatus | None = None,
    year: int | None = None,
    limit: int = 24,
    offset: int = 0,
) -> ReportListResponse:
    stmt = select(Report)
    if status_filter is not None:
        stmt = stmt.where(Report.status == status_filter.value)
    if year is not None:
        stmt = stmt.where(Report.period_year == year)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        db.scalars(
            stmt.order_by(Report.period_year.desc(), Report.period_month.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return ReportListResponse(
        items=[report_summary_response(row) for row in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


def _active_owner(db: Session) -> User | None:
    return db.scalar(
        select(User)
        .where(User.role == UserRole.OWNER.value, User.is_active.is_(True))
        .order_by(User.created_at.asc())
        .limit(1)
    )


def request_monthly_report(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    year: int,
    month: int,
    reason: str | None,
    send_email: bool = True,
    settings: Settings,
) -> Report:
    validate_period_bounds(year, month)
    existing = get_report_by_period(db, year, month)
    if existing is not None:
        return existing
    report = Report(
        period_year=year,
        period_month=month,
        status=ReportStatus.PENDING.value,
        delivery_status=ReportDeliveryStatus.PENDING.value,
        send_email=send_email,
        generation_attempts=0,
        generated_by_user_id=actor_id,
    )
    db.add(report)
    db.flush()
    record_audit_event(
        db,
        action="report.monthly_requested",
        entity_type="report",
        entity_id=report.id,
        actor_id=actor_id,
        after_data={
            "period_year": year,
            "period_month": month,
            "status": report.status,
            "send_email": send_email,
        },
        reason=reason,
    )
    db.commit()
    db.refresh(report)
    return report


def _sync_delivery_status(report: Report, notifications: list[Notification]) -> None:
    if not report.send_email:
        report.delivery_status = ReportDeliveryStatus.NOT_REQUESTED.value
        report.last_delivery_error = (
            "Email delivery was not requested; report is available in the dashboard."
        )
        return
    email_notifications = [
        item for item in notifications if item.channel == NotificationChannel.EMAIL.value
    ]
    if not email_notifications:
        report.delivery_status = ReportDeliveryStatus.NO_EMAIL_ADDRESS.value
        report.last_delivery_error = (
            "Owner has no registered email address; report is available in the dashboard."
        )
        return
    statuses = {item.status for item in email_notifications}
    if NotificationStatus.SENT.value in statuses:
        report.delivery_status = ReportDeliveryStatus.SENT.value
        report.last_delivery_error = None
    elif NotificationStatus.PENDING.value in statuses:
        report.delivery_status = ReportDeliveryStatus.PENDING.value
        errors = [item.last_error for item in email_notifications if item.last_error]
        report.last_delivery_error = errors[-1] if errors else None
    else:
        report.delivery_status = ReportDeliveryStatus.FAILED.value
        errors = [item.last_error for item in email_notifications if item.last_error]
        report.last_delivery_error = errors[-1] if errors else "Email delivery failed."


def _report_pdf_filename(report: Report) -> str:
    return f"monthly-report-{report.period_year}-{report.period_month:02d}-{report.id}.pdf"


def _write_report_pdf(report: Report, payload: dict[str, Any], settings: Settings) -> Path:
    output_dir = Path(settings.report_output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / _report_pdf_filename(report)
    path.write_bytes(render_monthly_report_pdf(payload))
    return path


def regenerate_report_pdf(
    db: Session, report: Report, *, settings: Settings
) -> Path | None:
    """Write the PDF artifact from persisted report content and update the reference."""
    if report.content is None:
        return None
    path = _write_report_pdf(report, report.content, settings)
    report.file_reference = str(path)
    db.commit()
    return path


def process_report(
    db: Session,
    report: Report,
    *,
    settings: Settings,
    actor_id: uuid.UUID | None = None,
) -> Report:
    """Generate report content, persist the PDF file, create and attempt delivery."""
    if report.status == ReportStatus.COMPLETED.value and report.content is not None:
        existing_path = Path(report.file_reference) if report.file_reference else None
        if (
            existing_path is None
            or existing_path.suffix.lower() != ".pdf"
            or not existing_path.is_file()
        ):
            path = _write_report_pdf(report, report.content, settings)
            report.file_reference = str(path)
        notifications = list(report.notifications)
        if not notifications:
            _create_report_notification(db, report, settings)
            notifications = list(report.notifications)
        notification_service.deliver_report_notifications(
            db, report_id=report.id, settings=settings
        )
        db.flush()
        db.refresh(report)
        _sync_delivery_status(report, list(report.notifications))
        db.commit()
        db.refresh(report)
        return report

    report.status = ReportStatus.GENERATING.value
    report.generation_attempts = (report.generation_attempts or 0) + 1
    report.last_error = None
    report_id = report.id
    try:
        payload = generate_report_payload(
            db,
            year=report.period_year,
            month=report.period_month,
            settings=settings,
        )
        path = _write_report_pdf(report, payload, settings)
        report.content = payload
        report.file_reference = str(path)
        report.generated_at = utc_now()
        report.status = ReportStatus.COMPLETED.value
        report.delivery_status = ReportDeliveryStatus.PENDING.value
        report.last_delivery_error = None
        _create_report_notification(db, report, settings)
        notification_service.deliver_report_notifications(
            db, report_id=report.id, settings=settings
        )
        db.flush()
        db.refresh(report)
        _sync_delivery_status(report, list(report.notifications))
        record_audit_event(
            db,
            action="report.monthly_generated",
            entity_type="report",
            entity_id=report.id,
            actor_id=actor_id or report.generated_by_user_id,
            after_data={
                "period_year": report.period_year,
                "period_month": report.period_month,
                "status": report.status,
                "delivery_status": report.delivery_status,
                "file_reference": report.file_reference,
            },
        )
        db.commit()
        db.refresh(report)
        return report
    except Exception as exc:  # noqa: BLE001 - failures are persisted for retry/status tracking
        db.rollback()
        failed = db.get(Report, report_id)
        if failed is not None:
            failed.status = ReportStatus.FAILED.value
            failed.last_error = str(exc)[:2000]
            db.commit()
        raise AppError(
            ErrorCode.INTERNAL_SERVER_ERROR,
            "Monthly report generation failed. Use the retry endpoint after resolving the issue.",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def _create_report_notification(db: Session, report: Report, settings: Settings) -> Notification:
    label = f"{_MONTH_LABELS[report.period_month - 1]} {report.period_year}"
    owner = _active_owner(db)
    subject = f"Monthly Report — {label}"
    body = (
        f"Monthly report for {label} generated for {settings.app_name}.\n"
        f"Period: {report.period_year}-{report.period_month:02d}\n"
        f"Generated at: {report.generated_at.isoformat() if report.generated_at else 'pending'}\n"
    )
    if report.send_email and owner is not None and owner.email:
        body += (
            "The PDF report is attached to this email and is also available in the "
            "owner dashboard under Reports."
        )
        notification = notification_service.create_notification(
            db,
            channel=NotificationChannel.EMAIL,
            kind="monthly_report",
            subject=subject,
            body=body,
            recipient_user_id=owner.id,
            recipient_email=owner.email,
            report_id=report.id,
        )
    else:
        body += "The PDF report is available in the owner dashboard under Reports."
        notification = notification_service.create_notification(
            db,
            channel=NotificationChannel.IN_APP,
            kind="monthly_report",
            subject=subject,
            body=body,
            recipient_user_id=owner.id if owner is not None else None,
            report_id=report.id,
        )
        notification_service.deliver_notification(db, notification, settings)
    db.flush()
    if report.id is not None:
        # Ensure the relationship reflects the newly-created notification in this session.
        db.refresh(report, attribute_names=["notifications"])
    return notification


def retry_report(
    db: Session,
    *,
    actor_id: uuid.UUID,
    report_id: uuid.UUID,
    settings: Settings,
) -> Report:
    report = get_report_or_404(db, report_id)
    if report.status == ReportStatus.COMPLETED.value:
        file_reference = getattr(report, "file_reference", None)
        existing_path = Path(file_reference) if file_reference else None
        if (
            existing_path is None
            or existing_path.suffix.lower() != ".pdf"
            or not existing_path.is_file()
        ) and getattr(report, "content", None) is not None:
            path = regenerate_report_pdf(db, report, settings=settings)
            if path is not None:
                db.flush()
        if not report.notifications:
            _create_report_notification(db, report, settings)
        # Re-arm a failed notification's final attempt for explicit owner retry.
        for notification in report.notifications:
            if notification.status != NotificationStatus.SENT.value:
                notification.max_attempts = notification.attempts + 1
                notification.next_attempt_at = None
        notification_service.deliver_report_notifications(
            db, report_id=report.id, settings=settings
        )
        db.flush()
        db.refresh(report)
        _sync_delivery_status(report, list(report.notifications))
        record_audit_event(
            db,
            action="report.delivery_retried",
            entity_type="report",
            entity_id=report.id,
            actor_id=actor_id,
            after_data={"delivery_status": report.delivery_status},
        )
        db.commit()
        db.refresh(report)
        return report
    return process_report(db, report, settings=settings, actor_id=actor_id)


def refresh_report_delivery_statuses(
    db: Session, *, report_ids: set[uuid.UUID] | None = None
) -> int:
    """Re-synchronise persisted report delivery state after outbox retry attempts.

    Notification retries update the notification rows directly. The scheduler calls this
    helper so completed reports with email delivery in flight move from ``pending`` to
    ``sent`` or ``failed`` once retries finish.
    """
    stmt = select(Report).options(selectinload(Report.notifications))
    if report_ids is not None:
        if not report_ids:
            return 0
        stmt = stmt.where(Report.id.in_(report_ids))
    else:
        stmt = stmt.where(
            Report.status == ReportStatus.COMPLETED.value,
            Report.delivery_status.in_(
                (ReportDeliveryStatus.PENDING.value, ReportDeliveryStatus.FAILED.value)
            ),
        )
    changed = 0
    for report in db.scalars(stmt).all():
        before = (report.delivery_status, report.last_delivery_error)
        _sync_delivery_status(report, list(report.notifications))
        if (report.delivery_status, report.last_delivery_error) != before:
            changed += 1
    if changed:
        db.commit()
    return changed


def process_report_job(report_id: uuid.UUID) -> None:
    """Background worker entry point: opens its own session and processes a report."""
    settings = get_settings()
    session = get_session_factory()()
    try:
        report = session.get(Report, report_id)
        if report is None:
            return
        if report.status in (ReportStatus.PENDING.value, ReportStatus.GENERATING.value):
            process_report(session, report, settings=settings)
    finally:
        session.close()


def process_pending_reports(db: Session, *, settings: Settings, limit: int = 10) -> list[Report]:
    rows = list(
        db.scalars(
            select(Report)
            .where(Report.status == ReportStatus.PENDING.value)
            .order_by(Report.created_at.asc())
            .limit(limit)
        ).all()
    )
    processed: list[Report] = []
    for row in rows:
        try:
            processed.append(process_report(db, row, settings=settings))
        except AppError:
            continue
    return processed


# --------------------------------------------------------------------------- #
# Operational monitoring and audit query
# --------------------------------------------------------------------------- #
def monitoring_overview(db: Session) -> MonitoringOverviewResponse:
    pending_payments = (
        db.scalar(
            select(func.count(Payment.id)).where(Payment.status == PaymentStatus.PENDING.value)
        )
        or 0
    )
    failed_payments = (
        db.scalar(
            select(func.count(Payment.id)).where(
                Payment.status.in_((PaymentStatus.FAILED.value, PaymentStatus.EXPIRED.value))
            )
        )
        or 0
    )
    pending_notifications = (
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.status == NotificationStatus.PENDING.value
            )
        )
        or 0
    )
    failed_notifications = (
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.status == NotificationStatus.FAILED.value
            )
        )
        or 0
    )
    pending_reports = (
        db.scalar(
            select(func.count(Report.id)).where(
                Report.status.in_((ReportStatus.PENDING.value, ReportStatus.GENERATING.value))
            )
        )
        or 0
    )
    failed_reports = (
        db.scalar(select(func.count(Report.id)).where(Report.status == ReportStatus.FAILED.value))
        or 0
    )
    sync_conflicts = (
        db.scalar(
            select(func.count(SyncOperation.id)).where(
                SyncOperation.status == SyncStatus.CONFLICT.value
            )
        )
        or 0
    )
    failed_sync = (
        db.scalar(
            select(func.count(SyncOperation.id)).where(
                SyncOperation.status == SyncStatus.FAILED.value
            )
        )
        or 0
    )
    return MonitoringOverviewResponse(
        database="ok",
        pending_payments=int(pending_payments),
        failed_payments=int(failed_payments),
        pending_notifications=int(pending_notifications),
        failed_notifications=int(failed_notifications),
        pending_reports=int(pending_reports),
        failed_reports=int(failed_reports),
        sync_conflicts=int(sync_conflicts),
        failed_sync_operations=int(failed_sync),
        unresolved_stock_conflicts=int(sync_conflicts),
        generated_at=utc_now(),
    )


def list_audit_logs(
    db: Session,
    *,
    action: str | None = None,
    actor_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> AuditLogListResponse:
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if actor_id is not None:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if start_at is not None:
        stmt = stmt.where(AuditLog.created_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(AuditLog.created_at <= end_at)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        db.scalars(
            stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return AuditLogListResponse(
        items=[AuditLogResponse.model_validate(row) for row in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )
