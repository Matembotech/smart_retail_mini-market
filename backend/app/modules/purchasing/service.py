"""Purchasing business logic: suppliers, purchase orders and goods receiving."""

import secrets
import uuid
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
from app.modules.catalogue.models import Product, ProductUnitConversion, Unit
from app.modules.catalogue.service import get_product_or_404
from app.modules.inventory import service as inventory_service
from app.modules.inventory.models import MovementType
from app.modules.purchasing.models import (
    Purchase,
    PurchaseItem,
    PurchaseReceipt,
    PurchaseReceiptItem,
    Supplier,
)
from app.modules.purchasing.schemas import (
    PurchaseCreateRequest,
    PurchaseItemResponse,
    PurchaseListResponse,
    PurchaseReceiptResponse,
    PurchaseReceiveRequest,
    PurchaseResponse,
    PurchaseStatus,
    SupplierCreateRequest,
    SupplierUpdateRequest,
)


def _get_supplier_or_404(db: Session, supplier_id: uuid.UUID) -> Supplier:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise AppError(ErrorCode.NOT_FOUND, "Supplier not found.", status.HTTP_404_NOT_FOUND)
    return supplier


def list_suppliers(db: Session, *, include_inactive: bool = False) -> list[Supplier]:
    stmt = select(Supplier).order_by(Supplier.name.asc())
    if not include_inactive:
        stmt = stmt.where(Supplier.is_active.is_(True))
    return list(db.scalars(stmt).all())


def create_supplier(
    db: Session, *, actor_id: uuid.UUID, payload: SupplierCreateRequest
) -> Supplier:
    duplicate = db.scalar(
        select(Supplier.id).where(func.lower(Supplier.name) == payload.name.lower())
    )
    if duplicate is not None:
        raise AppError(
            ErrorCode.CONFLICT,
            "A supplier with this name already exists.",
            status.HTTP_409_CONFLICT,
        )
    supplier = Supplier(
        name=payload.name,
        contact_name=payload.contact_name,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        notes=payload.notes,
        is_active=True,
    )
    db.add(supplier)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            ErrorCode.CONFLICT,
            "A supplier with this name already exists.",
            status.HTTP_409_CONFLICT,
        ) from exc
    record_audit_event(
        db,
        action="supplier.created",
        entity_type="supplier",
        entity_id=supplier.id,
        actor_id=actor_id,
        after_data={"name": supplier.name, "contact_name": supplier.contact_name},
        reason=payload.reason,
    )
    db.commit()
    db.refresh(supplier)
    return supplier


def update_supplier(
    db: Session,
    *,
    actor_id: uuid.UUID,
    supplier_id: uuid.UUID,
    payload: SupplierUpdateRequest,
) -> Supplier:
    supplier = _get_supplier_or_404(db, supplier_id)
    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        duplicate = db.scalar(
            select(Supplier.id).where(
                func.lower(Supplier.name) == payload.name.lower(),
                Supplier.id != supplier.id,
            )
        )
        if duplicate is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                "A supplier with this name already exists.",
                status.HTTP_409_CONFLICT,
            )
        supplier.name = payload.name
    for attr in ("contact_name", "phone", "email", "address", "notes"):
        if attr in fields:
            setattr(supplier, attr, getattr(payload, attr))
    if "is_active" in fields and payload.is_active is not None:
        supplier.is_active = payload.is_active
    record_audit_event(
        db,
        action="supplier.updated",
        entity_type="supplier",
        entity_id=supplier.id,
        actor_id=actor_id,
        after_data={"name": supplier.name, "is_active": supplier.is_active},
        reason=payload.reason,
    )
    db.commit()
    db.refresh(supplier)
    return supplier


def _generate_purchase_number(db: Session) -> str:
    for _ in range(5):
        candidate = f"PO-{utc_now():%Y%m%d}-{secrets.token_hex(3).upper()}"
        exists = db.scalar(select(Purchase.id).where(Purchase.purchase_number == candidate))
        if exists is None:
            return candidate
    raise AppError(
        ErrorCode.INTERNAL_SERVER_ERROR,
        "Could not allocate a unique purchase number. Please retry.",
        status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def _purchase_query():
    return select(Purchase).options(
        selectinload(Purchase.supplier),
        selectinload(Purchase.items).selectinload(PurchaseItem.product),
        selectinload(Purchase.items).selectinload(PurchaseItem.unit),
        selectinload(Purchase.receipts).selectinload(PurchaseReceipt.items),
    )


def _get_purchase_or_404(db: Session, purchase_id: uuid.UUID) -> Purchase:
    purchase = db.scalar(_purchase_query().where(Purchase.id == purchase_id))
    if purchase is None:
        raise AppError(ErrorCode.NOT_FOUND, "Purchase not found.", status.HTTP_404_NOT_FOUND)
    return purchase


def _resolve_conversion(
    db: Session, *, product: Product, unit_id: uuid.UUID | None
) -> tuple[ProductUnitConversion, Unit]:
    conversion: ProductUnitConversion | None = None
    if unit_id is not None:
        unit = db.get(Unit, unit_id)
        if unit is None:
            raise AppError(ErrorCode.NOT_FOUND, "Unit not found.", status.HTTP_404_NOT_FOUND)
        conversion = next(
            (item for item in product.unit_conversions if item.unit_id == unit_id),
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
            (item for item in product.unit_conversions if item.unit_id == product.base_unit_id),
            None,
        )
        if conversion is None:
            conversion = next(
                (item for item in product.unit_conversions if item.is_default_sale_unit),
                None,
            )
        if conversion is None:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Product has no base unit conversion.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        unit = conversion.unit
        if unit is None:
            unit = db.get(Unit, conversion.unit_id)
    if unit is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unit not found.", status.HTTP_404_NOT_FOUND)
    return conversion, unit


def create_purchase(
    db: Session, *, actor_id: uuid.UUID, payload: PurchaseCreateRequest
) -> Purchase:
    supplier = _get_supplier_or_404(db, payload.supplier_id)
    if not supplier.is_active:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Cannot create a purchase for an inactive supplier.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    items: list[PurchaseItem] = []
    total_cost = Decimal("0.00")
    for line in payload.items:
        product = get_product_or_404(db, line.product_id)
        conversion, unit = _resolve_conversion(db, product=product, unit_id=line.unit_id)
        quantity = to_decimal_quantity(line.quantity)
        unit_cost = to_decimal_money(line.unit_cost)
        total_cost += to_decimal_money(quantity * unit_cost)
        items.append(
            PurchaseItem(
                product_id=product.id,
                unit_id=unit.id,
                quantity=quantity,
                factor_to_base=conversion.factor_to_base,
                unit_cost=unit_cost,
            )
        )

    purchase = Purchase(
        purchase_number=_generate_purchase_number(db),
        supplier_id=supplier.id,
        status=PurchaseStatus.DRAFT.value,
        notes=payload.notes,
        total_cost=to_decimal_money(total_cost),
        created_by_user_id=actor_id,
    )
    purchase.items = items
    db.add(purchase)
    db.flush()
    record_audit_event(
        db,
        action="purchase.created",
        entity_type="purchase",
        entity_id=purchase.id,
        actor_id=actor_id,
        after_data={
            "purchase_number": purchase.purchase_number,
            "supplier_id": str(supplier.id),
            "item_count": len(items),
            "total_cost": str(purchase.total_cost),
        },
        reason=payload.reason,
    )
    db.commit()
    return _get_purchase_or_404(db, purchase.id)


def list_purchases(
    db: Session,
    *,
    status_filter: PurchaseStatus | None = None,
    supplier_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> PurchaseListResponse:
    stmt = select(Purchase)
    if status_filter is not None:
        stmt = stmt.where(Purchase.status == status_filter.value)
    if supplier_id is not None:
        stmt = stmt.where(Purchase.supplier_id == supplier_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    ids = [
        row
        for row in db.scalars(
            stmt.with_only_columns(Purchase.id)
            .order_by(Purchase.created_at.desc(), Purchase.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    ]
    if not ids:
        return PurchaseListResponse(items=[], total=int(total), limit=limit, offset=offset)
    rows = list(
        db.scalars(
            _purchase_query()
            .where(Purchase.id.in_(ids))
            .order_by(Purchase.created_at.desc(), Purchase.id.desc())
        ).all()
    )
    return PurchaseListResponse(
        items=[purchase_response(purchase) for purchase in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


def get_purchase(db: Session, purchase_id: uuid.UUID) -> PurchaseResponse:
    return purchase_response(_get_purchase_or_404(db, purchase_id))


def receive_purchase(
    db: Session,
    *,
    actor_id: uuid.UUID,
    purchase_id: uuid.UUID,
    payload: PurchaseReceiveRequest,
    settings: Settings,
) -> PurchaseResponse:
    purchase = _get_purchase_or_404(db, purchase_id)
    if purchase.status == PurchaseStatus.CANCELLED.value:
        raise AppError(
            ErrorCode.CONFLICT,
            "Cancelled purchases cannot receive goods.",
            status.HTTP_409_CONFLICT,
        )
    if purchase.status == PurchaseStatus.RECEIVED.value:
        raise AppError(
            ErrorCode.CONFLICT,
            "Purchase has already been fully received.",
            status.HTTP_409_CONFLICT,
        )

    item_by_id = {item.id: item for item in purchase.items}
    receipt = PurchaseReceipt(
        purchase_id=purchase.id,
        received_by_user_id=actor_id,
        note=payload.note,
    )
    db.add(receipt)
    db.flush()

    for received in payload.items:
        item = item_by_id.get(received.purchase_item_id)
        if item is None:
            raise AppError(
                ErrorCode.NOT_FOUND,
                "Purchase item not found on this purchase.",
                status.HTTP_404_NOT_FOUND,
            )
        quantity_received = to_decimal_quantity(received.quantity_received)
        remaining = to_decimal_quantity(Decimal(item.quantity) - Decimal(item.received_quantity))
        if quantity_received > remaining:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Received quantity exceeds the remaining quantity on the purchase item.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                details={
                    "purchase_item_id": str(item.id),
                    "remaining": str(remaining),
                    "requested": str(quantity_received),
                },
            )
        base_quantity = to_decimal_quantity(quantity_received * Decimal(item.factor_to_base))
        product = db.get(Product, item.product_id)
        if product is None:
            raise AppError(
                ErrorCode.PRODUCT_NOT_FOUND,
                "Product not found.",
                status.HTTP_404_NOT_FOUND,
            )

        default_level = Decimal(settings.low_stock_default_threshold)
        balance = inventory_service.ensure_balance(
            db, product.id, default_reorder_level=default_level
        )
        old_qty = Decimal(balance.on_hand_base_qty)
        base_unit_cost = Decimal(item.unit_cost) / Decimal(item.factor_to_base)
        inventory_service.apply_stock_movement(
            db,
            product_id=product.id,
            base_quantity_delta=base_quantity,
            movement_type=MovementType.RECEIPT,
            source_type="purchase",
            source_id=purchase.id,
            actor_id=actor_id,
            reason=payload.reason or f"Goods received for {purchase.purchase_number}",
            allow_negative=settings.allow_negative_stock,
            default_reorder_level=default_level,
        )
        new_total_qty = old_qty + base_quantity
        if new_total_qty > 0:
            weighted_cost = (
                (old_qty * Decimal(product.cost_price)) + (base_quantity * base_unit_cost)
            ) / new_total_qty
            product.cost_price = to_decimal_money(weighted_cost)

        item.received_quantity = to_decimal_quantity(
            Decimal(item.received_quantity) + quantity_received
        )
        receipt.items.append(
            PurchaseReceiptItem(
                purchase_item_id=item.id,
                quantity=quantity_received,
                base_quantity=base_quantity,
                unit_cost=Decimal(item.unit_cost),
            )
        )

    fully_received = all(
        Decimal(item.received_quantity) >= Decimal(item.quantity) for item in purchase.items
    )
    purchase.status = (
        PurchaseStatus.RECEIVED.value if fully_received else PurchaseStatus.PARTIALLY_RECEIVED.value
    )
    record_audit_event(
        db,
        action="purchase.received",
        entity_type="purchase",
        entity_id=purchase.id,
        actor_id=actor_id,
        after_data={
            "purchase_number": purchase.purchase_number,
            "status": purchase.status,
            "received_items": len(payload.items),
        },
        reason=payload.reason or payload.note,
    )
    db.commit()
    return purchase_response(_get_purchase_or_404(db, purchase.id))


def cancel_purchase(db: Session, *, actor_id: uuid.UUID, purchase_id: uuid.UUID) -> Purchase:
    purchase = _get_purchase_or_404(db, purchase_id)
    if purchase.status != PurchaseStatus.DRAFT.value:
        raise AppError(
            ErrorCode.CONFLICT,
            "Only draft purchases can be cancelled.",
            status.HTTP_409_CONFLICT,
        )
    purchase.status = PurchaseStatus.CANCELLED.value
    record_audit_event(
        db,
        action="purchase.cancelled",
        entity_type="purchase",
        entity_id=purchase.id,
        actor_id=actor_id,
        after_data={"purchase_number": purchase.purchase_number, "status": purchase.status},
    )
    db.commit()
    return purchase


def purchase_item_response(item: PurchaseItem) -> PurchaseItemResponse:
    product_name = item.product.name if item.product is not None else ""
    unit_symbol = item.unit.symbol if item.unit is not None else ""
    remaining = to_decimal_quantity(Decimal(item.quantity) - Decimal(item.received_quantity))
    line_total = to_decimal_money(Decimal(item.quantity) * Decimal(item.unit_cost))
    return PurchaseItemResponse(
        id=item.id,
        product_id=item.product_id,
        product_name=product_name,
        unit_id=item.unit_id,
        unit_symbol=unit_symbol,
        quantity=item.quantity,
        factor_to_base=item.factor_to_base,
        unit_cost=item.unit_cost,
        received_quantity=item.received_quantity,
        remaining_quantity=remaining,
        line_total=line_total,
    )


def purchase_response(purchase: Purchase) -> PurchaseResponse:
    return PurchaseResponse(
        id=purchase.id,
        purchase_number=purchase.purchase_number,
        supplier_id=purchase.supplier_id,
        supplier_name=purchase.supplier.name if purchase.supplier is not None else "",
        status=PurchaseStatus(purchase.status),
        notes=purchase.notes,
        total_cost=purchase.total_cost,
        created_by_user_id=purchase.created_by_user_id,
        created_at=purchase.created_at,
        updated_at=purchase.updated_at,
        items=[purchase_item_response(item) for item in purchase.items],
        receipts=[PurchaseReceiptResponse.model_validate(receipt) for receipt in purchase.receipts],
    )


__all__ = [
    "cancel_purchase",
    "create_purchase",
    "create_supplier",
    "get_purchase",
    "list_purchases",
    "list_suppliers",
    "purchase_response",
    "receive_purchase",
    "update_supplier",
]
