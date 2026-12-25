"""Offline POS synchronisation: idempotent submission, conflict detection and resolution."""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.money import to_decimal_money, to_decimal_quantity
from app.core.time import utc_now
from app.modules.audit.service import record_audit_event
from app.modules.inventory.models import InventoryBalance
from app.modules.payments.models import Payment, PaymentMethod, PaymentStatus
from app.modules.pos import service as pos_service
from app.modules.pos.models import Sale, SaleItem, SaleSource, SaleStatus
from app.modules.pos.schemas import SaleItemAddRequest
from app.modules.pos.service import sale_response
from app.modules.sync.models import SyncOperation
from app.modules.sync.schemas import (
    OfflineSaleSubmitRequest,
    SyncOperationListResponse,
    SyncOperationResponse,
    SyncResolveRequest,
    SyncStatus,
    SyncSubmitResponse,
)

_ZERO = Decimal("0.00")


@dataclass
class _ResolvedLine:
    product_id: uuid.UUID
    product_name: str
    unit_id: uuid.UUID
    unit_symbol: str
    quantity: Decimal
    factor_to_base: Decimal
    unit_price: Decimal
    cost_price: Decimal
    line_total: Decimal


@dataclass
class _Evaluation:
    lines: list[_ResolvedLine]
    subtotal: Decimal
    discount_total: Decimal
    grand_total: Decimal
    conflicts: list[dict[str, Any]]
    base_requirements: dict[uuid.UUID, Decimal]


def _operation_query():
    return select(SyncOperation).options(selectinload(SyncOperation.sale))


def get_operation_or_404(db: Session, operation_id: uuid.UUID) -> SyncOperation:
    operation = db.scalar(_operation_query().where(SyncOperation.id == operation_id))
    if operation is None:
        raise AppError(ErrorCode.NOT_FOUND, "Sync operation not found.", status.HTTP_404_NOT_FOUND)
    return operation


def _resolve_key(payload: OfflineSaleSubmitRequest, header_key: str | None) -> str:
    key = (header_key or payload.idempotency_key or payload.client_transaction_id or "").strip()
    if not key:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "An idempotency key is required for offline sync.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    return key


def _serialize_payload(payload: OfflineSaleSubmitRequest) -> dict[str, Any]:
    return payload.model_dump(mode="json")


def _evaluate_payload(
    db: Session,
    payload: OfflineSaleSubmitRequest,
    *,
    settings: Settings,
    refresh_from_db: bool = False,
) -> _Evaluation:
    lines: list[_ResolvedLine] = []
    conflicts: list[dict[str, Any]] = []
    base_requirements: dict[uuid.UUID, Decimal] = {}

    for item in payload.items:
        product, conversion, unit = pos_service.resolve_sale_line(
            db,
            SaleItemAddRequest(
                product_id=item.product_id,
                barcode_value=item.barcode_value,
                unit_id=item.unit_id,
                quantity=item.quantity,
            ),
        )
        unit_price = pos_service.catalogue_service.resolve_sale_price(product, conversion)
        quantity = to_decimal_quantity(item.quantity)
        line_total = to_decimal_money(quantity * unit_price)
        if item.unit_price is not None and to_decimal_money(item.unit_price) != unit_price:
            conflicts.append(
                {
                    "type": "price_changed",
                    "product_id": str(product.id),
                    "client_unit_price": str(to_decimal_money(item.unit_price)),
                    "server_unit_price": str(unit_price),
                }
            )
        lines.append(
            _ResolvedLine(
                product_id=product.id,
                product_name=product.name,
                unit_id=unit.id,
                unit_symbol=unit.symbol,
                quantity=quantity,
                factor_to_base=Decimal(conversion.factor_to_base),
                unit_price=unit_price,
                cost_price=to_decimal_money(Decimal(product.cost_price or 0)),
                line_total=line_total,
            )
        )
        base_qty = to_decimal_quantity(quantity * Decimal(conversion.factor_to_base))
        base_requirements[product.id] = to_decimal_quantity(
            base_requirements.get(product.id, Decimal("0")) + base_qty
        )

    subtotal = to_decimal_money(sum((line.line_total for line in lines), _ZERO))
    requested_discount = to_decimal_money(payload.discount_amount)
    if requested_discount > subtotal:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Discount cannot exceed the sale subtotal.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    discount_total = requested_discount
    grand_total = to_decimal_money(subtotal - discount_total)

    if (
        payload.client_grand_total is not None
        and to_decimal_money(payload.client_grand_total) != grand_total
    ):
        conflicts.append(
            {
                "type": "total_changed",
                "client_grand_total": str(to_decimal_money(payload.client_grand_total)),
                "server_grand_total": str(grand_total),
            }
        )

    if not settings.allow_negative_stock:
        for product_id, required in base_requirements.items():
            balance = db.scalar(
                select(InventoryBalance).where(InventoryBalance.product_id == product_id)
            )
            available = Decimal(balance.on_hand_base_qty) if balance is not None else Decimal("0")
            if available < required:
                conflicts.append(
                    {
                        "type": "insufficient_stock",
                        "product_id": str(product_id),
                        "requested_base_qty": str(required),
                        "available_base_qty": str(available),
                    }
                )

    payment_total = sum((to_decimal_money(p.amount) for p in payload.payments), _ZERO)
    if payment_total < grand_total:
        conflicts.append(
            {
                "type": "insufficient_payment_allocation",
                "payments_total": str(payment_total),
                "server_grand_total": str(grand_total),
            }
        )
    elif payment_total > grand_total:
        conflicts.append(
            {
                "type": "payment_allocation_exceeds_total",
                "payments_total": str(payment_total),
                "server_grand_total": str(grand_total),
            }
        )
    return _Evaluation(
        lines=lines,
        subtotal=subtotal,
        discount_total=discount_total,
        grand_total=grand_total,
        conflicts=conflicts,
        base_requirements=base_requirements,
    )


def _build_payments(
    sale: Sale,
    payload: OfflineSaleSubmitRequest,
    *,
    actor_id: uuid.UUID,
) -> None:
    remaining = to_decimal_money(Decimal(sale.grand_total))
    for payment_input in payload.payments:
        amount = to_decimal_money(payment_input.amount)
        if amount > remaining:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Payment allocations exceed the sale grand total.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                details={"remaining": str(remaining), "requested": str(amount)},
            )
        if payment_input.method == PaymentMethod.CASH:
            tendered = to_decimal_money(payment_input.amount_tendered or amount)
            if tendered < amount:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    "Cash tendered must be at least the payment amount.",
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
            payment = Payment(
                sale_id=sale.id,
                method=payment_input.method.value,
                amount=amount,
                status=PaymentStatus.CONFIRMED.value,
                amount_tendered=tendered,
                change_amount=to_decimal_money(tendered - amount),
                provider_reference=payment_input.provider_reference,
                created_by_user_id=actor_id,
                confirmed_at=utc_now(),
            )
        else:
            payment = Payment(
                sale_id=sale.id,
                method=payment_input.method.value,
                amount=amount,
                status=PaymentStatus.PENDING.value,
                provider_reference=payment_input.provider_reference
                or f"{payment_input.method.value.upper()}-{uuid.uuid4().hex[:12].upper()}",
                created_by_user_id=actor_id,
            )
        sale.payments.append(payment)
        remaining = to_decimal_money(remaining - amount)


def _materialize_sale(
    db: Session,
    *,
    actor_id: uuid.UUID,
    payload: OfflineSaleSubmitRequest,
    evaluation: _Evaluation,
    key: str,
    settings: Settings,
    allow_negative_override: bool = False,
) -> Sale:
    sale = Sale(
        sale_number=pos_service.generate_sale_number(db),
        employee_id=actor_id,
        status=SaleStatus.DRAFT.value,
        source=SaleSource.OFFLINE.value,
        subtotal=evaluation.subtotal,
        discount_total=evaluation.discount_total,
        grand_total=evaluation.grand_total,
        note=payload.note,
        idempotency_key=key,
    )
    db.add(sale)
    db.flush()
    for line in evaluation.lines:
        sale.items.append(
            SaleItem(
                sale_id=sale.id,
                product_id=line.product_id,
                product_name_snapshot=line.product_name,
                unit_id=line.unit_id,
                unit_symbol_snapshot=line.unit_symbol,
                quantity=line.quantity,
                factor_to_base=line.factor_to_base,
                unit_price=line.unit_price,
                cost_price_snapshot=line.cost_price,
                line_total=line.line_total,
            )
        )
    _build_payments(sale, payload, actor_id=actor_id)
    db.flush()

    if evaluation.grand_total == Decimal("0.00") or any(
        payment.status == PaymentStatus.CONFIRMED.value for payment in sale.payments
    ):
        effective_settings = settings
        if allow_negative_override and not settings.allow_negative_stock:
            effective_settings = settings.model_copy(update={"allow_negative_stock": True})
        pos_service.finalize_sale_if_ready(db, sale, actor_id=actor_id, settings=effective_settings)
    return sale


def _record_conflict(
    db: Session,
    *,
    actor_id: uuid.UUID,
    payload: OfflineSaleSubmitRequest,
    key: str,
    conflicts: list[dict[str, Any]],
) -> SyncOperation:
    reason = (
        "; ".join(f"{item['type']} ({item.get('product_id', 'sale')})" for item in conflicts)
        or "Offline sale conflict"
    )
    operation = SyncOperation(
        client_transaction_id=payload.client_transaction_id,
        idempotency_key=key,
        device_id=payload.device_id,
        employee_id=actor_id,
        status=SyncStatus.CONFLICT.value,
        request_payload=_serialize_payload(payload),
        result_payload={"conflicts": conflicts},
        conflict_reason=reason,
        error_code=str(ErrorCode.SYNC_CONFLICT),
        attempts=1,
    )
    db.add(operation)
    db.flush()
    record_audit_event(
        db,
        action="sync.sale_conflict",
        entity_type="sync_operation",
        entity_id=operation.id,
        actor_id=actor_id,
        after_data={
            "client_transaction_id": operation.client_transaction_id,
            "conflicts": conflicts,
        },
    )
    db.commit()
    return operation


def _replay_response(operation: SyncOperation) -> SyncSubmitResponse:
    sale = operation.sale
    if operation.status == SyncStatus.SYNCED.value and sale is not None:
        message = "Offline sale was already accepted; returning the original result."
    elif operation.status == SyncStatus.CONFLICT.value:
        message = "Offline sale previously synced with a conflict awaiting owner resolution."
    else:
        message = f"Offline sale previously processed with status '{operation.status}'."
    return SyncSubmitResponse(
        message=message,
        replayed=True,
        operation=SyncOperationResponse.model_validate(operation),
        sale=sale_response(sale) if sale is not None else None,
    )


def submit_offline_sale(
    db: Session,
    *,
    actor_id: uuid.UUID,
    payload: OfflineSaleSubmitRequest,
    idempotency_key: str | None,
    settings: Settings,
    can_apply_discount: bool = False,
) -> SyncSubmitResponse:
    if payload.discount_amount > Decimal("0.00") and not can_apply_discount:
        raise AppError(
            ErrorCode.PERMISSION_DENIED,
            "Applying a discount on an offline sale requires the apply_discount permission.",
            status.HTTP_403_FORBIDDEN,
        )
    key = _resolve_key(payload, idempotency_key)
    existing = db.scalar(
        _operation_query().where(
            or_(
                SyncOperation.idempotency_key == key,
                SyncOperation.client_transaction_id == payload.client_transaction_id,
            )
        )
    )
    if existing is not None:
        if existing.employee_id is not None and existing.employee_id != actor_id:
            raise AppError(
                ErrorCode.IDEMPOTENCY_CONFLICT,
                "This offline transaction was submitted by another user.",
                status.HTTP_409_CONFLICT,
            )
        return _replay_response(existing)

    existing_sale_id = db.scalar(select(Sale.id).where(Sale.idempotency_key == key))
    if existing_sale_id is not None:
        raise AppError(
            ErrorCode.IDEMPOTENCY_CONFLICT,
            "This idempotency key is already attached to an existing sale.",
            status.HTTP_409_CONFLICT,
        )

    evaluation = _evaluate_payload(db, payload, settings=settings)
    if evaluation.conflicts:
        operation = _record_conflict(
            db,
            actor_id=actor_id,
            payload=payload,
            key=key,
            conflicts=evaluation.conflicts,
        )
        raise AppError(
            ErrorCode.SYNC_CONFLICT,
            "Offline sale conflicts with current server prices, stock or payment data. "
            "Owner resolution is required.",
            status.HTTP_409_CONFLICT,
            details={
                "operation_id": str(operation.id),
                "conflicts": evaluation.conflicts,
            },
        )

    operation = SyncOperation(
        client_transaction_id=payload.client_transaction_id,
        idempotency_key=key,
        device_id=payload.device_id,
        employee_id=actor_id,
        status=SyncStatus.PENDING.value,
        request_payload=_serialize_payload(payload),
        attempts=1,
    )
    db.add(operation)
    try:
        sale = _materialize_sale(
            db,
            actor_id=actor_id,
            payload=payload,
            evaluation=evaluation,
            key=key,
            settings=settings,
        )
        operation.sale_id = sale.id
        operation.status = SyncStatus.SYNCED.value
        operation.synced_at = utc_now()
        operation.result_payload = {
            "sale_id": str(sale.id),
            "sale_number": sale.sale_number,
            "sale_status": sale.status,
            "grand_total": str(sale.grand_total),
        }
        record_audit_event(
            db,
            action="sync.sale_synced",
            entity_type="sync_operation",
            entity_id=operation.id,
            actor_id=actor_id,
            after_data=operation.result_payload,
        )
        db.commit()
    except AppError as exc:
        db.rollback()
        if exc.code == str(ErrorCode.INSUFFICIENT_STOCK):
            conflicts = [{"type": "insufficient_stock", "message": exc.message}]
            conflict_op = _record_conflict(
                db, actor_id=actor_id, payload=payload, key=key, conflicts=conflicts
            )
            raise AppError(
                ErrorCode.SYNC_CONFLICT,
                "Insufficient stock while syncing the offline sale. Owner resolution is required.",
                status.HTTP_409_CONFLICT,
                details={"operation_id": str(conflict_op.id), "conflicts": conflicts},
            ) from exc
        raise
    operation = get_operation_or_404(db, operation.id)
    return SyncSubmitResponse(
        message="Offline sale accepted and reconciled on the server.",
        replayed=False,
        operation=SyncOperationResponse.model_validate(operation),
        sale=sale_response(operation.sale) if operation.sale is not None else None,
    )


def list_operations(
    db: Session,
    *,
    actor_id: uuid.UUID,
    is_owner: bool,
    status_filter: SyncStatus | None = None,
    device_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> SyncOperationListResponse:
    stmt = select(SyncOperation)
    if not is_owner:
        stmt = stmt.where(SyncOperation.employee_id == actor_id)
    if status_filter is not None:
        stmt = stmt.where(SyncOperation.status == status_filter.value)
    if device_id:
        stmt = stmt.where(SyncOperation.device_id == device_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        db.scalars(
            stmt.options(selectinload(SyncOperation.sale))
            .order_by(SyncOperation.created_at.desc(), SyncOperation.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return SyncOperationListResponse(
        items=[SyncOperationResponse.model_validate(row) for row in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


def get_operation(db: Session, operation_id: uuid.UUID) -> SyncOperationResponse:
    return SyncOperationResponse.model_validate(get_operation_or_404(db, operation_id))


def resolve_conflict(
    db: Session,
    *,
    actor_id: uuid.UUID,
    operation_id: uuid.UUID,
    payload: SyncResolveRequest,
    settings: Settings,
) -> SyncSubmitResponse:
    operation = get_operation_or_404(db, operation_id)
    if operation.status != SyncStatus.CONFLICT.value:
        raise AppError(
            ErrorCode.CONFLICT,
            "Only operations in conflict state can be resolved.",
            status.HTTP_409_CONFLICT,
        )
    if payload.action == "reject":
        operation.status = SyncStatus.FAILED.value
        operation.error_code = "SYNC_REJECTED"
        operation.conflict_reason = f"Rejected by owner: {payload.reason}"
        operation.result_payload = {
            **(operation.result_payload or {}),
            "resolution": "rejected",
            "reason": payload.reason,
        }
        record_audit_event(
            db,
            action="sync.conflict_rejected",
            entity_type="sync_operation",
            entity_id=operation.id,
            actor_id=actor_id,
            after_data={"client_transaction_id": operation.client_transaction_id},
            reason=payload.reason,
        )
        db.commit()
        db.refresh(operation)
        return SyncSubmitResponse(
            message="Conflict rejected. The offline sale was not recorded.",
            operation=SyncOperationResponse.model_validate(operation),
            sale=None,
        )

    if operation.sale_id is not None:
        raise AppError(
            ErrorCode.CONFLICT,
            "This sync operation already has a linked sale.",
            status.HTTP_409_CONFLICT,
        )
    try:
        request_payload = OfflineSaleSubmitRequest.model_validate(operation.request_payload or {})
    except Exception as exc:  # pragma: no cover - stored payload should always be valid
        raise AppError(
            ErrorCode.INTERNAL_SERVER_ERROR,
            "Stored offline sale payload is invalid.",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc

    evaluation = _evaluate_payload(db, request_payload, settings=settings, refresh_from_db=True)
    blocking = [
        item
        for item in evaluation.conflicts
        if not (item["type"] == "insufficient_stock" and payload.override_stock)
        and item["type"] not in {"price_changed", "total_changed"}
    ]
    if blocking:
        raise AppError(
            ErrorCode.SYNC_CONFLICT,
            "Offline sale still has blocking conflicts.",
            status.HTTP_409_CONFLICT,
            details={"operation_id": str(operation.id), "conflicts": blocking},
        )

    existing_sale_id = db.scalar(
        select(Sale.id).where(Sale.idempotency_key == operation.idempotency_key)
    )
    if existing_sale_id is not None:
        raise AppError(
            ErrorCode.IDEMPOTENCY_CONFLICT,
            "An existing sale already uses this idempotency key.",
            status.HTTP_409_CONFLICT,
        )

    sale = _materialize_sale(
        db,
        actor_id=actor_id,
        payload=request_payload,
        evaluation=evaluation,
        key=operation.idempotency_key,
        settings=settings,
        allow_negative_override=payload.override_stock,
    )
    operation.sale_id = sale.id
    operation.status = SyncStatus.SYNCED.value
    operation.conflict_reason = None
    operation.error_code = None
    operation.synced_at = utc_now()
    operation.result_payload = {
        "sale_id": str(sale.id),
        "sale_number": sale.sale_number,
        "sale_status": sale.status,
        "grand_total": str(sale.grand_total),
        "resolution": "approved",
        "reason": payload.reason,
        "override_stock": payload.override_stock,
    }
    record_audit_event(
        db,
        action="sync.conflict_approved",
        entity_type="sync_operation",
        entity_id=operation.id,
        actor_id=actor_id,
        after_data=operation.result_payload,
        reason=payload.reason,
    )
    db.commit()
    operation = get_operation_or_404(db, operation.id)
    return SyncSubmitResponse(
        message="Conflict resolved and offline sale recorded using current server values.",
        operation=SyncOperationResponse.model_validate(operation),
        sale=sale_response(operation.sale) if operation.sale is not None else None,
    )
