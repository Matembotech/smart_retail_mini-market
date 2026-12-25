"""Payment business logic: attempts, provider confirmation, reconciliation and reversals."""

import hashlib
import hmac
import uuid
from decimal import Decimal

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.money import to_decimal_money
from app.core.time import utc_now
from app.modules.audit.service import record_audit_event
from app.modules.payments.models import Payment, PaymentMethod, PaymentStatus
from app.modules.payments.schemas import (
    PaymentAttemptRequest,
    PaymentAttemptResponse,
    PaymentResponse,
    ProviderCallbackRequest,
    ReconcilePaymentRequest,
)
from app.modules.pos.models import Sale, SaleStatus


def provider_callback_secret(settings: Settings) -> bytes:
    secret = settings.payment_callback_secret or settings.secret_key
    return secret.encode("utf-8")


def sign_provider_payload(raw_body: bytes, settings: Settings) -> str:
    """Compute the HMAC-SHA256 hex signature expected by the provider callback route."""
    return hmac.new(provider_callback_secret(settings), raw_body, hashlib.sha256).hexdigest()


def verify_provider_signature(raw_body: bytes, signature: str | None, settings: Settings) -> None:
    expected = sign_provider_payload(raw_body, settings)
    if not signature or not hmac.compare_digest(expected, signature.strip().lower()):
        raise AppError(
            ErrorCode.UNAUTHORIZED,
            "Invalid payment provider signature.",
            status.HTTP_401_UNAUTHORIZED,
        )


def _payment_query():
    return select(Payment).options(
        selectinload(Payment.sale).selectinload(Sale.items),
        selectinload(Payment.sale).selectinload(Sale.payments),
    )


def get_payment_or_404(db: Session, payment_id: uuid.UUID) -> Payment:
    payment = db.scalar(_payment_query().where(Payment.id == payment_id))
    if payment is None:
        raise AppError(ErrorCode.NOT_FOUND, "Payment not found.", status.HTTP_404_NOT_FOUND)
    return payment


def _get_sale_for_payment(db: Session, sale_id: uuid.UUID) -> Sale:
    from app.modules.pos import service as pos_service

    return pos_service.get_sale_or_404(db, sale_id)


def confirmed_payment_total(payments: list[Payment]) -> Decimal:
    total = sum(
        (
            Decimal(payment.amount)
            for payment in payments
            if payment.status == PaymentStatus.CONFIRMED
        ),
        Decimal("0.00"),
    )
    return to_decimal_money(total)


def _generate_provider_reference(method: PaymentMethod) -> str:
    return f"{method.value.upper()}-{uuid.uuid4().hex[:12].upper()}"


def create_payment_attempt(
    db: Session,
    *,
    actor_id: uuid.UUID,
    sale_id: uuid.UUID,
    payload: PaymentAttemptRequest,
    settings: Settings,
) -> PaymentAttemptResponse:
    sale = _get_sale_for_payment(db, sale_id)
    if sale.status != SaleStatus.DRAFT.value:
        raise AppError(
            ErrorCode.SALE_NOT_EDITABLE,
            "Payments can only be added to an open draft sale.",
            status.HTTP_409_CONFLICT,
        )
    if not sale.items:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Add at least one sale item before taking payment.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    paid = confirmed_payment_total(list(sale.payments))
    due = to_decimal_money(Decimal(sale.grand_total) - paid)
    if due <= 0:
        raise AppError(
            ErrorCode.CONFLICT,
            "This sale is already fully paid.",
            status.HTTP_409_CONFLICT,
        )
    amount = to_decimal_money(payload.amount if payload.amount is not None else due)
    if amount <= 0:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Payment amount must be greater than zero.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if amount > due:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Payment amount exceeds the remaining balance due.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            details={"amount_due": str(due), "requested": str(amount)},
        )

    if payload.method == PaymentMethod.CASH:
        tendered = to_decimal_money(payload.amount_tendered or Decimal("0"))
        if tendered < amount:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Cash tendered must be at least the payment amount.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        payment = Payment(
            sale_id=sale.id,
            method=payload.method.value,
            amount=amount,
            status=PaymentStatus.CONFIRMED.value,
            amount_tendered=tendered,
            change_amount=to_decimal_money(tendered - amount),
            provider_reference=payload.provider_reference,
            created_by_user_id=actor_id,
            confirmed_at=utc_now(),
        )
        action = "payment.cash_confirmed"
    else:
        payment = Payment(
            sale_id=sale.id,
            method=payload.method.value,
            amount=amount,
            status=PaymentStatus.PENDING.value,
            provider_reference=(
                payload.provider_reference or _generate_provider_reference(payload.method)
            ),
            created_by_user_id=actor_id,
        )
        action = "payment.attempt_created"

    db.add(payment)
    sale.payments.append(payment)
    db.flush()

    record_audit_event(
        db,
        action=action,
        entity_type="payment",
        entity_id=payment.id,
        actor_id=actor_id,
        after_data={
            "sale_id": str(sale.id),
            "method": payment.method,
            "amount": str(payment.amount),
            "status": payment.status,
            "provider_reference": payment.provider_reference,
        },
    )

    if payment.status == PaymentStatus.CONFIRMED.value:
        from app.modules.pos import service as pos_service

        pos_service.finalize_sale_if_ready(db, sale, actor_id=actor_id, settings=settings)

    db.commit()
    db.refresh(payment)
    sale_after = _get_sale_for_payment(db, sale.id)
    paid_after = confirmed_payment_total(list(sale_after.payments))
    due_after = to_decimal_money(max(Decimal(sale_after.grand_total) - paid_after, Decimal("0")))
    return PaymentAttemptResponse(
        payment=PaymentResponse.model_validate(payment),
        sale_status=sale_after.status,
        amount_due=due_after,
        amount_paid=paid_after,
        sale_completed=sale_after.status == SaleStatus.COMPLETED.value,
    )


def _apply_payment_status(
    db: Session,
    *,
    payment: Payment,
    new_status: PaymentStatus,
    settings: Settings,
    provider_reference: str | None = None,
    provider_payload: dict | None = None,
    reason: str | None = None,
    reconciliation_note: str | None = None,
    actor_id: uuid.UUID | None = None,
    audit_action: str | None = None,
) -> Payment:
    sale = payment.sale
    if payment.status != PaymentStatus.PENDING.value:
        if payment.status == new_status.value:
            return payment
        raise AppError(
            ErrorCode.CONFLICT,
            f"Payment is already {payment.status} and cannot transition to {new_status.value}.",
            status.HTTP_409_CONFLICT,
        )

    now = utc_now()
    payment.status = new_status.value
    if provider_reference:
        payment.provider_reference = provider_reference
    if provider_payload is not None:
        payment.provider_payload = provider_payload
    if reconciliation_note:
        payment.reconciliation_note = reconciliation_note

    if new_status == PaymentStatus.CONFIRMED:
        payment.confirmed_at = now
    else:
        payment.failed_at = now
        payment.failure_reason = reason or f"Payment {new_status.value}."

    record_audit_event(
        db,
        action=audit_action or f"payment.{new_status.value}",
        entity_type="payment",
        entity_id=payment.id,
        actor_id=actor_id,
        after_data={
            "sale_id": str(payment.sale_id),
            "method": payment.method,
            "amount": str(payment.amount),
            "status": payment.status,
            "provider_reference": payment.provider_reference,
        },
        reason=reason,
    )

    if (
        new_status == PaymentStatus.CONFIRMED
        and sale is not None
        and sale.status == SaleStatus.DRAFT.value
    ):
        from app.modules.pos import service as pos_service

        pos_service.finalize_sale_if_ready(
            db, sale, actor_id=actor_id or sale.employee_id, settings=settings
        )
    return payment


def handle_provider_callback(
    db: Session,
    *,
    payment_id: uuid.UUID,
    payload: ProviderCallbackRequest,
    settings: Settings,
) -> PaymentResponse:
    payment = get_payment_or_404(db, payment_id)
    if payload.amount is not None and to_decimal_money(payload.amount) != to_decimal_money(
        Decimal(payment.amount)
    ):
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Provider callback amount does not match the payment attempt amount.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    status_map = {
        "confirmed": PaymentStatus.CONFIRMED,
        "failed": PaymentStatus.FAILED,
        "expired": PaymentStatus.EXPIRED,
    }
    updated = _apply_payment_status(
        db,
        payment=payment,
        new_status=status_map[payload.status],
        settings=settings,
        provider_reference=payload.provider_reference,
        provider_payload=payload.payload or {"status": payload.status},
        reason=payload.reason,
        audit_action=f"payment.provider_{payload.status}",
    )
    db.commit()
    db.refresh(updated)
    return PaymentResponse.model_validate(updated)


def reconcile_payment(
    db: Session,
    *,
    actor_id: uuid.UUID,
    payment_id: uuid.UUID,
    payload: ReconcilePaymentRequest,
    settings: Settings,
) -> PaymentResponse:
    payment = get_payment_or_404(db, payment_id)
    new_status = PaymentStatus.CONFIRMED if payload.status == "confirmed" else PaymentStatus.FAILED
    updated = _apply_payment_status(
        db,
        payment=payment,
        new_status=new_status,
        settings=settings,
        provider_reference=payload.provider_reference,
        reason=payload.note,
        reconciliation_note=payload.note,
        actor_id=actor_id,
        audit_action="payment.reconciled",
    )
    db.commit()
    db.refresh(updated)
    return PaymentResponse.model_validate(updated)


def list_payments_for_sale(db: Session, sale_id: uuid.UUID) -> list[Payment]:
    _get_sale_for_payment(db, sale_id)
    return list(
        db.scalars(
            select(Payment).where(Payment.sale_id == sale_id).order_by(Payment.created_at.asc())
        ).all()
    )


def reverse_payments_for_sale(
    db: Session, *, sale_id: uuid.UUID, actor_id: uuid.UUID, reason: str
) -> int:
    """Reverse confirmed payments and fail pending ones when a sale is voided/refunded."""
    payments = list(db.scalars(select(Payment).where(Payment.sale_id == sale_id)).all())
    now = utc_now()
    count = 0
    for payment in payments:
        if payment.status == PaymentStatus.CONFIRMED.value:
            payment.status = PaymentStatus.REVERSED.value
            payment.reversed_at = now
            count += 1
        elif payment.status == PaymentStatus.PENDING.value:
            payment.status = PaymentStatus.FAILED.value
            payment.failed_at = now
            payment.failure_reason = reason
    if count:
        record_audit_event(
            db,
            action="payment.reversed_for_sale",
            entity_type="sale",
            entity_id=sale_id,
            actor_id=actor_id,
            after_data={"reversed_payments": count},
            reason=reason,
        )
    return count
