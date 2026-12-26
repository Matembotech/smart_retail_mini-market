"""POS core business logic: current sale, authoritative totals, completion and receipts."""

import secrets
import uuid
from datetime import datetime
from decimal import Decimal

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.money import to_decimal_money, to_decimal_quantity
from app.core.time import utc_now
from app.modules.audit.service import record_audit_event
from app.modules.catalogue import service as catalogue_service
from app.modules.catalogue.models import Product, ProductUnitConversion, Unit
from app.modules.inventory import service as inventory_service
from app.modules.inventory.models import MovementType
from app.modules.payments import service as payments_service
from app.modules.payments.models import PaymentStatus
from app.modules.pos.models import (
    CorrectionType,
    Sale,
    SaleCorrection,
    SaleItem,
    SaleSource,
    SaleStatus,
)
from app.modules.pos.schemas import (
    ReceiptResponse,
    SaleCorrectionRequest,
    SaleCorrectionResponse,
    SaleCreateRequest,
    SaleDiscountRequest,
    SaleItemAddRequest,
    SaleItemResponse,
    SaleItemsPatchRequest,
    SaleListResponse,
    SaleResponse,
)

_ZERO = Decimal("0.00")


def _q(value: Decimal) -> Decimal:
    return to_decimal_quantity(value)


def generate_sale_number(db: Session) -> str:
    for _ in range(8):
        candidate = f"SALE-{utc_now():%Y%m%d}-{secrets.token_hex(3).upper()}"
        exists = db.scalar(select(Sale.id).where(Sale.sale_number == candidate))
        if exists is None:
            return candidate
    raise AppError(
        ErrorCode.INTERNAL_SERVER_ERROR,
        "Could not allocate a unique sale number. Please retry.",
        status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def _sale_query():
    return select(Sale).options(
        selectinload(Sale.employee),
        selectinload(Sale.items).selectinload(SaleItem.product),
        selectinload(Sale.payments),
        selectinload(Sale.corrections),
    )


def get_sale_or_404(db: Session, sale_id: uuid.UUID) -> Sale:
    sale = db.scalar(_sale_query().where(Sale.id == sale_id))
    if sale is None:
        raise AppError(ErrorCode.NOT_FOUND, "Sale not found.", status.HTTP_404_NOT_FOUND)
    return sale


def _confirmed_total(sale: Sale) -> Decimal:
    payments = getattr(sale, "payments", None) or []
    total = sum(
        (
            Decimal(payment.amount)
            for payment in payments
            if payment.status == PaymentStatus.CONFIRMED.value
        ),
        _ZERO,
    )
    return to_decimal_money(total)


def _recalculate_totals(sale: Sale) -> None:
    subtotal = to_decimal_money(sum((Decimal(item.line_total) for item in sale.items), _ZERO))
    sale.subtotal = subtotal
    discount = to_decimal_money(Decimal(getattr(sale, "discount_total", _ZERO) or _ZERO))
    if discount > subtotal:
        discount = subtotal
    sale.discount_total = discount
    sale.grand_total = to_decimal_money(subtotal - discount)


def create_sale_draft(
    db: Session,
    *,
    actor_id: uuid.UUID,
    payload: SaleCreateRequest,
    idempotency_key: str | None = None,
) -> Sale:
    if idempotency_key:
        idempotency_key = idempotency_key.strip() or None
    if idempotency_key:
        existing = db.scalar(_sale_query().where(Sale.idempotency_key == idempotency_key))
        if existing is not None:
            if existing.employee_id != actor_id:
                raise AppError(
                    ErrorCode.IDEMPOTENCY_CONFLICT,
                    "This idempotency key was already used by another sale.",
                    status.HTTP_409_CONFLICT,
                )
            return existing

    sale = Sale(
        sale_number=generate_sale_number(db),
        employee_id=actor_id,
        status=SaleStatus.DRAFT.value,
        source=SaleSource.ONLINE.value,
        subtotal=_ZERO,
        discount_total=_ZERO,
        grand_total=_ZERO,
        note=payload.note,
        idempotency_key=idempotency_key,
    )
    db.add(sale)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            ErrorCode.IDEMPOTENCY_CONFLICT,
            "A sale with this idempotency key already exists.",
            status.HTTP_409_CONFLICT,
        ) from exc
    record_audit_event(
        db,
        action="sale.draft_created",
        entity_type="sale",
        entity_id=sale.id,
        actor_id=actor_id,
        after_data={"sale_number": sale.sale_number, "status": sale.status},
    )
    db.commit()
    return get_sale_or_404(db, sale.id)


def resolve_sale_line(
    db: Session, line: SaleItemAddRequest
) -> tuple[Product, ProductUnitConversion, Unit]:
    if line.barcode_value:
        resolution = catalogue_service.resolve_barcode(db, barcode_value=line.barcode_value)
        product = catalogue_service.get_product_or_404(db, resolution.product.id)
        conversion = next(
            (item for item in product.unit_conversions if item.unit_id == resolution.unit.id),
            None,
        )
        if conversion is None:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "The barcode unit has no conversion configured for this product.",
                status.HTTP_409_CONFLICT,
            )
    else:
        product = catalogue_service.get_product_or_404(db, line.product_id)
        if not product.is_active:
            raise AppError(
                ErrorCode.PRODUCT_INACTIVE,
                "Product is inactive and cannot be sold.",
                status.HTTP_409_CONFLICT,
            )
        if line.unit_id is not None:
            conversion = next(
                (item for item in product.unit_conversions if item.unit_id == line.unit_id),
                None,
            )
            if conversion is None:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    "No unit conversion is configured for this product and unit.",
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
        else:
            conversion = next(
                (item for item in product.unit_conversions if item.is_default_sale_unit),
                None,
            )
            if conversion is None:
                conversion = next(
                    (
                        item
                        for item in product.unit_conversions
                        if item.unit_id == product.base_unit_id
                    ),
                    None,
                )
            if conversion is None:
                conversion = next(iter(product.unit_conversions), None)
            if conversion is None:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    "Product has no configured selling unit.",
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
    unit = getattr(conversion, "unit", None)
    if unit is None:
        unit = db.get(Unit, conversion.unit_id)
    if unit is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unit not found.", status.HTTP_404_NOT_FOUND)
    return product, conversion, unit


def _new_sale_item(
    sale: Sale,
    *,
    product: Product,
    conversion: ProductUnitConversion,
    unit: Unit,
    quantity: Decimal,
) -> SaleItem:
    unit_price = catalogue_service.resolve_sale_price(product, conversion)
    return SaleItem(
        sale_id=sale.id,
        product_id=product.id,
        product_name_snapshot=product.name,
        unit_id=unit.id,
        unit_symbol_snapshot=unit.symbol,
        quantity=quantity,
        factor_to_base=conversion.factor_to_base,
        unit_price=unit_price,
        cost_price_snapshot=to_decimal_money(Decimal(product.cost_price or 0)),
        line_total=to_decimal_money(quantity * unit_price),
    )


def patch_sale_items(
    db: Session,
    *,
    actor_id: uuid.UUID,
    sale_id: uuid.UUID,
    payload: SaleItemsPatchRequest,
) -> Sale:
    sale = get_sale_or_404(db, sale_id)
    if sale.status != SaleStatus.DRAFT.value:
        raise AppError(
            ErrorCode.SALE_NOT_EDITABLE,
            "Only draft sales can be modified.",
            status.HTTP_409_CONFLICT,
        )

    for remove_id in payload.remove:
        item = next((entry for entry in sale.items if entry.id == remove_id), None)
        if item is None:
            raise AppError(ErrorCode.NOT_FOUND, "Sale item not found.", status.HTTP_404_NOT_FOUND)
        sale.items.remove(item)
        db.delete(item)

    for update in payload.update:
        item = next((entry for entry in sale.items if entry.id == update.item_id), None)
        if item is None:
            raise AppError(ErrorCode.NOT_FOUND, "Sale item not found.", status.HTTP_404_NOT_FOUND)
        item.quantity = _q(update.quantity)
        item.line_total = to_decimal_money(Decimal(item.quantity) * Decimal(item.unit_price))

    for add_line in payload.add:
        product, conversion, unit = resolve_sale_line(db, add_line)
        unit_price = catalogue_service.resolve_sale_price(product, conversion)
        quantity = _q(add_line.quantity)
        existing = next(
            (
                entry
                for entry in sale.items
                if entry.product_id == product.id
                and entry.unit_id == unit.id
                and Decimal(entry.unit_price) == unit_price
            ),
            None,
        )
        if existing is not None:
            existing.quantity = _q(Decimal(existing.quantity) + quantity)
            existing.line_total = to_decimal_money(
                Decimal(existing.quantity) * Decimal(existing.unit_price)
            )
        else:
            sale.items.append(
                _new_sale_item(
                    sale,
                    product=product,
                    conversion=conversion,
                    unit=unit,
                    quantity=quantity,
                )
            )

    _recalculate_totals(sale)
    record_audit_event(
        db,
        action="sale.items_updated",
        entity_type="sale",
        entity_id=sale.id,
        actor_id=actor_id,
        after_data={
            "sale_number": sale.sale_number,
            "item_count": len(sale.items),
            "subtotal": str(sale.subtotal),
            "discount_total": str(sale.discount_total),
            "grand_total": str(sale.grand_total),
        },
    )
    db.commit()
    return get_sale_or_404(db, sale.id)


def apply_sale_discount(
    db: Session,
    *,
    actor_id: uuid.UUID,
    sale_id: uuid.UUID,
    payload: SaleDiscountRequest,
) -> Sale:
    sale = get_sale_or_404(db, sale_id)
    if sale.status != SaleStatus.DRAFT.value:
        raise AppError(
            ErrorCode.SALE_NOT_EDITABLE,
            "Discounts can only be applied to a draft sale.",
            status.HTTP_409_CONFLICT,
        )
    subtotal = to_decimal_money(Decimal(sale.subtotal))
    before_discount = to_decimal_money(Decimal(sale.discount_total))
    if payload.discount_percent is not None:
        discount = to_decimal_money(subtotal * payload.discount_percent / Decimal("100"))
    else:
        discount = to_decimal_money(payload.discount_amount or _ZERO)
    if discount > subtotal:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Discount cannot exceed the sale subtotal.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    sale.discount_total = discount
    sale.grand_total = to_decimal_money(subtotal - discount)
    record_audit_event(
        db,
        action="sale.discount_applied",
        entity_type="sale",
        entity_id=sale.id,
        actor_id=actor_id,
        before_data={
            "discount_total": str(before_discount),
            "grand_total": str(subtotal - before_discount),
        },
        after_data={
            "discount_total": str(sale.discount_total),
            "grand_total": str(sale.grand_total),
        },
        reason=payload.reason,
    )
    db.commit()
    return get_sale_or_404(db, sale.id)


def discard_sale_draft(db: Session, *, actor_id: uuid.UUID, sale_id: uuid.UUID) -> None:
    sale = get_sale_or_404(db, sale_id)
    if sale.status != SaleStatus.DRAFT.value:
        raise AppError(
            ErrorCode.SALE_NOT_EDITABLE,
            "Completed sales cannot be deleted; use void or refund instead.",
            status.HTTP_409_CONFLICT,
        )
    payments = list(getattr(sale, "payments", None) or [])
    if any(payment.status == PaymentStatus.CONFIRMED.value for payment in payments):
        raise AppError(
            ErrorCode.CONFLICT,
            "Draft sale has confirmed payments and cannot be discarded. Complete the sale "
            "or record the remaining payment according to the refund policy.",
            status.HTTP_409_CONFLICT,
        )
    # Unconfirmed payment attempts carry no monetary value; remove them with the draft so
    # foreign-key constraints do not block discarding the sale.
    discarded_payments = len(payments)
    for payment in payments:
        db.delete(payment)
    record_audit_event(
        db,
        action="sale.draft_discarded",
        entity_type="sale",
        entity_id=sale.id,
        actor_id=actor_id,
        after_data={
            "sale_number": sale.sale_number,
            "discarded_unconfirmed_payments": discarded_payments,
        },
    )
    db.delete(sale)
    db.commit()


def finalize_sale_if_ready(
    db: Session,
    sale: Sale,
    *,
    actor_id: uuid.UUID,
    settings: Settings,
) -> bool:
    """Complete a draft sale atomically when confirmed payments cover the total.

    Does not commit; callers commit after their full operation succeeds.
    """
    if sale.status != SaleStatus.DRAFT.value:
        return False
    due = to_decimal_money(Decimal(sale.grand_total))
    paid = _confirmed_total(sale)
    if paid < due:
        return False
    if not sale.items:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Cannot complete a sale without items.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    default_level = Decimal(settings.low_stock_default_threshold)
    for item in sale.items:
        base_quantity = _q(Decimal(item.quantity) * Decimal(item.factor_to_base))
        inventory_service.apply_stock_movement(
            db,
            product_id=item.product_id,
            base_quantity_delta=-base_quantity,
            movement_type=MovementType.SALE,
            source_type="sale",
            source_id=sale.id,
            actor_id=actor_id,
            reason=f"Sale {sale.sale_number}",
            allow_negative=settings.allow_negative_stock,
            default_reorder_level=default_level,
        )

    sale.status = SaleStatus.COMPLETED.value
    sale.completed_at = utc_now()
    record_audit_event(
        db,
        action="sale.completed",
        entity_type="sale",
        entity_id=sale.id,
        actor_id=actor_id,
        after_data={
            "sale_number": sale.sale_number,
            "subtotal": str(sale.subtotal),
            "discount_total": str(sale.discount_total),
            "grand_total": str(sale.grand_total),
            "amount_paid": str(paid),
            "items": len(sale.items),
        },
    )
    db.flush()
    return True


def complete_sale(
    db: Session,
    *,
    actor_id: uuid.UUID,
    sale_id: uuid.UUID,
    idempotency_key: str | None,
    settings: Settings,
) -> Sale:
    sale = get_sale_or_404(db, sale_id)
    key = idempotency_key.strip() if idempotency_key else None
    key = key or None

    if key:
        existing_id = db.scalar(
            select(Sale.id).where(Sale.idempotency_key == key, Sale.id != sale.id)
        )
        if existing_id is not None:
            raise AppError(
                ErrorCode.IDEMPOTENCY_CONFLICT,
                "This idempotency key was already used by another sale.",
                status.HTTP_409_CONFLICT,
            )
    if sale.status == SaleStatus.COMPLETED.value:
        return sale
    if sale.status != SaleStatus.DRAFT.value:
        raise AppError(
            ErrorCode.SALE_NOT_EDITABLE,
            "Only draft sales can be completed.",
            status.HTTP_409_CONFLICT,
        )
    if not sale.items:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Cannot complete a sale without items.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if sale.idempotency_key and key and sale.idempotency_key != key:
        raise AppError(
            ErrorCode.IDEMPOTENCY_CONFLICT,
            "Sale was created with a different idempotency key.",
            status.HTTP_409_CONFLICT,
        )
    if key and not sale.idempotency_key:
        sale.idempotency_key = key

    paid = _confirmed_total(sale)
    due = to_decimal_money(Decimal(sale.grand_total))
    if paid < due:
        raise AppError(
            ErrorCode.PAYMENT_PENDING,
            "Payment is not fully confirmed. Complete or reconcile payment before "
            "finalizing the sale.",
            status.HTTP_409_CONFLICT,
            details={"amount_due": str(due), "amount_paid": str(paid)},
        )

    try:
        finalize_sale_if_ready(db, sale, actor_id=actor_id, settings=settings)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            ErrorCode.IDEMPOTENCY_CONFLICT,
            "Sale completion conflicted with an existing idempotency key.",
            status.HTTP_409_CONFLICT,
        ) from exc
    return get_sale_or_404(db, sale.id)


def correct_sale(
    db: Session,
    *,
    actor_id: uuid.UUID,
    sale_id: uuid.UUID,
    correction_type: CorrectionType,
    payload: SaleCorrectionRequest,
    settings: Settings,
) -> Sale:
    sale = get_sale_or_404(db, sale_id)
    if sale.status != SaleStatus.COMPLETED.value:
        raise AppError(
            ErrorCode.SALE_NOT_EDITABLE,
            "Only completed sales can be voided or refunded.",
            status.HTTP_409_CONFLICT,
        )

    if payload.restock:
        movement_type = (
            MovementType.VOID if correction_type == CorrectionType.VOID else MovementType.REFUND
        )
        for item in sale.items:
            base_quantity = _q(Decimal(item.quantity) * Decimal(item.factor_to_base))
            inventory_service.apply_stock_movement(
                db,
                product_id=item.product_id,
                base_quantity_delta=base_quantity,
                movement_type=movement_type,
                source_type="sale",
                source_id=sale.id,
                actor_id=actor_id,
                reason=payload.reason,
                allow_negative=settings.allow_negative_stock,
                default_reorder_level=Decimal(settings.low_stock_default_threshold),
            )

    reversed_count = payments_service.reverse_payments_for_sale(
        db, sale_id=sale.id, actor_id=actor_id, reason=payload.reason
    )

    now = utc_now()
    if correction_type == CorrectionType.VOID:
        sale.status = SaleStatus.VOIDED.value
        sale.voided_at = now
        action = "sale.voided"
    else:
        sale.status = SaleStatus.REFUNDED.value
        sale.refunded_at = now
        action = "sale.refunded"

    correction = SaleCorrection(
        sale_id=sale.id,
        correction_type=correction_type.value,
        amount=to_decimal_money(Decimal(sale.grand_total)),
        restock=payload.restock,
        reason=payload.reason,
        actor_id=actor_id,
    )
    db.add(correction)
    sale.corrections.append(correction)
    record_audit_event(
        db,
        action=action,
        entity_type="sale",
        entity_id=sale.id,
        actor_id=actor_id,
        after_data={
            "sale_number": sale.sale_number,
            "status": sale.status,
            "amount": str(sale.grand_total),
            "restock": payload.restock,
            "reversed_payments": reversed_count,
        },
        reason=payload.reason,
    )
    db.commit()
    return get_sale_or_404(db, sale.id)


def list_sales(
    db: Session,
    *,
    status_filter: SaleStatus | None = None,
    employee_id: uuid.UUID | None = None,
    source: SaleSource | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> SaleListResponse:
    stmt = select(Sale)
    if status_filter is not None:
        stmt = stmt.where(Sale.status == status_filter.value)
    if employee_id is not None:
        stmt = stmt.where(Sale.employee_id == employee_id)
    if source is not None:
        stmt = stmt.where(Sale.source == source.value)
    if start_date is not None:
        stmt = stmt.where(Sale.created_at >= start_date)
    if end_date is not None:
        stmt = stmt.where(Sale.created_at <= end_date)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    ids = [
        row
        for row in db.scalars(
            stmt.with_only_columns(Sale.id)
            .order_by(Sale.created_at.desc(), Sale.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    ]
    if not ids:
        return SaleListResponse(items=[], total=int(total), limit=limit, offset=offset)
    rows = list(
        db.scalars(
            _sale_query().where(Sale.id.in_(ids)).order_by(Sale.created_at.desc(), Sale.id.desc())
        ).all()
    )
    return SaleListResponse(
        items=[sale_response(sale) for sale in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


def sale_item_response(item: SaleItem) -> SaleItemResponse:
    return SaleItemResponse.model_validate(item)


def sale_response(sale: Sale) -> SaleResponse:
    paid = _confirmed_total(sale)
    due = (
        to_decimal_money(max(Decimal(sale.grand_total) - paid, _ZERO))
        if sale.status == SaleStatus.DRAFT.value
        else _ZERO
    )
    employee = getattr(sale, "employee", None)
    return SaleResponse(
        id=sale.id,
        sale_number=sale.sale_number,
        employee_id=sale.employee_id,
        employee_name=getattr(employee, "full_name", None) if employee is not None else None,
        status=SaleStatus(sale.status),
        source=SaleSource(sale.source),
        subtotal=sale.subtotal,
        discount_total=sale.discount_total,
        grand_total=sale.grand_total,
        amount_paid=paid,
        amount_due=due,
        note=sale.note,
        idempotency_key=sale.idempotency_key,
        created_at=sale.created_at,
        updated_at=sale.updated_at,
        completed_at=sale.completed_at,
        voided_at=sale.voided_at,
        refunded_at=sale.refunded_at,
        items=[sale_item_response(item) for item in sale.items],
        payments=[
            payments_service.PaymentResponse.model_validate(payment)
            for payment in (getattr(sale, "payments", None) or [])
        ],
        corrections=[
            SaleCorrectionResponse.model_validate(correction)
            for correction in (getattr(sale, "corrections", None) or [])
        ],
    )


def build_receipt(db: Session, *, sale_id: uuid.UUID, settings: Settings) -> ReceiptResponse:
    sale = get_sale_or_404(db, sale_id)
    if sale.status == SaleStatus.DRAFT.value:
        raise AppError(
            ErrorCode.PAYMENT_PENDING,
            "Receipt is available only after payment is confirmed and the sale is completed.",
            status.HTTP_409_CONFLICT,
        )
    response = sale_response(sale)
    issued_at = sale.completed_at or sale.created_at
    return ReceiptResponse(
        business_name=settings.app_name,
        receipt_number=sale.sale_number,
        sale_id=sale.id,
        sale_number=sale.sale_number,
        status=response.status,
        issued_at=issued_at,
        cashier_id=sale.employee_id,
        cashier_name=response.employee_name,
        currency=settings.default_currency,
        items=response.items,
        subtotal=response.subtotal,
        discount_total=response.discount_total,
        grand_total=response.grand_total,
        payments=response.payments,
        corrections=response.corrections,
        receipt_data={
            "sale_status": response.status.value,
            "payment_statuses": [payment.status.value for payment in response.payments],
            "completed_at": sale.completed_at.isoformat() if sale.completed_at else None,
        },
    )
