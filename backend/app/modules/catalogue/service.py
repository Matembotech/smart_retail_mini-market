"""Catalogue business logic: categories, units, products, conversions, barcodes (SDD §8, §9)."""

import uuid
from decimal import Decimal
from typing import Any

from fastapi import status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, ErrorCode
from app.core.money import to_decimal_money
from app.modules.audit.service import record_audit_event
from app.modules.catalogue.barcode import (
    generate_internal_code128_value,
    normalize_barcode_value,
)
from app.modules.catalogue.models import (
    BarcodeType,
    Category,
    Product,
    ProductBarcode,
    ProductUnitConversion,
    Unit,
)
from app.modules.catalogue.schemas import (
    BarcodeAssignRequest,
    BarcodeResolutionResponse,
    BarcodeResponse,
    BarcodeUpdateRequest,
    CategoryCreateRequest,
    CategoryUpdateRequest,
    ProductCreateRequest,
    ProductResponse,
    ProductUpdateRequest,
    UnitConversionCreateRequest,
    UnitConversionResponse,
    UnitConversionUpdateRequest,
    UnitCreateRequest,
    UnitRef,
    UnitUpdateRequest,
)

_BASE_FACTOR = Decimal("1.000000")
_GENERATE_RETRIES = 5


def _normalize_name(value: str) -> str:
    return value.strip()


def get_category_or_404(db: Session, category_id: uuid.UUID) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise AppError(ErrorCode.NOT_FOUND, "Category not found.", status.HTTP_404_NOT_FOUND)
    return category


def get_unit_or_404(db: Session, unit_id: uuid.UUID) -> Unit:
    unit = db.get(Unit, unit_id)
    if unit is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unit not found.", status.HTTP_404_NOT_FOUND)
    return unit


def get_product_or_404(db: Session, product_id: uuid.UUID) -> Product:
    product = db.scalar(
        select(Product)
        .options(
            selectinload(Product.category),
            selectinload(Product.base_unit),
            selectinload(Product.unit_conversions).selectinload(ProductUnitConversion.unit),
            selectinload(Product.barcodes).selectinload(ProductBarcode.unit),
        )
        .where(Product.id == product_id)
    )
    if product is None:
        raise AppError(
            ErrorCode.PRODUCT_NOT_FOUND,
            "Product not found.",
            status.HTTP_404_NOT_FOUND,
        )
    return product


def _conversion_or_404(
    db: Session, *, product_id: uuid.UUID, conversion_id: uuid.UUID
) -> ProductUnitConversion:
    conversion = db.scalar(
        select(ProductUnitConversion)
        .options(selectinload(ProductUnitConversion.unit))
        .where(
            ProductUnitConversion.id == conversion_id,
            ProductUnitConversion.product_id == product_id,
        )
    )
    if conversion is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unit conversion not found.", status.HTTP_404_NOT_FOUND)
    return conversion


def _barcode_or_404(db: Session, *, product_id: uuid.UUID, barcode_id: uuid.UUID) -> ProductBarcode:
    barcode = db.scalar(
        select(ProductBarcode)
        .options(selectinload(ProductBarcode.unit))
        .where(
            ProductBarcode.id == barcode_id,
            ProductBarcode.product_id == product_id,
        )
    )
    if barcode is None:
        raise AppError(ErrorCode.NOT_FOUND, "Barcode not found.", status.HTTP_404_NOT_FOUND)
    return barcode


def _flush_or_conflict(db: Session, message: str) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(ErrorCode.CONFLICT, message, status.HTTP_409_CONFLICT) from exc


# --------------------------------------------------------------------------- #
# Snapshot helpers for audit logs
# --------------------------------------------------------------------------- #
def _category_snapshot(category: Category) -> dict[str, Any]:
    return {
        "name": category.name,
        "description": category.description,
        "is_active": category.is_active,
    }


def _unit_snapshot(unit: Unit) -> dict[str, Any]:
    return {"name": unit.name, "symbol": unit.symbol, "unit_kind": unit.unit_kind}


def _product_snapshot(product: Product) -> dict[str, Any]:
    return {
        "name": product.name,
        "description": product.description,
        "category_id": str(product.category_id),
        "base_unit_id": str(product.base_unit_id),
        "cost_price": str(product.cost_price),
        "base_selling_price": str(product.base_selling_price),
        "is_active": product.is_active,
    }


def _conversion_snapshot(conversion: ProductUnitConversion) -> dict[str, Any]:
    selling_price = getattr(conversion, "selling_price", None)
    return {
        "unit_id": str(conversion.unit_id),
        "factor_to_base": str(conversion.factor_to_base),
        "selling_price": str(selling_price) if selling_price is not None else None,
        "is_default_sale_unit": conversion.is_default_sale_unit,
    }


def _barcode_snapshot(barcode: ProductBarcode) -> dict[str, Any]:
    return {
        "product_id": str(barcode.product_id),
        "barcode_value": barcode.barcode_value,
        "barcode_type": barcode.barcode_type,
        "unit_id": str(barcode.unit_id) if barcode.unit_id is not None else None,
        "is_active": barcode.is_active,
    }


# --------------------------------------------------------------------------- #
# Categories
# --------------------------------------------------------------------------- #
def list_categories(db: Session, *, include_inactive: bool = False) -> list[Category]:
    stmt = select(Category).order_by(Category.name.asc())
    if not include_inactive:
        stmt = stmt.where(Category.is_active.is_(True))
    return list(db.scalars(stmt).all())


def create_category(
    db: Session, *, actor_id: uuid.UUID, payload: CategoryCreateRequest
) -> Category:
    duplicate = db.scalar(
        select(Category.id).where(func.lower(Category.name) == payload.name.lower())
    )
    if duplicate is not None:
        raise AppError(
            ErrorCode.CONFLICT,
            "A category with this name already exists.",
            status.HTTP_409_CONFLICT,
        )

    category = Category(
        name=_normalize_name(payload.name),
        description=payload.description,
        is_active=True,
    )
    db.add(category)
    _flush_or_conflict(db, "A category with this name already exists.")
    record_audit_event(
        db,
        action="category.created",
        entity_type="category",
        entity_id=category.id,
        actor_id=actor_id,
        after_data=_category_snapshot(category),
        reason=payload.reason,
    )
    db.commit()
    db.refresh(category)
    return category


def update_category(
    db: Session,
    *,
    actor_id: uuid.UUID,
    category_id: uuid.UUID,
    payload: CategoryUpdateRequest,
) -> Category:
    category = get_category_or_404(db, category_id)
    before = _category_snapshot(category)
    fields = payload.model_fields_set

    if "name" in fields and payload.name is not None:
        duplicate = db.scalar(
            select(Category.id).where(
                func.lower(Category.name) == payload.name.lower(),
                Category.id != category.id,
            )
        )
        if duplicate is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                "A category with this name already exists.",
                status.HTTP_409_CONFLICT,
            )
        category.name = _normalize_name(payload.name)
    if "description" in fields:
        category.description = payload.description
    if "is_active" in fields and payload.is_active is not None:
        category.is_active = payload.is_active

    record_audit_event(
        db,
        action="category.updated",
        entity_type="category",
        entity_id=category.id,
        actor_id=actor_id,
        before_data=before,
        after_data=_category_snapshot(category),
        reason=payload.reason,
    )
    db.commit()
    db.refresh(category)
    return category


def delete_category(
    db: Session,
    *,
    actor_id: uuid.UUID,
    category_id: uuid.UUID,
    reason: str | None = None,
) -> None:
    """Permanently delete a category if no products reference it."""
    category = get_category_or_404(db, category_id)
    before = _category_snapshot(category)

    try:
        db.delete(category)
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            ErrorCode.CONFLICT,
            "Cannot delete this category because products still belong to it. "
            "Move those products or deactivate the category instead.",
            status.HTTP_409_CONFLICT,
        ) from exc

    record_audit_event(
        db,
        action="category.deleted",
        entity_type="category",
        entity_id=category_id,
        actor_id=actor_id,
        before_data=before,
        reason=reason,
    )
    db.commit()


# --------------------------------------------------------------------------- #
# Units
# --------------------------------------------------------------------------- #
def list_units(db: Session) -> list[Unit]:
    return list(db.scalars(select(Unit).order_by(Unit.name.asc())).all())


def create_unit(db: Session, *, actor_id: uuid.UUID, payload: UnitCreateRequest) -> Unit:
    duplicate = db.scalar(
        select(Unit.id).where(
            (func.lower(Unit.name) == payload.name.lower())
            | (func.lower(Unit.symbol) == payload.symbol.lower())
        )
    )
    if duplicate is not None:
        raise AppError(
            ErrorCode.CONFLICT,
            "A unit with this name or symbol already exists.",
            status.HTTP_409_CONFLICT,
        )

    unit = Unit(
        name=_normalize_name(payload.name),
        symbol=_normalize_name(payload.symbol),
        unit_kind=payload.unit_kind.value,
    )
    db.add(unit)
    _flush_or_conflict(db, "A unit with this name or symbol already exists.")
    record_audit_event(
        db,
        action="unit.created",
        entity_type="unit",
        entity_id=unit.id,
        actor_id=actor_id,
        after_data=_unit_snapshot(unit),
        reason=payload.reason,
    )
    db.commit()
    db.refresh(unit)
    return unit


def update_unit(
    db: Session,
    *,
    actor_id: uuid.UUID,
    unit_id: uuid.UUID,
    payload: UnitUpdateRequest,
) -> Unit:
    unit = get_unit_or_404(db, unit_id)
    before = _unit_snapshot(unit)
    fields = payload.model_fields_set

    if payload.name is not None or payload.symbol is not None:
        duplicate = db.scalar(
            select(Unit.id).where(
                Unit.id != unit.id,
                (
                    (func.lower(Unit.name) == (payload.name or unit.name).lower())
                    | (func.lower(Unit.symbol) == (payload.symbol or unit.symbol).lower())
                ),
            )
        )
        if duplicate is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                "A unit with this name or symbol already exists.",
                status.HTTP_409_CONFLICT,
            )

    if "name" in fields and payload.name is not None:
        unit.name = _normalize_name(payload.name)
    if "symbol" in fields and payload.symbol is not None:
        unit.symbol = _normalize_name(payload.symbol)
    if "unit_kind" in fields and payload.unit_kind is not None:
        unit.unit_kind = payload.unit_kind.value

    record_audit_event(
        db,
        action="unit.updated",
        entity_type="unit",
        entity_id=unit.id,
        actor_id=actor_id,
        before_data=before,
        after_data=_unit_snapshot(unit),
        reason=payload.reason,
    )
    db.commit()
    db.refresh(unit)
    return unit


# --------------------------------------------------------------------------- #
# Products
# --------------------------------------------------------------------------- #
def list_products(
    db: Session,
    *,
    category_id: uuid.UUID | None = None,
    search: str | None = None,
    is_active: bool | None = None,
    include_inactive: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[Product]:
    stmt = select(Product).options(
        selectinload(Product.category),
        selectinload(Product.base_unit),
    )
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))
    elif is_active is not None:
        stmt = stmt.where(Product.is_active.is_(is_active))
    if search is not None and search.strip():
        escaped = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(Product.name.ilike(f"%{escaped}%", escape="\\"))
    stmt = stmt.order_by(Product.name.asc(), Product.id.asc()).limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


def create_product(db: Session, *, actor_id: uuid.UUID, payload: ProductCreateRequest) -> Product:
    category = get_category_or_404(db, payload.category_id)
    if not category.is_active:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Cannot create a product in an inactive category.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    base_unit = get_unit_or_404(db, payload.base_unit_id)

    product = Product(
        name=_normalize_name(payload.name),
        description=payload.description,
        category_id=category.id,
        base_unit_id=base_unit.id,
        cost_price=payload.cost_price,
        base_selling_price=payload.base_selling_price,
        is_active=True,
    )
    db.add(product)
    db.flush()

    base_conversion = ProductUnitConversion(
        product_id=product.id,
        unit_id=base_unit.id,
        factor_to_base=_BASE_FACTOR,
        is_default_sale_unit=True,
    )
    db.add(base_conversion)
    _flush_or_conflict(db, "Product could not be created due to a data conflict.")

    record_audit_event(
        db,
        action="product.created",
        entity_type="product",
        entity_id=product.id,
        actor_id=actor_id,
        after_data={
            **_product_snapshot(product),
            "unit_conversions": [_conversion_snapshot(base_conversion)],
        },
        reason=payload.reason,
    )
    db.commit()
    return get_product_or_404(db, product.id)


def update_product(
    db: Session,
    *,
    actor_id: uuid.UUID,
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
) -> Product:
    product = get_product_or_404(db, product_id)
    before = _product_snapshot(product)
    fields = payload.model_fields_set

    if "category_id" in fields and payload.category_id is not None:
        category = get_category_or_404(db, payload.category_id)
        if not category.is_active:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Cannot assign a product to an inactive category.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        product.category_id = category.id
    if "name" in fields and payload.name is not None:
        product.name = _normalize_name(payload.name)
    if "description" in fields:
        product.description = payload.description
    if "cost_price" in fields and payload.cost_price is not None:
        product.cost_price = payload.cost_price
    if "base_selling_price" in fields and payload.base_selling_price is not None:
        product.base_selling_price = payload.base_selling_price
    if "is_active" in fields and payload.is_active is not None:
        product.is_active = payload.is_active

    action = "product.updated" if product.is_active else "product.deactivated"

    record_audit_event(
        db,
        action=action,
        entity_type="product",
        entity_id=product.id,
        actor_id=actor_id,
        before_data=before,
        after_data=_product_snapshot(product),
        reason=payload.reason,
    )
    db.commit()
    return get_product_or_404(db, product.id)


def delete_product(
    db: Session,
    *,
    actor_id: uuid.UUID,
    product_id: uuid.UUID,
    reason: str | None = None,
) -> str | None:
    """Permanently delete a product if it has no sales/purchase/inventory history.

    Returns the product's previous Cloudinary `image_public_id` (if any) so the
    caller can remove the remote asset after the database commit succeeds.
    """
    product = get_product_or_404(db, product_id)
    before = _product_snapshot(product)
    image_public_id = product.image_public_id

    try:
        db.delete(product)
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            ErrorCode.CONFLICT,
            "Cannot delete this product because it is referenced by existing "
            "sales, purchases, or inventory records. Deactivate it instead.",
            status.HTTP_409_CONFLICT,
        ) from exc

    record_audit_event(
        db,
        action="product.deleted",
        entity_type="product",
        entity_id=product_id,
        actor_id=actor_id,
        before_data=before,
        reason=reason,
    )
    db.commit()
    return image_public_id


# --------------------------------------------------------------------------- #
# Product unit conversions
# --------------------------------------------------------------------------- #
def list_unit_conversions(db: Session, *, product_id: uuid.UUID) -> list[ProductUnitConversion]:
    product = get_product_or_404(db, product_id)
    return list(product.unit_conversions)


def create_unit_conversion(
    db: Session,
    *,
    actor_id: uuid.UUID,
    product_id: uuid.UUID,
    payload: UnitConversionCreateRequest,
) -> ProductUnitConversion:
    product = get_product_or_404(db, product_id)
    unit = get_unit_or_404(db, payload.unit_id)

    if unit.id == product.base_unit_id:
        raise AppError(
            ErrorCode.CONFLICT,
            "The base unit conversion already exists for this product.",
            status.HTTP_409_CONFLICT,
        )

    existing = db.scalar(
        select(ProductUnitConversion.id).where(
            ProductUnitConversion.product_id == product.id,
            ProductUnitConversion.unit_id == unit.id,
        )
    )
    if existing is not None:
        raise AppError(
            ErrorCode.CONFLICT,
            "A conversion for this unit already exists on the product.",
            status.HTTP_409_CONFLICT,
        )

    if payload.is_default_sale_unit:
        db.execute(
            update(ProductUnitConversion)
            .where(ProductUnitConversion.product_id == product.id)
            .values(is_default_sale_unit=False)
        )

    conversion = ProductUnitConversion(
        product_id=product.id,
        unit_id=unit.id,
        factor_to_base=payload.factor_to_base,
        selling_price=payload.selling_price,
        is_default_sale_unit=payload.is_default_sale_unit,
    )
    db.add(conversion)
    _flush_or_conflict(db, "Unit conversion could not be created due to a data conflict.")

    record_audit_event(
        db,
        action="product.unit_conversion_created",
        entity_type="product",
        entity_id=product.id,
        actor_id=actor_id,
        after_data=_conversion_snapshot(conversion),
        reason=payload.reason,
    )
    db.commit()
    return _conversion_or_404(db, product_id=product.id, conversion_id=conversion.id)


def update_unit_conversion(
    db: Session,
    *,
    actor_id: uuid.UUID,
    product_id: uuid.UUID,
    conversion_id: uuid.UUID,
    payload: UnitConversionUpdateRequest,
) -> ProductUnitConversion:
    product = get_product_or_404(db, product_id)
    conversion = _conversion_or_404(db, product_id=product.id, conversion_id=conversion_id)
    before = _conversion_snapshot(conversion)
    fields = payload.model_fields_set

    if "factor_to_base" in fields and payload.factor_to_base is not None:
        if conversion.unit_id == product.base_unit_id and payload.factor_to_base != _BASE_FACTOR:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "The base unit conversion factor is fixed at 1.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        conversion.factor_to_base = payload.factor_to_base

    if "selling_price" in fields:
        conversion.selling_price = payload.selling_price

    if "is_default_sale_unit" in fields and payload.is_default_sale_unit is not None:
        if not payload.is_default_sale_unit and conversion.is_default_sale_unit:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "At least one conversion must remain the default sale unit.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        if payload.is_default_sale_unit and not conversion.is_default_sale_unit:
            db.execute(
                update(ProductUnitConversion)
                .where(
                    ProductUnitConversion.product_id == product.id,
                    ProductUnitConversion.id != conversion.id,
                )
                .values(is_default_sale_unit=False)
            )
            conversion.is_default_sale_unit = True

    record_audit_event(
        db,
        action="product.unit_conversion_updated",
        entity_type="product",
        entity_id=product.id,
        actor_id=actor_id,
        before_data=before,
        after_data=_conversion_snapshot(conversion),
        reason=payload.reason,
    )
    db.commit()
    return _conversion_or_404(db, product_id=product.id, conversion_id=conversion.id)


# --------------------------------------------------------------------------- #
# Product barcodes
# --------------------------------------------------------------------------- #
def _generate_unique_barcode(db: Session) -> str:
    for _ in range(_GENERATE_RETRIES):
        candidate = generate_internal_code128_value()
        exists = db.scalar(
            select(ProductBarcode.id).where(ProductBarcode.barcode_value == candidate)
        )
        if exists is None:
            return candidate
    raise AppError(
        ErrorCode.INTERNAL_SERVER_ERROR,
        "Could not generate a unique internal barcode. Please retry.",
        status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def _ensure_unit_conversion(db: Session, *, product_id: uuid.UUID, unit_id: uuid.UUID) -> None:
    conversion_id = db.scalar(
        select(ProductUnitConversion.id).where(
            ProductUnitConversion.product_id == product_id,
            ProductUnitConversion.unit_id == unit_id,
        )
    )
    if conversion_id is None:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "No unit conversion is configured for this product and unit.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )


def assign_barcode(
    db: Session,
    *,
    actor_id: uuid.UUID,
    product_id: uuid.UUID,
    payload: BarcodeAssignRequest,
) -> ProductBarcode:
    product = get_product_or_404(db, product_id)

    if payload.unit_id is not None:
        unit = get_unit_or_404(db, payload.unit_id)
        _ensure_unit_conversion(db, product_id=product.id, unit_id=unit.id)

    generated = payload.barcode_value is None
    if generated:
        if payload.barcode_type != BarcodeType.INTERNAL_CODE128:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Generated barcodes must use the internal_code128 barcode type.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        barcode_value = _generate_unique_barcode(db)
        barcode_type = BarcodeType.INTERNAL_CODE128
    else:
        try:
            barcode_value = normalize_barcode_value(payload.barcode_value or "")
        except ValueError as exc:
            raise AppError(
                ErrorCode.VALIDATION_ERROR, str(exc), status.HTTP_422_UNPROCESSABLE_CONTENT
            ) from exc
        existing = db.scalar(
            select(ProductBarcode.id).where(ProductBarcode.barcode_value == barcode_value)
        )
        if existing is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                "This barcode value is already assigned.",
                status.HTTP_409_CONFLICT,
            )
        barcode_type = payload.barcode_type

    barcode = ProductBarcode(
        product_id=product.id,
        barcode_value=barcode_value,
        barcode_type=barcode_type.value,
        unit_id=payload.unit_id,
        is_active=True,
    )
    db.add(barcode)
    _flush_or_conflict(db, "This barcode value is already assigned.")

    record_audit_event(
        db,
        action="product.barcode_generated" if generated else "product.barcode_assigned",
        entity_type="product",
        entity_id=product.id,
        actor_id=actor_id,
        after_data=_barcode_snapshot(barcode),
        reason=payload.reason,
    )
    db.commit()
    return _barcode_or_404(db, product_id=product.id, barcode_id=barcode.id)


def update_barcode(
    db: Session,
    *,
    actor_id: uuid.UUID,
    product_id: uuid.UUID,
    barcode_id: uuid.UUID,
    payload: BarcodeUpdateRequest,
) -> ProductBarcode:
    product = get_product_or_404(db, product_id)
    barcode = _barcode_or_404(db, product_id=product.id, barcode_id=barcode_id)
    before = _barcode_snapshot(barcode)

    if "is_active" in payload.model_fields_set and payload.is_active is not None:
        barcode.is_active = payload.is_active

    action = "product.barcode_deactivated" if not barcode.is_active else "product.barcode_updated"
    record_audit_event(
        db,
        action=action,
        entity_type="product",
        entity_id=product.id,
        actor_id=actor_id,
        before_data=before,
        after_data=_barcode_snapshot(barcode),
        reason=payload.reason,
    )
    db.commit()
    return _barcode_or_404(db, product_id=product.id, barcode_id=barcode.id)


def resolve_barcode(db: Session, *, barcode_value: str) -> BarcodeResolutionResponse:
    normalized = barcode_value.strip()
    barcode = db.scalar(
        select(ProductBarcode)
        .options(
            selectinload(ProductBarcode.unit),
            selectinload(ProductBarcode.product).selectinload(Product.category),
            selectinload(ProductBarcode.product).selectinload(Product.base_unit),
            selectinload(ProductBarcode.product)
            .selectinload(Product.unit_conversions)
            .selectinload(ProductUnitConversion.unit),
        )
        .where(ProductBarcode.barcode_value == normalized)
    )
    if barcode is None:
        raise AppError(ErrorCode.NOT_FOUND, "Barcode not found.", status.HTTP_404_NOT_FOUND)
    if not barcode.is_active:
        raise AppError(
            ErrorCode.BARCODE_INACTIVE,
            "Barcode label is inactive.",
            status.HTTP_409_CONFLICT,
        )

    product = barcode.product
    if not product.is_active:
        raise AppError(
            ErrorCode.PRODUCT_INACTIVE,
            "Product is inactive and cannot be sold.",
            status.HTTP_409_CONFLICT,
        )

    conversion: ProductUnitConversion | None = None
    if barcode.unit_id is not None:
        conversion = next(
            (c for c in product.unit_conversions if c.unit_id == barcode.unit_id),
            None,
        )
    else:
        conversion = next(
            (c for c in product.unit_conversions if c.is_default_sale_unit),
            None,
        )
    if conversion is None:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "The barcode unit has no conversion configured for this product.",
            status.HTTP_409_CONFLICT,
        )

    return BarcodeResolutionResponse(
        barcode_id=barcode.id,
        barcode_value=barcode.barcode_value,
        barcode_type=BarcodeType(barcode.barcode_type),
        product=ProductResponse.model_validate(product),
        unit=UnitRef.model_validate(conversion.unit),
        factor_to_base=conversion.factor_to_base,
        is_default_sale_unit=conversion.is_default_sale_unit,
    )


def list_barcodes(db: Session, *, product_id: uuid.UUID) -> list[ProductBarcode]:
    product = get_product_or_404(db, product_id)
    return list(product.barcodes)


def barcode_response(barcode: ProductBarcode) -> BarcodeResponse:
    return BarcodeResponse.model_validate(barcode)


def conversion_response(conversion: ProductUnitConversion) -> UnitConversionResponse:
    return UnitConversionResponse.model_validate(conversion)


def resolve_sale_price(product: Product, conversion: ProductUnitConversion) -> Decimal:
    """Return the explicit selling price for a transaction unit (SDD §9.3).

    An explicit per-unit price override wins; otherwise base-unit conversions use the
    product base selling price and pack units are multiplied by the conversion factor.
    """
    if conversion.selling_price is not None:
        return to_decimal_money(conversion.selling_price)
    if conversion.unit_id == product.base_unit_id or conversion.factor_to_base == Decimal(
        "1.000000"
    ):
        return to_decimal_money(product.base_selling_price)
    return to_decimal_money(Decimal(product.base_selling_price) * conversion.factor_to_base)
