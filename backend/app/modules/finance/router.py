"""Finance routes: expense categories and operating expense recording."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.finance import service
from app.modules.finance.schemas import (
    ExpenseCategoryCreateRequest,
    ExpenseCategoryResponse,
    ExpenseCategoryUpdateRequest,
    ExpenseCreateRequest,
    ExpenseListResponse,
    ExpenseResponse,
    ExpenseSummaryResponse,
)
from app.modules.identity.dependencies import (
    AuthContext,
    require_any_permission,
    require_owner,
    require_permission,
)
from app.modules.identity.models import PermissionCode

router = APIRouter()

_view_expenses = require_any_permission(
    PermissionCode.VIEW_RECORD_EXPENSES,
    PermissionCode.VIEW_DASHBOARD_REPORTS,
)
_record_expenses = require_permission(PermissionCode.VIEW_RECORD_EXPENSES)


@router.get(
    "/expense-categories",
    response_model=list[ExpenseCategoryResponse],
    tags=["Finance"],
    summary="List expense categories",
)
def list_categories_endpoint(
    include_inactive: bool = Query(default=False),
    _auth: AuthContext = Depends(_view_expenses),
    db: Session = Depends(get_db),
) -> list[ExpenseCategoryResponse]:
    return [
        ExpenseCategoryResponse.model_validate(category)
        for category in service.list_categories(db, include_inactive=include_inactive)
    ]


@router.post(
    "/expense-categories",
    response_model=ExpenseCategoryResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Finance"],
    summary="Create an expense category (owner only)",
)
def create_category_endpoint(
    payload: ExpenseCategoryCreateRequest,
    auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> ExpenseCategoryResponse:
    category = service.create_category(db, actor_id=auth.user.id, payload=payload)
    return ExpenseCategoryResponse.model_validate(category)


@router.patch(
    "/expense-categories/{category_id}",
    response_model=ExpenseCategoryResponse,
    tags=["Finance"],
    summary="Update or deactivate an expense category (owner only)",
)
def update_category_endpoint(
    category_id: uuid.UUID,
    payload: ExpenseCategoryUpdateRequest,
    auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> ExpenseCategoryResponse:
    category = service.update_category(
        db, actor_id=auth.user.id, category_id=category_id, payload=payload
    )
    return ExpenseCategoryResponse.model_validate(category)


@router.get(
    "/expenses",
    response_model=ExpenseListResponse,
    tags=["Finance"],
    summary="List operating expenses with filters",
)
def list_expenses_endpoint(
    category_id: uuid.UUID | None = Query(default=None),
    start_date: datetime | None = Query(default=None, description="ISO-8601 datetime"),
    end_date: datetime | None = Query(default=None, description="ISO-8601 datetime"),
    search: str | None = Query(default=None, max_length=150),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(_view_expenses),
    db: Session = Depends(get_db),
) -> ExpenseListResponse:
    return service.list_expenses(
        db,
        category_id=category_id,
        start_at=start_date,
        end_at=end_date,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/expenses",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Finance"],
    summary="Record an operating expense",
    description=(
        "Records an expense against an active category. Requires the "
        "`view_record_expenses` permission (owners always pass) and is written to the "
        "immutable audit log with actor, timestamp, amount and reason."
    ),
)
def record_expense_endpoint(
    payload: ExpenseCreateRequest,
    auth: AuthContext = Depends(_record_expenses),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExpenseResponse:
    expense = service.record_expense(db, actor_id=auth.user.id, payload=payload, settings=settings)
    return service.expense_response(expense)


@router.get(
    "/expenses/summary",
    response_model=ExpenseSummaryResponse,
    tags=["Finance"],
    summary="Expense totals for a period",
)
def expense_summary_endpoint(
    start_date: datetime | None = Query(default=None, description="ISO-8601 datetime"),
    end_date: datetime | None = Query(default=None, description="ISO-8601 datetime"),
    _auth: AuthContext = Depends(_view_expenses),
    db: Session = Depends(get_db),
) -> ExpenseSummaryResponse:
    return service.expense_summary(db, start_at=start_date, end_at=end_date)


@router.get(
    "/expenses/{expense_id}",
    response_model=ExpenseResponse,
    tags=["Finance"],
    summary="Get a recorded expense",
)
def get_expense_endpoint(
    expense_id: uuid.UUID,
    _auth: AuthContext = Depends(_view_expenses),
    db: Session = Depends(get_db),
) -> ExpenseResponse:
    expense = service.get_expense_or_404(db, expense_id)
    return service.expense_response(expense)
