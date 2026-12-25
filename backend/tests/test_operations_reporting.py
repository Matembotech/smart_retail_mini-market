"""Tests for Stages 8–10: finance/expenses, dashboard/reporting, notifications outbox."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.core.time import utc_now
from app.db.session import get_db
from app.main import create_app
from app.modules.finance import service as finance_service
from app.modules.finance.schemas import (
    ExpenseCategoryCreateRequest,
    ExpenseCategoryResponse,
    ExpenseCategoryUpdateRequest,
    ExpenseCreateRequest,
    ExpenseResponse,
)
from app.modules.identity.dependencies import get_auth_context
from app.modules.identity.models import PermissionCode, UserRole
from app.modules.notifications import service as notification_service
from app.modules.notifications.models import (
    NotificationChannel,
    NotificationStatus,
)
from app.modules.notifications.schemas import (
    NotificationListResponse,
    NotificationResponse,
)
from app.modules.reporting import service as reporting_service
from app.modules.reporting.models import ReportDeliveryStatus, ReportStatus
from app.modules.reporting.schemas import (
    AuditLogListResponse,
    DashboardSummaryResponse,
    MonitoringOverviewResponse,
    ReportDetailResponse,
    ReportSummaryResponse,
    validate_period_bounds,
)
from tests.ops_helpers import (
    FakeSession,
    make_auth,
    make_report_summary_dict,
)


def _settings(tmp_path: Path | None = None, **overrides: object) -> Settings:
    base: dict[str, object] = {
        "app_env": "test",
        "debug": False,
        "secret_key": "test-secret-key-for-unit-tests-only-12345",
        "database_url": "postgresql+psycopg://u:p@localhost/db",
    }
    if tmp_path is not None:
        base["report_output_dir"] = str(tmp_path)
    base.update(overrides)
    return Settings(**base)


def _make_category(
    *,
    name: str = "Utilities",
    is_active: bool = True,
):
    now = utc_now()
    return SimpleNamespace(
        id=uuid.uuid4(),
        name=name,
        description=None,
        is_active=is_active,
        created_at=now,
        updated_at=now,
    )


def _make_expense(category=None, *, amount: str = "25000.00"):
    now = utc_now()
    category = category or _make_category()
    return SimpleNamespace(
        id=uuid.uuid4(),
        category_id=category.id,
        category=category,
        recorded_by_id=None,
        recorded_by=None,
        amount=Decimal(amount),
        description="Shop electricity token",
        spent_at=now,
        recorded_by_user_id=uuid.uuid4(),
        created_at=now,
        updated_at=now,
    )


def _make_notification(
    *,
    channel: NotificationChannel = NotificationChannel.EMAIL,
    status: NotificationStatus = NotificationStatus.PENDING,
    attempts: int = 0,
    max_attempts: int = 5,
    recipient_email: str | None = "owner@example.com",
    report_id: uuid.UUID | None = None,
):
    now = utc_now()
    return SimpleNamespace(
        id=uuid.uuid4(),
        channel=channel.value,
        kind="monthly_report",
        recipient_user_id=uuid.uuid4(),
        recipient_email=recipient_email,
        subject="Monthly Report — December 2026",
        body="Report body",
        status=status.value,
        attempts=attempts,
        max_attempts=max_attempts,
        last_error=None,
        delivery_details=None,
        report_id=report_id,
        next_attempt_at=None,
        sent_at=None,
        read_at=None,
        created_at=now,
        updated_at=now,
    )


# --------------------------------------------------------------------------- #
# Finance schemas and service
# --------------------------------------------------------------------------- #
def test_expense_schemas_validate_names_money_and_floats() -> None:
    category = ExpenseCategoryCreateRequest(name="  Utilities  ")
    assert category.name == "Utilities"
    with pytest.raises(ValidationError):
        ExpenseCategoryCreateRequest(name=" ")
    with pytest.raises(ValidationError):
        ExpenseCategoryUpdateRequest(name=" ")

    expense = ExpenseCreateRequest(
        category_id=uuid.uuid4(),
        amount="25000.00",
        description="  Shop electricity token  ",
    )
    assert expense.amount == Decimal("25000.00")
    assert expense.description == "Shop electricity token"
    with pytest.raises(ValidationError):
        ExpenseCreateRequest(category_id=uuid.uuid4(), amount=25000.5, description="Float amount")
    with pytest.raises(ValidationError):
        ExpenseCreateRequest(
            category_id=uuid.uuid4(), amount="12.345", description="Too many decimals"
        )
    with pytest.raises(ValidationError):
        ExpenseCreateRequest(category_id=uuid.uuid4(), amount="0", description="Zero")
    with pytest.raises(ValidationError):
        ExpenseCreateRequest(category_id=uuid.uuid4(), amount="10.00", description="x")


def test_expense_response_includes_category_and_recorder() -> None:
    category = _make_category()
    expense = _make_expense(category)
    expense.recorded_by = SimpleNamespace(full_name="Owner User")
    response = finance_service.expense_response(expense)  # type: ignore[arg-type]
    assert isinstance(response, ExpenseResponse)
    assert response.category_name == "Utilities"
    assert response.recorded_by_name == "Owner User"
    assert response.amount == Decimal("25000.00")


def test_create_category_rejects_duplicate_case_insensitive() -> None:
    db = FakeSession()
    db.scalar_value = uuid.uuid4()
    payload = ExpenseCategoryCreateRequest(name="Utilities")
    with pytest.raises(AppError) as exc:
        finance_service.create_category(
            db,
            actor_id=uuid.uuid4(),
            payload=payload,  # type: ignore[arg-type]
        )
    assert exc.value.code == ErrorCode.CONFLICT


def test_record_expense_rejects_inactive_category() -> None:
    category = _make_category(is_active=False)
    db = FakeSession()
    db.get = lambda _model, _ident: category  # type: ignore[method-assign]
    payload = ExpenseCreateRequest(
        category_id=category.id, amount="25000.00", description="Inactive category"
    )
    with pytest.raises(AppError) as exc:
        finance_service.record_expense(
            db,  # type: ignore[arg-type]
            actor_id=uuid.uuid4(),
            payload=payload,
            settings=_settings(),
        )
    assert exc.value.code == ErrorCode.VALIDATION_ERROR


def test_record_expense_persists_and_audits() -> None:
    category = _make_category()
    expense = _make_expense(category)
    db = FakeSession()
    db.get = lambda _model, _ident: category  # type: ignore[method-assign]
    db.scalar = lambda _stmt: expense  # type: ignore[method-assign]

    payload = ExpenseCreateRequest(
        category_id=category.id,
        amount="25000.00",
        description="Shop electricity token",
        reason="Monthly bill",
    )
    result = finance_service.record_expense(
        db,  # type: ignore[arg-type]
        actor_id=expense.recorded_by_user_id,
        payload=payload,
        settings=_settings(),
    )
    assert result is expense
    assert db.commits == 1
    actions = [entry.action for entry in db.added if hasattr(entry, "action")]
    assert "expense.recorded" in actions
    audit_entry = next(
        entry for entry in db.added if getattr(entry, "action", None) == "expense.recorded"
    )
    assert audit_entry.after_data["amount"] == "25000.00"
    assert audit_entry.after_data["currency"] == "TZS"


def test_finance_router_enforces_owner_category_and_expense_permissions(
    test_settings: Settings,
) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    employee = make_auth(role=UserRole.EMPLOYEE, perms=set())
    app.dependency_overrides[get_auth_context] = lambda: employee
    with TestClient(app) as client:
        denied_category = client.post("/api/v1/expense-categories", json={"name": "Utilities"})
        denied_expense = client.post(
            "/api/v1/expenses",
            json={
                "category_id": str(uuid.uuid4()),
                "amount": "25000.00",
                "description": "Shop electricity token",
            },
        )
    assert denied_category.status_code == 403
    assert denied_expense.status_code == 403

    permitted = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.VIEW_RECORD_EXPENSES})
    app.dependency_overrides[get_auth_context] = lambda: permitted
    category = _make_category()
    expense = _make_expense(category)
    with (
        patch.object(finance_service, "record_expense", return_value=expense) as record_expense,
        patch.object(
            finance_service,
            "expense_response",
            return_value=ExpenseResponse(
                id=expense.id,
                category_id=category.id,
                category_name=category.name,
                amount=expense.amount,
                description=expense.description,
                spent_at=expense.spent_at,
                recorded_by_user_id=expense.recorded_by_user_id,
                recorded_by_name=None,
                created_at=expense.created_at,
                updated_at=expense.updated_at,
            ),
        ),
        TestClient(app) as client,
    ):
        recorded = client.post(
            "/api/v1/expenses",
            json={
                "category_id": str(category.id),
                "amount": "25000.00",
                "description": "Shop electricity token",
            },
        )
    assert recorded.status_code == 201
    assert recorded.json()["amount"] == "25000.00"
    record_expense.assert_called_once()

    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner
    now = utc_now()
    category_payload = ExpenseCategoryResponse(
        id=category.id,
        name=category.name,
        description=None,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    with (
        patch.object(finance_service, "create_category", return_value=category) as create_category,
        TestClient(app) as client,
    ):
        created = client.post("/api/v1/expense-categories", json={"name": "Utilities"})
    assert created.status_code == 201
    assert created.json()["name"] == category_payload.name
    create_category.assert_called_once()


# --------------------------------------------------------------------------- #
# Reporting period helpers and delivery status
# --------------------------------------------------------------------------- #
def test_month_bounds_and_day_bounds_are_utc_half_open() -> None:
    start, end = reporting_service.month_bounds(2026, 12, "Africa/Dar_es_Salaam")
    # EAT is UTC+3, so December begins at 2026-11-30T21:00Z and ends 2026-12-31T21:00Z.
    assert start == datetime(2026, 11, 30, 21, 0, tzinfo=UTC)
    assert end == datetime(2026, 12, 31, 21, 0, tzinfo=UTC)

    leap_start, leap_end = reporting_service.month_bounds(2024, 2, "UTC")
    assert leap_start == datetime(2024, 2, 1, tzinfo=UTC)
    assert leap_end == datetime(2024, 3, 1, tzinfo=UTC)

    day_start, day_end = reporting_service.day_bounds(date(2026, 12, 20), date(2026, 12, 20), "UTC")
    assert day_start == datetime(2026, 12, 20, tzinfo=UTC)
    assert day_end == datetime(2026, 12, 21, tzinfo=UTC)

    with pytest.raises(AppError) as exc:
        reporting_service.day_bounds(date(2026, 12, 21), date(2026, 12, 20), "UTC")
    assert exc.value.code == ErrorCode.VALIDATION_ERROR

    with pytest.raises(ValueError):
        validate_period_bounds(1999, 1)
    with pytest.raises(ValueError):
        validate_period_bounds(2026, 13)


def test_sync_delivery_status_covers_all_states() -> None:
    report = SimpleNamespace(send_email=False, delivery_status="pending", last_delivery_error=None)
    reporting_service._sync_delivery_status(report, [])
    assert report.delivery_status == ReportDeliveryStatus.NOT_REQUESTED.value
    assert "not requested" in report.last_delivery_error.lower()

    report = SimpleNamespace(send_email=True, delivery_status="pending", last_delivery_error=None)
    reporting_service._sync_delivery_status(report, [])
    assert report.delivery_status == ReportDeliveryStatus.NO_EMAIL_ADDRESS.value

    # Email notification for a report that requested email but has no address notification.
    in_app_only = _make_notification(channel=NotificationChannel.IN_APP)
    reporting_service._sync_delivery_status(report, [in_app_only])
    assert report.delivery_status == ReportDeliveryStatus.NO_EMAIL_ADDRESS.value

    sent = _make_notification(status=NotificationStatus.SENT)
    reporting_service._sync_delivery_status(report, [sent])
    assert report.delivery_status == ReportDeliveryStatus.SENT.value
    assert report.last_delivery_error is None

    pending = _make_notification(status=NotificationStatus.PENDING)
    pending.last_error = "SMTP temporarily unavailable"
    reporting_service._sync_delivery_status(report, [pending])
    assert report.delivery_status == ReportDeliveryStatus.PENDING.value
    assert report.last_delivery_error == "SMTP temporarily unavailable"

    failed = _make_notification(status=NotificationStatus.FAILED)
    failed.last_error = "Connection refused"
    reporting_service._sync_delivery_status(report, [failed])
    assert report.delivery_status == ReportDeliveryStatus.FAILED.value
    assert report.last_delivery_error == "Connection refused"


# --------------------------------------------------------------------------- #
# Report lifecycle
# --------------------------------------------------------------------------- #
def test_request_monthly_report_rejects_invalid_period_and_reuses_existing() -> None:
    db = FakeSession()
    with pytest.raises(ValueError):
        reporting_service.request_monthly_report(
            db,  # type: ignore[arg-type]
            actor_id=uuid.uuid4(),
            year=2026,
            month=0,
            reason=None,
            settings=_settings(),
        )

    existing = SimpleNamespace(id=uuid.uuid4(), period_year=2026, period_month=12)
    db.scalar_value = existing
    result = reporting_service.request_monthly_report(
        db,  # type: ignore[arg-type]
        actor_id=uuid.uuid4(),
        year=2026,
        month=12,
        reason=None,
        settings=_settings(),
    )
    assert result is existing
    assert db.commits == 0


def test_request_monthly_report_creates_pending_job_and_audits() -> None:
    db = FakeSession()
    db.scalar_value = None
    actor_id = uuid.uuid4()
    report = reporting_service.request_monthly_report(
        db,  # type: ignore[arg-type]
        actor_id=actor_id,
        year=2026,
        month=12,
        reason="Monthly owner report",
        send_email=False,
        settings=_settings(),
    )
    assert report.period_year == 2026
    assert report.period_month == 12
    assert report.status == ReportStatus.PENDING.value
    assert report.send_email is False
    assert db.commits == 1
    actions = [entry.action for entry in db.added if hasattr(entry, "action")]
    assert "report.monthly_requested" in actions


def test_process_report_generates_file_and_marks_not_requested(tmp_path: Path) -> None:
    report = SimpleNamespace(
        id=uuid.uuid4(),
        period_year=2026,
        period_month=12,
        status=ReportStatus.PENDING.value,
        delivery_status=ReportDeliveryStatus.PENDING.value,
        send_email=False,
        content=None,
        file_reference=None,
        generated_at=None,
        generated_by_user_id=uuid.uuid4(),
        generation_attempts=0,
        last_error=None,
        last_delivery_error=None,
        notifications=[],
    )
    db = FakeSession()
    payload = {
        "report": {"title": "Monthly Report — December 2026"},
        "sales": {"net_sales": "0.00"},
    }

    def _create_notification(_db, target, _settings):
        notification = _make_notification(channel=NotificationChannel.IN_APP)
        target.notifications.append(notification)
        return notification

    with (
        patch.object(
            reporting_service, "generate_report_payload", return_value=payload
        ) as generate,
        patch.object(
            reporting_service, "_create_report_notification", side_effect=_create_notification
        ),
        patch.object(
            notification_service,
            "deliver_report_notifications",
            side_effect=lambda db, **kwargs: list(report.notifications),
        ),
    ):
        result = reporting_service.process_report(
            db,
            report,
            settings=_settings(tmp_path),  # type: ignore[arg-type]
        )
    assert result is report
    generate.assert_called_once()
    assert report.status == ReportStatus.COMPLETED.value
    assert report.generation_attempts == 1
    assert report.content == payload
    assert report.delivery_status == ReportDeliveryStatus.NOT_REQUESTED.value
    assert report.file_reference is not None
    saved = Path(report.file_reference)
    assert saved.is_file()
    assert saved.parent == tmp_path
    assert saved.suffix == ".pdf"
    raw = saved.read_bytes()
    assert raw.startswith(b"%PDF-")
    assert b"%%EOF" in raw[-64:]
    assert db.commits == 1
    actions = [entry.action for entry in db.added if hasattr(entry, "action")]
    assert "report.monthly_generated" in actions


def test_process_report_marks_failed_and_raises_on_generation_error(tmp_path: Path) -> None:
    report = SimpleNamespace(
        id=uuid.uuid4(),
        period_year=2026,
        period_month=12,
        status=ReportStatus.PENDING.value,
        delivery_status=ReportDeliveryStatus.PENDING.value,
        send_email=True,
        content=None,
        file_reference=None,
        generation_attempts=0,
        generated_by_user_id=uuid.uuid4(),
        notifications=[],
    )
    db = FakeSession()
    db.get = lambda _model, _ident: report  # type: ignore[method-assign]
    with (
        patch.object(
            reporting_service,
            "generate_report_payload",
            side_effect=RuntimeError("database unavailable"),
        ),
        pytest.raises(AppError) as exc,
    ):
        reporting_service.process_report(
            db,
            report,
            settings=_settings(tmp_path),  # type: ignore[arg-type]
        )
    assert exc.value.code == ErrorCode.INTERNAL_SERVER_ERROR
    assert report.status == ReportStatus.FAILED.value
    assert "database unavailable" in report.last_error
    assert db.rollbacks == 1
    assert db.commits == 1


def test_retry_report_rearms_failed_notification_delivery() -> None:
    notification = _make_notification(status=NotificationStatus.FAILED, attempts=5, max_attempts=5)
    notification.last_error = "SMTP down"
    report = SimpleNamespace(
        id=uuid.uuid4(),
        period_year=2026,
        period_month=12,
        status=ReportStatus.COMPLETED.value,
        delivery_status=ReportDeliveryStatus.FAILED.value,
        send_email=True,
        generated_by_user_id=uuid.uuid4(),
        last_delivery_error="SMTP down",
        notifications=[notification],
    )
    db = FakeSession()

    def _deliver(_db, *, report_id, settings):
        notification.status = NotificationStatus.SENT.value
        notification.last_error = None
        return [notification]

    with (
        patch.object(reporting_service, "get_report_or_404", return_value=report),
        patch.object(
            notification_service,
            "deliver_report_notifications",
            side_effect=_deliver,
        ) as deliver,
    ):
        result = reporting_service.retry_report(
            db,  # type: ignore[arg-type]
            actor_id=uuid.uuid4(),
            report_id=report.id,
            settings=_settings(),
        )
    assert result is report
    assert notification.max_attempts == 6
    assert report.delivery_status == ReportDeliveryStatus.SENT.value
    assert report.last_delivery_error is None
    deliver.assert_called_once()
    assert db.commits == 1
    actions = [entry.action for entry in db.added if hasattr(entry, "action")]
    assert "report.delivery_retried" in actions


def test_process_pending_reports_skips_failures() -> None:
    first = SimpleNamespace(id=uuid.uuid4())
    second = SimpleNamespace(id=uuid.uuid4())
    db = FakeSession()
    db.scalars_result = [first, second]

    def _process(_db, report, *, settings):
        if report is first:
            raise AppError(ErrorCode.INTERNAL_SERVER_ERROR, "failed", 500)
        return report

    with patch.object(reporting_service, "process_report", side_effect=_process):
        processed = reporting_service.process_pending_reports(
            db,
            settings=_settings(),
            limit=5,  # type: ignore[arg-type]
        )
    assert processed == [second]


# --------------------------------------------------------------------------- #
# Notifications outbox / SMTP
# --------------------------------------------------------------------------- #
def test_deliver_email_in_outbox_mode_succeeds_without_provider() -> None:
    notification = _make_notification()
    db = FakeSession()
    result = notification_service.deliver_notification(
        db,
        notification,
        _settings(email_delivery_mode="outbox"),  # type: ignore[arg-type]
    )
    assert result.status == NotificationStatus.SENT.value
    assert result.attempts == 1
    assert result.delivery_details["mode"] == "outbox"
    assert result.delivery_details["recipient_email"] == "owner@example.com"
    assert result.sent_at is not None
    assert db.flushes == 1

    already_sent = notification_service.deliver_notification(
        db,
        notification,
        _settings(),  # type: ignore[arg-type]
    )
    assert already_sent.attempts == 1


def test_deliver_in_app_notification_marks_dashboard_delivered() -> None:
    notification = _make_notification(channel=NotificationChannel.IN_APP)
    db = FakeSession()
    result = notification_service.deliver_notification(
        db,
        notification,
        _settings(),  # type: ignore[arg-type]
    )
    assert result.status == NotificationStatus.SENT.value
    assert result.delivery_details == {"mode": "in_app", "delivered_to_dashboard": True}


def test_deliver_smtp_failure_schedules_backoff_then_eventually_fails() -> None:
    db = FakeSession()
    notification = _make_notification(attempts=0, max_attempts=2)
    smtp_settings = _settings(
        email_delivery_mode="smtp",
        smtp_host="smtp.example.com",
        smtp_from_email="reports@example.com",
    )
    with patch.object(
        notification_service,
        "_send_smtp_email",
        side_effect=RuntimeError("SMTP connect timeout"),
    ) as send:
        first = notification_service.deliver_notification(
            db,
            notification,
            smtp_settings,  # type: ignore[arg-type]
        )
    assert send.called
    assert first.status == NotificationStatus.PENDING.value
    assert first.attempts == 1
    assert first.next_attempt_at is not None
    assert first.last_error == "SMTP connect timeout"
    assert first.next_attempt_at > utc_now() - timedelta(seconds=1)

    with patch.object(
        notification_service,
        "_send_smtp_email",
        side_effect=RuntimeError("SMTP still down"),
    ):
        second = notification_service.deliver_notification(
            db,
            notification,
            smtp_settings,  # type: ignore[arg-type]
        )
    assert second.status == NotificationStatus.FAILED.value
    assert second.attempts == 2
    assert second.next_attempt_at is None

    # No further attempts once max_attempts reached.
    with patch.object(notification_service, "_send_smtp_email") as send_again:
        third = notification_service.deliver_notification(
            db,
            notification,
            smtp_settings,  # type: ignore[arg-type]
        )
    assert third.status == NotificationStatus.FAILED.value
    send_again.assert_not_called()


def test_deliver_email_without_address_fails() -> None:
    notification = _make_notification(recipient_email=None, max_attempts=1)
    db = FakeSession()
    result = notification_service.deliver_notification(
        db,
        notification,
        _settings(),  # type: ignore[arg-type]
    )
    assert result.status == NotificationStatus.FAILED.value
    assert "no recipient email" in result.last_error.lower()


def test_deliver_smtp_success_builds_message() -> None:
    sent_messages: list[object] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: int) -> None:
            self.host = host
            self.port = port
            self.timeout = timeout
            self.started_tls = False
            self.logged_in: tuple[str, str] | None = None

        def __enter__(self):
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def starttls(self) -> None:
            self.started_tls = True

        def login(self, username: str, password: str) -> None:
            self.logged_in = (username, password)

        def send_message(self, message: object) -> None:
            sent_messages.append(message)

    smtp_settings = _settings(
        email_delivery_mode="smtp",
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_username="reports@example.com",
        smtp_password="supersecret",
        smtp_from_email="reports@example.com",
        smtp_use_tls=True,
    )
    notification = _make_notification()
    with patch.object(notification_service.smtplib, "SMTP", FakeSMTP):
        result = notification_service.deliver_notification(
            FakeSession(),
            notification,
            smtp_settings,  # type: ignore[arg-type]
        )
    assert result.status == NotificationStatus.SENT.value
    assert result.delivery_details["mode"] == "smtp"
    assert len(sent_messages) == 1
    message = sent_messages[0]
    assert message["To"] == "owner@example.com"  # type: ignore[index]
    assert message["From"] == "reports@example.com"  # type: ignore[index]
    assert "December 2026" in message["Subject"]  # type: ignore[index]


def test_process_due_notifications_counts_results() -> None:
    sent = _make_notification()
    failed = _make_notification(channel=NotificationChannel.IN_APP, max_attempts=1)
    pending = _make_notification(max_attempts=2)
    fresh = _make_notification()
    rows = [sent, failed, pending]
    db = FakeSession()
    db.scalars_result = rows

    def _deliver(_db, notification, _settings):
        if notification is sent:
            notification.status = NotificationStatus.SENT.value
        elif notification is failed:
            notification.status = NotificationStatus.FAILED.value
        else:
            notification.status = NotificationStatus.PENDING.value
        return notification

    with patch.object(notification_service, "_deliver", side_effect=_deliver):
        summary = notification_service.process_due_notifications(
            db,
            settings=_settings(),
            limit=10,  # type: ignore[arg-type]
        )
    assert summary == {"processed": 3, "sent": 1, "pending": 1, "failed": 1}
    assert fresh is not pending
    assert db.commits == 1


def test_retry_notification_rearms_failed_and_audits() -> None:
    notification = _make_notification(status=NotificationStatus.FAILED, attempts=5, max_attempts=5)
    db = FakeSession()
    db.scalar_value = notification  # unused; retry uses get_notification_or_404 patched
    with (
        patch.object(notification_service, "get_notification_or_404", return_value=notification),
        patch.object(notification_service, "_deliver", side_effect=lambda _db, item, _s: item),
    ):
        result = notification_service.retry_notification(
            db,  # type: ignore[arg-type]
            actor_id=uuid.uuid4(),
            notification_id=notification.id,
            settings=_settings(),
        )
    assert result is notification
    assert notification.max_attempts == 6
    assert db.commits == 1
    actions = [entry.action for entry in db.added if hasattr(entry, "action")]
    assert "notification.retry_requested" in actions


# --------------------------------------------------------------------------- #
# Reporting / monitoring / notifications API permissions
# --------------------------------------------------------------------------- #
def test_dashboard_and_report_access_permissions(test_settings: Settings) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    no_perms = make_auth(role=UserRole.EMPLOYEE, perms=set())
    app.dependency_overrides[get_auth_context] = lambda: no_perms
    with TestClient(app) as client:
        denied_dashboard = client.get("/api/v1/dashboard/summary")
        denied_reports = client.get("/api/v1/reports/monthly")
        denied_generate = client.post(
            "/api/v1/reports/monthly/generate", json={"year": 2026, "month": 12}
        )
    assert denied_dashboard.status_code == 403
    assert denied_reports.status_code == 403
    assert denied_generate.status_code == 403

    viewer = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.VIEW_DASHBOARD_REPORTS})
    app.dependency_overrides[get_auth_context] = lambda: viewer
    summary = DashboardSummaryResponse.model_validate(
        {
            "period": {
                "start_date": "2026-12-20",
                "end_date": "2026-12-20",
                "start_at": utc_now().isoformat(),
                "end_at": utc_now().isoformat(),
                "timezone": "Africa/Dar_es_Salaam",
                "currency": "TZS",
            },
            "sales": {
                "gross_sales": "0.00",
                "discounts_total": "0.00",
                "refunds_total": "0.00",
                "voided_total": "0.00",
                "net_sales": "0.00",
                "cost_of_goods_sold": "0.00",
                "estimated_gross_margin": "0.00",
                "completed_transactions": 0,
                "voided_transactions": 0,
                "refunded_transactions": 0,
                "draft_transactions": 0,
                "total_transactions": 0,
                "average_transaction_value": "0.00",
                "sales_with_pending_payment": 0,
            },
            "payments_by_method": [],
            "inventory": {
                "product_count": 0,
                "total_base_quantity": "0.0000",
                "total_stock_value": "0.00",
                "low_stock_count": 0,
                "low_stock_products": [],
            },
            "purchases": {"purchase_count": 0, "total_cost": "0.00"},
            "expenses": {"expense_count": 0, "total_amount": "0.00", "by_category": []},
            "employee_activity": [],
            "sync": {"pending": 0, "synced": 0, "conflict": 0, "failed": 0},
            "generated_at": utc_now().isoformat(),
        }
    )
    summary_payload = make_report_summary_dict()
    with (
        patch.object(reporting_service, "dashboard_summary", return_value=summary) as dashboard,
        TestClient(app) as client,
    ):
        response = client.get("/api/v1/dashboard/summary")
    assert response.status_code == 200
    dashboard.assert_called_once()
    assert response.json()["period"]["currency"] == "TZS"

    # Report generation remains owner-only even for report viewers.
    with TestClient(app) as client:
        viewer_generate = client.post(
            "/api/v1/reports/monthly/generate", json={"year": 2026, "month": 12}
        )
    assert viewer_generate.status_code == 403

    # Expense permission also grants dashboard access.
    expense_viewer = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.VIEW_RECORD_EXPENSES})
    app.dependency_overrides[get_auth_context] = lambda: expense_viewer
    with (
        patch.object(reporting_service, "dashboard_summary", return_value=summary),
        TestClient(app) as client,
    ):
        expense_dashboard = client.get("/api/v1/dashboard/summary")
    assert expense_dashboard.status_code == 200

    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner
    report_summary = ReportSummaryResponse.model_validate(summary_payload)
    report_detail = ReportDetailResponse(
        **report_summary.model_dump(), content={"sales": {"net_sales": "0.00"}}
    )
    report_obj = SimpleNamespace(**report_summary.model_dump(), content=report_detail.content)
    report_obj.notifications = []
    with (
        patch.object(
            reporting_service, "request_monthly_report", return_value=report_obj
        ) as request_report,
        patch.object(reporting_service, "report_summary_response", return_value=report_summary),
        TestClient(app) as client,
    ):
        generated = client.post(
            "/api/v1/reports/monthly/generate",
            json={"year": 2026, "month": 12, "reason": "Monthly", "send_email": False},
        )
    assert generated.status_code == 201
    assert generated.json()["period_label"] == "December 2026"
    assert request_report.call_args.kwargs["send_email"] is False


def test_report_download_handles_completed_missing_and_missing_file(
    test_settings: Settings, tmp_path: Path
) -> None:
    app = create_app(test_settings)
    db = FakeSession()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: test_settings
    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner

    report_file = tmp_path / "monthly-report-2026-12.pdf"
    report_file.write_bytes(b"%PDF-1.4\n% Monthly Report\n%%EOF\n")
    summary = make_report_summary_dict()
    completed_data = ReportSummaryResponse.model_validate(summary).model_dump()
    completed_data.update(
        {
            "content": {"report": {"title": "Monthly Report"}},
            "file_reference": str(report_file),
            "notifications": [],
        }
    )
    completed = SimpleNamespace(**completed_data)
    with (
        patch.object(reporting_service, "get_report_or_404", return_value=completed),
        TestClient(app) as client,
    ):
        downloaded = client.get(f"/api/v1/reports/monthly/{completed.id}/download")
    assert downloaded.status_code == 200
    assert downloaded.headers["content-type"].startswith("application/pdf")
    assert ".pdf" in downloaded.headers["content-disposition"]
    assert downloaded.content.startswith(b"%PDF-")

    # Legacy JSON artifacts are converted to PDF from persisted contents on download.
    legacy_file = tmp_path / "monthly-report-2026-11.json"
    legacy_file.write_text('{"report": {"title": "Legacy JSON"}}', encoding="utf-8")
    legacy_data = ReportSummaryResponse.model_validate(summary).model_dump()
    legacy_data.update(
        {
            "content": {
                "report": {
                    "title": "Monthly Report — November 2026",
                    "period": {"year": 2026, "month": 11},
                }
            },
            "file_reference": str(legacy_file),
            "notifications": [],
        }
    )
    legacy = SimpleNamespace(**legacy_data)
    with (
        patch.object(reporting_service, "get_report_or_404", return_value=legacy),
        TestClient(app) as client,
    ):
        migrated = client.get(f"/api/v1/reports/monthly/{legacy.id}/download")
    assert migrated.status_code == 200
    assert migrated.headers["content-type"].startswith("application/pdf")
    assert migrated.content.startswith(b"%PDF-")
    assert legacy.file_reference.endswith(".pdf")
    assert Path(legacy.file_reference).is_file()
    assert db.commits == 1

    pending_data = ReportSummaryResponse.model_validate(summary).model_dump()
    pending_data.update(
        {
            "status": ReportStatus.PENDING.value,
            "content": None,
            "file_reference": None,
            "notifications": [],
        }
    )
    pending = SimpleNamespace(**pending_data)
    with (
        patch.object(reporting_service, "get_report_or_404", return_value=pending),
        TestClient(app) as client,
    ):
        not_ready = client.get(f"/api/v1/reports/monthly/{pending.id}/download")
    assert not_ready.status_code == 409
    assert not_ready.json()["error"]["code"] == ErrorCode.CONFLICT

    missing_data = ReportSummaryResponse.model_validate(summary).model_dump()
    missing_data.update(
        {
            "content": {},
            "file_reference": str(tmp_path / "gone.pdf"),
            "notifications": [],
        }
    )
    missing_file = SimpleNamespace(**missing_data)
    with (
        patch.object(reporting_service, "get_report_or_404", return_value=missing_file),
        TestClient(app) as client,
    ):
        gone = client.get(f"/api/v1/reports/monthly/{missing_file.id}/download")
    assert gone.status_code == 404
    assert gone.json()["error"]["code"] == ErrorCode.NOT_FOUND


def test_monitoring_and_audit_are_owner_only(test_settings: Settings) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    employee = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.VIEW_DASHBOARD_REPORTS})
    app.dependency_overrides[get_auth_context] = lambda: employee
    with TestClient(app) as client:
        assert client.get("/api/v1/monitoring/operations").status_code == 403
        assert client.get("/api/v1/audit-logs").status_code == 403

    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner
    overview = MonitoringOverviewResponse(
        database="ok",
        pending_payments=1,
        failed_payments=2,
        pending_notifications=3,
        failed_notifications=4,
        pending_reports=5,
        failed_reports=6,
        sync_conflicts=7,
        failed_sync_operations=8,
        unresolved_stock_conflicts=7,
        generated_at=utc_now(),
    )
    audit_empty = AuditLogListResponse(items=[], total=0, limit=100, offset=0)
    with (
        patch.object(reporting_service, "monitoring_overview", return_value=overview) as mon,
        patch.object(reporting_service, "list_audit_logs", return_value=audit_empty) as list_logs,
        TestClient(app) as client,
    ):
        monitoring = client.get("/api/v1/monitoring/operations")
        audit = client.get("/api/v1/audit-logs?action=expense.recorded&limit=10")
    assert monitoring.status_code == 200
    assert monitoring.json()["pending_payments"] == 1
    mon.assert_called_once()
    assert audit.status_code == 200
    assert audit.json()["total"] == 0
    assert list_logs.call_args.kwargs["action"] == "expense.recorded"
    assert list_logs.call_args.kwargs["limit"] == 10


def test_monitoring_overview_aggregates_queue_counts() -> None:
    counts = iter([2, 1, 4, 0, 3, 1, 5, 2])

    class FakeMonitoringSession(FakeSession):
        def scalar(self, _stmt: object) -> object:
            return next(counts)

    overview = reporting_service.monitoring_overview(
        FakeMonitoringSession()  # type: ignore[arg-type]
    )
    assert overview.database == "ok"
    assert overview.pending_payments == 2
    assert overview.failed_payments == 1
    assert overview.pending_notifications == 4
    assert overview.failed_notifications == 0
    assert overview.pending_reports == 3
    assert overview.failed_reports == 1
    assert overview.sync_conflicts == 5
    assert overview.failed_sync_operations == 2
    assert overview.unresolved_stock_conflicts == 5


def test_notifications_endpoints_scope_visibility_and_retry_owner_only(
    test_settings: Settings,
) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    employee = make_auth(role=UserRole.EMPLOYEE, perms=set())
    app.dependency_overrides[get_auth_context] = lambda: employee
    own = NotificationResponse.model_validate(
        {
            "id": str(uuid.uuid4()),
            "channel": "in_app",
            "kind": "monthly_report",
            "recipient_user_id": str(employee.user.id),
            "recipient_email": None,
            "subject": "Report ready",
            "body": "Body",
            "status": "sent",
            "attempts": 1,
            "max_attempts": 5,
            "last_error": None,
            "delivery_details": {"mode": "in_app"},
            "report_id": None,
            "next_attempt_at": None,
            "sent_at": utc_now().isoformat(),
            "read_at": None,
            "created_at": utc_now().isoformat(),
            "updated_at": utc_now().isoformat(),
        }
    )
    list_payload = NotificationListResponse(items=[own], total=1, limit=50, offset=0)
    with (
        patch.object(
            notification_service, "list_notifications", return_value=list_payload
        ) as list_notifications,
        TestClient(app) as client,
    ):
        listed = client.get("/api/v1/notifications")
    assert listed.status_code == 200
    assert list_notifications.call_args.kwargs["is_owner"] is False
    assert list_notifications.call_args.kwargs["actor_id"] == employee.user.id

    foreign_data = own.model_dump()
    foreign_data["recipient_user_id"] = uuid.uuid4()
    foreign = SimpleNamespace(**foreign_data)
    with (
        patch.object(notification_service, "get_notification_or_404", return_value=foreign),
        TestClient(app) as client,
    ):
        forbidden = client.get(f"/api/v1/notifications/{own.id}")
        assert forbidden.status_code == 403
        retry_not_owner = client.post(f"/api/v1/notifications/{own.id}/retry")
    assert retry_not_owner.status_code == 403
    assert forbidden.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner
    retried_data = own.model_dump()
    retried_data["status"] = "sent"
    retried = SimpleNamespace(**retried_data)
    with (
        patch.object(notification_service, "get_notification_or_404", return_value=foreign),
        patch.object(
            notification_service, "retry_notification", return_value=retried
        ) as retry_notification,
        TestClient(app) as client,
    ):
        owner_view = client.get(f"/api/v1/notifications/{own.id}")
        owner_retry = client.post(f"/api/v1/notifications/{own.id}/retry")
    assert owner_view.status_code == 200
    assert owner_retry.status_code == 200
    retry_notification.assert_called_once()

    with (
        patch.object(
            notification_service,
            "process_due_notifications",
            return_value={"processed": 2, "sent": 1, "pending": 1, "failed": 0},
        ) as process_due,
        TestClient(app) as client,
    ):
        processed = client.post("/api/v1/notifications/process-due?limit=25")
    assert processed.status_code == 200
    assert processed.json()["message"] == "Due notification deliveries processed."
    assert process_due.call_args.kwargs["limit"] == 25


def test_list_audit_logs_builds_filters_and_serializes() -> None:
    now = utc_now()
    row = SimpleNamespace(
        id=uuid.uuid4(),
        actor_id=uuid.uuid4(),
        action="expense.recorded",
        entity_type="expense",
        entity_id=str(uuid.uuid4()),
        before_data=None,
        after_data={"amount": "25000.00"},
        reason="Monthly bill",
        correlation_id="corr-1",
        created_at=now,
    )
    db = FakeSession()
    scalar_values = iter([1])
    original_scalar = db.scalar

    def _scalar(stmt: object) -> object:
        try:
            return next(scalar_values)
        except StopIteration:
            return original_scalar(stmt)

    db.scalar = _scalar  # type: ignore[method-assign]
    db.scalars_result = [row]
    from app.modules.reporting.schemas import AuditLogListResponse

    result = reporting_service.list_audit_logs(
        db,  # type: ignore[arg-type]
        action="expense.recorded",
        actor_id=row.actor_id,
        entity_type="expense",
        entity_id=row.entity_id,
        start_at=now - timedelta(days=1),
        end_at=now,
        limit=10,
        offset=0,
    )
    assert isinstance(result, AuditLogListResponse)
    assert result.total == 1
    assert result.items[0].action == "expense.recorded"
    assert result.items[0].after_data == {"amount": "25000.00"}
