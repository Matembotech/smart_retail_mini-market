"""Payments routes: payment attempts, provider callbacks and owner reconciliation."""

import uuid

from fastapi import APIRouter, Depends, Header, Request, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    require_any_permission,
    require_owner,
    require_permission,
    verify_reauth_token,
)
from app.modules.identity.models import PermissionCode
from app.modules.payments import service
from app.modules.payments.schemas import (
    PaymentAttemptRequest,
    PaymentAttemptResponse,
    PaymentResponse,
    ProviderCallbackRequest,
    ReconcilePaymentRequest,
)

router = APIRouter()


def _ensure_sale_visible(auth: AuthContext, sale) -> None:
    if (
        auth.is_owner
        or auth.has_permission(PermissionCode.VIEW_DASHBOARD_REPORTS)
        or sale.employee_id == auth.user.id
    ):
        return
    raise AppError(
        ErrorCode.PERMISSION_DENIED,
        "You can only take payments for sales you processed.",
        status.HTTP_403_FORBIDDEN,
    )


@router.post(
    "/sales/{sale_id}/payment-attempts",
    response_model=PaymentAttemptResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Payments"],
    summary="Create a cash or electronic payment attempt for the current sale",
    description=(
        "**Cash** is confirmed by the employee after receiving cash; provide "
        "`amount_tendered` to calculate change. **Electronic** methods (M-Pesa, Mixx by "
        "Yas, Airtel Money, HaloPesa, bank card) stay `pending` until a trusted provider "
        "callback or owner-authorised reconciliation confirms them. When confirmed "
        "allocations cover the amount due, the sale is completed automatically and stock "
        "is deducted atomically."
    ),
    responses={status.HTTP_409_CONFLICT: {"description": "PAYMENT_PENDING / stock conflict"}},
)
def create_payment_attempt_endpoint(
    sale_id: uuid.UUID,
    payload: PaymentAttemptRequest,
    auth: AuthContext = Depends(require_permission(PermissionCode.PROCESS_POS_SALES)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PaymentAttemptResponse:
    from app.modules.pos import service as pos_service

    _ensure_sale_visible(auth, pos_service.get_sale_or_404(db, sale_id))
    return service.create_payment_attempt(
        db,
        actor_id=auth.user.id,
        sale_id=sale_id,
        payload=payload,
        settings=settings,
    )


@router.get(
    "/sales/{sale_id}/payments",
    response_model=list[PaymentResponse],
    tags=["Payments"],
    summary="List payment attempts for a sale",
)
def list_sale_payments_endpoint(
    sale_id: uuid.UUID,
    auth: AuthContext = Depends(
        require_any_permission(
            PermissionCode.PROCESS_POS_SALES,
            PermissionCode.VIEW_DASHBOARD_REPORTS,
        )
    ),
    db: Session = Depends(get_db),
) -> list[PaymentResponse]:
    from app.modules.pos import service as pos_service

    _ensure_sale_visible(auth, pos_service.get_sale_or_404(db, sale_id))
    return [
        PaymentResponse.model_validate(payment)
        for payment in service.list_payments_for_sale(db, sale_id)
    ]


@router.post(
    "/payments/{payment_id}/provider-callback",
    response_model=PaymentResponse,
    tags=["Payments"],
    summary="Trusted payment provider callback (HMAC-SHA256 signed)",
    description=(
        "Provider integration endpoint. Requires header `X-Provider-Signature` containing "
        "the lowercase hex HMAC-SHA256 of the raw request body using the configured "
        "`PAYMENT_CALLBACK_SECRET` (falls back to `SECRET_KEY`). Confirming an electronic "
        "payment completes the sale atomically when the confirmed total covers the amount "
        "due. Callbacks are idempotent."
    ),
    responses={status.HTTP_401_UNAUTHORIZED: {"description": "Invalid provider signature"}},
)
async def provider_callback_endpoint(
    payment_id: uuid.UUID,
    request: Request,
    x_provider_signature: str | None = Header(
        default=None,
        alias="X-Provider-Signature",
        description="Hex HMAC-SHA256 signature of the raw request body.",
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PaymentResponse:
    raw_body = await request.body()
    service.verify_provider_signature(raw_body, x_provider_signature, settings)
    try:
        payload = ProviderCallbackRequest.model_validate_json(raw_body)
    except ValidationError as exc:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Request validation failed.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            details={
                "errors": exc.errors(include_url=False, include_context=False, include_input=False)
            },
        ) from exc
    return service.handle_provider_callback(
        db, payment_id=payment_id, payload=payload, settings=settings
    )


@router.post(
    "/payments/{payment_id}/reconcile",
    response_model=PaymentResponse,
    tags=["Payments"],
    summary="Owner-authorised payment reconciliation (requires re-authentication)",
    description=(
        "Owners may verify an electronic payment against a provider statement and mark it "
        "`confirmed` or `failed`. Requires `X-Reauth-Token`. Audited."
    ),
)
def reconcile_payment_endpoint(
    payment_id: uuid.UUID,
    payload: ReconcilePaymentRequest,
    auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_reauth_token: str | None = Header(default=None, alias="X-Reauth-Token"),
) -> PaymentResponse:
    verify_reauth_token(x_reauth_token, auth=auth, settings=settings)
    return service.reconcile_payment(
        db,
        actor_id=auth.user.id,
        payment_id=payment_id,
        payload=payload,
        settings=settings,
    )
