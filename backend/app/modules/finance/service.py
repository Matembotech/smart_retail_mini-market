"""Finance business logic: expense categories and operating expense records."""

import uuid
from datetime import datetime

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.money import to_decimal_money
from app.core.time import utc_now
from app.modules.audit.service import record_audit_event
from app.modules.finance.models import Expense, ExpenseCategory
from app.modules.finance.schemas import (
    ExpenseCategoryCreateRequest,
    ExpenseCategoryUpdateRequest,
    ExpenseCreateRequest,
    ExpenseListResponse,
    ExpenseResponse,
    ExpenseSummaryResponse,
)


def get_category_or_404(db: Session, category_id: uuid.UUID) -> ExpenseCategory:
    category = db.get(ExpenseCategory, category_id)
    if category is None:
        raise AppError(
            ErrorCode.NOT_FOUND, "Expense category not found.", status.HTTP_404_NOT_FOUND
        )
    return category


def list_categories(db: Session, *, include_inactive: bool = False) -> list[ExpenseCategory]:
    stmt = select(ExpenseCategory).order_by(ExpenseCategory.name.asc())
    if not include_inactive:
        stmt = stmt.where(ExpenseCategory.is_active.is_(True))
    return list(db.scalars(stmt).all())


def create_category(
    db: Session, *, actor_id: uuid.UUID, payload: ExpenseCategoryCreateRequest
) -> ExpenseCategory:
    duplicate = db.scalar(
        select(ExpenseCategory.id).where(func.lower(ExpenseCategory.name) == payload.name.lower())
    )
    if duplicate is not None:
        raise AppError(
            ErrorCode.CONFLICT,
            "An expense category with this name already exists.",
            status.HTTP_409_CONFLICT,
        )
    category = ExpenseCategory(
        name=payload.name,
        description=payload.description,
        is_active=True,
    )
    db.add(category)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            ErrorCode.CONFLICT,
            "An expense category with this name already exists.",
            status.HTTP_409_CONFLICT,
        ) from exc
    record_audit_event(
        db,
        action="expense_category.created",
        entity_type="expense_category",
        entity_id=category.id,
        actor_id=actor_id,
        after_data={"name": category.name},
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
    payload: ExpenseCategoryUpdateRequest,
) -> ExpenseCategory:
    category = get_category_or_404(db, category_id)
    fields = payload.model_fields_set
    before = {"name": category.name, "is_active": category.is_active}
    if "name" in fields and payload.name is not None:
        duplicate = db.scalar(
            select(ExpenseCategory.id).where(
                func.lower(ExpenseCategory.name) == payload.name.lower(),
                ExpenseCategory.id != category.id,
            )
        )
        if duplicate is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                "An expense category with this name already exists.",
                status.HTTP_409_CONFLICT,
            )
        category.name = payload.name
    if "description" in fields:
        category.description = payload.description
    if "is_active" in fields and payload.is_active is not None:
        category.is_active = payload.is_active
    record_audit_event(
        db,
        action="expense_category.updated",
        entity_type="expense_category",
        entity_id=category.id,
        actor_id=actor_id,
        before_data=before,
        after_data={"name": category.name, "is_active": category.is_active},
        reason=payload.reason,
    )
    db.commit()
    db.refresh(category)
    return category


def expense_response(expense: Expense) -> ExpenseResponse:
    category = getattr(expense, "category", None)
    recorded_by = getattr(expense, "recorded_by", None)
    return ExpenseResponse(
        id=expense.id,
        category_id=expense.category_id,
        category_name=getattr(category, "name", None),
        amount=expense.amount,
        description=expense.description,
        spent_at=expense.spent_at,
        recorded_by_user_id=expense.recorded_by_user_id,
        recorded_by_name=getattr(recorded_by, "full_name", None),
        created_at=expense.created_at,
        updated_at=expense.updated_at,
    )


def _expense_query():
    return select(Expense).options(
        selectinload(Expense.category),
        selectinload(Expense.recorded_by),
    )


def get_expense_or_404(db: Session, expense_id: uuid.UUID) -> Expense:
    expense = db.scalar(_expense_query().where(Expense.id == expense_id))
    if expense is None:
        raise AppError(ErrorCode.NOT_FOUND, "Expense not found.", status.HTTP_404_NOT_FOUND)
    return expense


def record_expense(
    db: Session,
    *,
    actor_id: uuid.UUID,
    payload: ExpenseCreateRequest,
    settings: Settings,
) -> Expense:
    category = get_category_or_404(db, payload.category_id)
    if not category.is_active:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Cannot record an expense against an inactive category.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    spent_at = payload.spent_at or utc_now()
    if spent_at.tzinfo is None:
        spent_at = spent_at.replace(tzinfo=utc_now().tzinfo)
    expense = Expense(
        category_id=category.id,
        amount=to_decimal_money(payload.amount),
        description=payload.description,
        spent_at=spent_at,
        recorded_by_user_id=actor_id,
    )
    db.add(expense)
    db.flush()
    record_audit_event(
        db,
        action="expense.recorded",
        entity_type="expense",
        entity_id=expense.id,
        actor_id=actor_id,
        after_data={
            "category_id": str(category.id),
            "category_name": category.name,
            "amount": str(expense.amount),
            "description": expense.description,
            "spent_at": spent_at.isoformat(),
            "currency": settings.default_currency,
        },
        reason=payload.reason,
    )
    db.commit()
    return get_expense_or_404(db, expense.id)


def list_expenses(
    db: Session,
    *,
    category_id: uuid.UUID | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> ExpenseListResponse:
    stmt = select(Expense)
    if category_id is not None:
        stmt = stmt.where(Expense.category_id == category_id)
    if start_at is not None:
        stmt = stmt.where(Expense.spent_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(Expense.spent_at <= end_at)
    if search and search.strip():
        escaped = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(Expense.description.ilike(f"%{escaped}%", escape="\\"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    ids = list(
        db.scalars(
            stmt.with_only_columns(Expense.id)
            .order_by(Expense.spent_at.desc(), Expense.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    if not ids:
        return ExpenseListResponse(items=[], total=int(total), limit=limit, offset=offset)
    rows = list(
        db.scalars(
            _expense_query()
            .where(Expense.id.in_(ids))
            .order_by(Expense.spent_at.desc(), Expense.id.desc())
        ).all()
    )
    return ExpenseListResponse(
        items=[expense_response(row) for row in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


def expense_summary(
    db: Session, *, start_at: datetime | None = None, end_at: datetime | None = None
) -> ExpenseSummaryResponse:
    stmt = select(func.count(Expense.id), func.coalesce(func.sum(Expense.amount), 0))
    if start_at is not None:
        stmt = stmt.where(Expense.spent_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(Expense.spent_at <= end_at)
    row = db.execute(stmt).one()
    return ExpenseSummaryResponse(
        total_amount=to_decimal_money(row[1] or 0),
        expense_count=int(row[0] or 0),
        period_start=start_at,
        period_end=end_at,
    )
