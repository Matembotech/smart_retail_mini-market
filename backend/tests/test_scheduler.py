"""Tests for the Stage 9 background scheduler: monthly reports and retry processing."""

import asyncio
import threading
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings, get_settings
from app.core.time import utc_now
from app.db.session import get_db
from app.main import create_app
from app.modules.identity.dependencies import get_auth_context
from app.modules.identity.models import UserRole
from app.modules.notifications import service as notification_service
from app.modules.reporting import service as reporting_service
from app.modules.reporting.models import ReportDeliveryStatus, ReportStatus
from app.modules.scheduler import service as scheduler_service
from tests.ops_helpers import FakeSession, make_auth


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "app_env": "test",
        "debug": False,
        "log_level": "WARNING",
        "secret_key": "test-secret-key-for-unit-tests-only-12345",
        "database_url": "postgresql+psycopg://u:p@localhost/db",
        "app_timezone": "Africa/Dar_es_Salaam",
        "scheduler_monthly_report_day": 1,
        "scheduler_monthly_report_hour": 1,
        "scheduler_monthly_report_minute": 0,
    }
    base.update(overrides)
    return Settings(**base)


# --------------------------------------------------------------------------- #
# Schedule calculation and configuration
# --------------------------------------------------------------------------- #
def test_scheduler_settings_validate_bounds() -> None:
    with pytest.raises(ValidationError):
        _settings(scheduler_monthly_report_day=29)
    with pytest.raises(ValidationError):
        _settings(scheduler_poll_interval_seconds=0)
    with pytest.raises(ValidationError):
        _settings(scheduler_monthly_report_hour=24)
    assert _settings(app_env="test").scheduler_active is False
    assert _settings(app_env="development").scheduler_active is True
    assert _settings(scheduler_enabled=False).scheduler_active is False


def test_scheduled_monthly_report_period_uses_shop_timezone_and_rolls_year() -> None:
    settings = _settings()

    # 2026-11-30 21:59 UTC = 2026-12-01 00:59 EAT: one minute before the 01:00 cut-off.
    before_due = datetime(2026, 11, 30, 21, 59, tzinfo=UTC)
    assert scheduler_service.scheduled_monthly_report_period(before_due, settings) is None

    # 2026-11-30 22:00 UTC = 2026-12-01 01:00 EAT: November report is due.
    at_due = datetime(2026, 11, 30, 22, 0, tzinfo=UTC)
    assert scheduler_service.scheduled_monthly_report_period(at_due, settings) == (2026, 11)

    # 2026-12-31 22:30 UTC = 2027-01-01 01:30 EAT: December report is due.
    new_year = datetime(2026, 12, 31, 22, 30, tzinfo=UTC)
    assert scheduler_service.scheduled_monthly_report_period(new_year, settings) == (2026, 12)

    # Catch-up after a later day in the month still targets the previous month.
    catch_up = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    assert scheduler_service.scheduled_monthly_report_period(catch_up, settings) == (2026, 11)


def test_scheduled_monthly_report_period_respects_custom_schedule_and_disable() -> None:
    settings = _settings(
        scheduler_monthly_report_day=5,
        scheduler_monthly_report_hour=9,
        scheduler_monthly_report_minute=30,
    )
    local_tz = scheduler_service._tz("Africa/Dar_es_Salaam")
    too_early = datetime(2026, 12, 5, 9, 29, tzinfo=local_tz).astimezone(UTC)
    assert scheduler_service.scheduled_monthly_report_period(too_early, settings) is None

    due = datetime(2026, 12, 5, 9, 30, tzinfo=local_tz).astimezone(UTC)
    assert scheduler_service.scheduled_monthly_report_period(due, settings) == (2026, 11)

    disabled = _settings(scheduler_monthly_report_enabled=False)
    assert scheduler_service.scheduled_monthly_report_period(due, disabled) is None

    with pytest.raises(ValueError):
        scheduler_service.scheduled_monthly_report_period(datetime(2026, 12, 5, 9, 30), settings)


def test_previous_month_rolls_over_january() -> None:
    assert scheduler_service.previous_month(2027, 1) == (2026, 12)
    assert scheduler_service.previous_month(2026, 12) == (2026, 11)
    assert scheduler_service.previous_month(2026, 2) == (2026, 1)


# --------------------------------------------------------------------------- #
# Idempotent monthly report creation
# --------------------------------------------------------------------------- #
def test_ensure_monthly_report_reuses_existing_report() -> None:
    db = FakeSession()
    existing = SimpleNamespace(id=uuid.uuid4())
    with (
        patch.object(reporting_service, "get_report_by_period", return_value=existing),
        patch.object(reporting_service, "request_monthly_report") as request_report,
    ):
        report, created = scheduler_service.ensure_monthly_report(
            db,  # type: ignore[arg-type]
            year=2026,
            month=11,
            settings=_settings(),
        )
    assert report is existing
    assert created is False
    request_report.assert_not_called()


def test_ensure_monthly_report_creates_system_request_when_missing() -> None:
    db = FakeSession()
    created_report = SimpleNamespace(id=uuid.uuid4())
    with (
        patch.object(reporting_service, "get_report_by_period", return_value=None),
        patch.object(
            reporting_service, "request_monthly_report", return_value=created_report
        ) as request_report,
    ):
        report, created = scheduler_service.ensure_monthly_report(
            db,  # type: ignore[arg-type]
            year=2026,
            month=11,
            settings=_settings(),
        )
    assert report is created_report
    assert created is True
    request_report.assert_called_once()
    kwargs = request_report.call_args.kwargs
    assert kwargs["actor_id"] is None
    assert kwargs["year"] == 2026
    assert kwargs["month"] == 11
    assert kwargs["send_email"] is True
    assert kwargs["reason"] == scheduler_service._SCHEDULED_REPORT_REASON


def test_ensure_monthly_report_handles_concurrent_unique_conflict() -> None:
    db = FakeSession()
    existing = SimpleNamespace(id=uuid.uuid4())
    conflict = IntegrityError("INSERT INTO reports", {}, Exception("duplicate key"))
    with (
        patch.object(reporting_service, "get_report_by_period", side_effect=[None, existing]),
        patch.object(reporting_service, "request_monthly_report", side_effect=conflict),
    ):
        report, created = scheduler_service.ensure_monthly_report(
            db,  # type: ignore[arg-type]
            year=2026,
            month=11,
            settings=_settings(),
        )
    assert report is existing
    assert created is False
    assert db.rollbacks == 1


# --------------------------------------------------------------------------- #
# Scheduler cycle execution
# --------------------------------------------------------------------------- #
def test_run_scheduler_cycle_processes_reports_notifications_and_updates_state() -> None:
    scheduler_service.reset_scheduler_state()
    db = FakeSession()
    settings = _settings()
    now = datetime(2026, 11, 30, 22, 0, tzinfo=UTC)
    report = SimpleNamespace(id=uuid.uuid4())
    pending_report = SimpleNamespace(id=uuid.uuid4())
    with (
        patch.object(
            scheduler_service, "ensure_monthly_report", return_value=(report, True)
        ) as ensure,
        patch.object(
            reporting_service, "process_pending_reports", return_value=[pending_report]
        ) as process_reports,
        patch.object(
            notification_service,
            "process_due_notifications",
            return_value={"processed": 3, "sent": 2, "pending": 1, "failed": 0},
        ) as process_due,
        patch.object(
            reporting_service, "refresh_report_delivery_statuses", return_value=1
        ) as refresh,
    ):
        result = scheduler_service.run_scheduler_cycle(
            settings=settings,
            now=now,
            session_factory=lambda: db,  # type: ignore[arg-type]
            acquire_lock=False,
        )

    assert result.lock_acquired is True
    assert result.skipped_reason is None
    assert result.monthly_report_period == "2026-11"
    assert result.monthly_report_id == report.id
    assert result.monthly_report_created is True
    assert result.reports_processed == 1
    assert result.notifications_processed == 3
    assert result.notifications_sent == 2
    assert result.notifications_pending == 1
    assert result.notifications_failed == 0
    assert result.report_delivery_statuses_updated == 1
    assert result.errors == []
    ensure.assert_called_once_with(db, year=2026, month=11, settings=settings)
    process_reports.assert_called_once_with(
        db, settings=settings, limit=settings.scheduler_report_batch_size
    )
    process_due.assert_called_once_with(
        db, settings=settings, limit=settings.scheduler_notification_batch_size
    )
    refresh.assert_called_once_with(db)
    assert db.closed == 1

    status = scheduler_service.scheduler_status(settings)
    assert status.last_result is not None
    assert status.last_result.monthly_report_period == "2026-11"
    assert status.cycles_executed == 1
    assert status.cycles_failed == 0
    assert status.last_success_at == result.finished_at
    assert status.last_error is None
    assert status.cycle_in_progress is False


def test_run_scheduler_cycle_skips_monthly_request_before_cut_off() -> None:
    scheduler_service.reset_scheduler_state()
    db = FakeSession()
    settings = _settings()
    now = datetime(2026, 11, 30, 21, 0, tzinfo=UTC)  # 00:00 EAT, before 01:00
    with (
        patch.object(scheduler_service, "ensure_monthly_report") as ensure,
        patch.object(reporting_service, "process_pending_reports", return_value=[]),
        patch.object(
            notification_service,
            "process_due_notifications",
            return_value={"processed": 0, "sent": 0, "pending": 0, "failed": 0},
        ),
        patch.object(reporting_service, "refresh_report_delivery_statuses", return_value=0),
    ):
        result = scheduler_service.run_scheduler_cycle(
            settings=settings,
            now=now,
            session_factory=lambda: db,  # type: ignore[arg-type]
            acquire_lock=False,
        )
    assert result.monthly_report_period is None
    assert result.monthly_report_created is False
    assert result.reports_processed == 0
    ensure.assert_not_called()


def test_run_scheduler_cycle_isolates_stage_failures_and_continues() -> None:
    scheduler_service.reset_scheduler_state()
    db = FakeSession()
    settings = _settings()
    now = datetime(2026, 11, 30, 22, 0, tzinfo=UTC)
    with (
        patch.object(
            scheduler_service, "ensure_monthly_report", side_effect=RuntimeError("report boom")
        ),
        patch.object(
            reporting_service, "process_pending_reports", return_value=[]
        ) as process_reports,
        patch.object(
            notification_service,
            "process_due_notifications",
            side_effect=RuntimeError("smtp down"),
        ),
        patch.object(reporting_service, "refresh_report_delivery_statuses", return_value=0),
    ):
        result = scheduler_service.run_scheduler_cycle(
            settings=settings,
            now=now,
            session_factory=lambda: db,  # type: ignore[arg-type]
            acquire_lock=False,
        )

    assert result.lock_acquired is True
    assert result.monthly_report_created is False
    assert process_reports.called
    assert len(result.errors) == 2
    assert result.errors[0].startswith("monthly_report:")
    assert result.errors[1].startswith("notification_processing:")
    assert db.rollbacks >= 2
    assert db.closed == 1
    status = scheduler_service.scheduler_status(settings)
    assert status.cycles_failed == 1
    assert status.last_success_at is None
    assert status.last_error == "; ".join(result.errors)


def test_run_scheduler_cycle_skips_when_cycle_lock_is_held() -> None:
    scheduler_service.reset_scheduler_state()
    settings = _settings()
    now = datetime(2026, 11, 30, 22, 0, tzinfo=UTC)
    with (
        patch.object(
            scheduler_service, "_try_acquire_cycle_lock", return_value=None
        ) as acquire_lock,
        patch.object(scheduler_service, "get_session_factory") as factory,
    ):
        result = scheduler_service.run_scheduler_cycle(
            settings=settings, now=now, acquire_lock=True
        )
    assert result.lock_acquired is False
    assert result.skipped_reason == "cycle_lock_not_acquired"
    assert result.errors == []
    acquire_lock.assert_called_once()
    factory.assert_not_called()
    status = scheduler_service.scheduler_status(settings)
    assert status.cycles_skipped == 1
    assert status.last_skip_reason == "cycle_lock_not_acquired"
    assert status.cycles_executed == 0


def test_run_scheduler_cycle_reports_lock_acquisition_failure() -> None:
    scheduler_service.reset_scheduler_state()
    settings = _settings()
    now = datetime(2026, 11, 30, 22, 0, tzinfo=UTC)
    with patch.object(
        scheduler_service, "_try_acquire_cycle_lock", side_effect=RuntimeError("db unavailable")
    ):
        result = scheduler_service.run_scheduler_cycle(
            settings=settings, now=now, acquire_lock=True
        )
    assert result.lock_acquired is False
    assert result.skipped_reason is None
    assert result.errors == ["advisory_lock: db unavailable"]
    status = scheduler_service.scheduler_status(settings)
    assert status.cycles_failed == 1
    assert "db unavailable" in (status.last_error or "")


def test_run_scheduler_cycle_releases_advisory_lock_on_completion() -> None:
    """The lock connection must always be unlocked and closed after a cycle."""
    scheduler_service.reset_scheduler_state()
    db = FakeSession()
    settings = _settings()
    now = datetime(2026, 11, 30, 22, 0, tzinfo=UTC)
    lock_connection = SimpleNamespace(close=lambda: None)
    with (
        patch.object(scheduler_service, "_try_acquire_cycle_lock", return_value=lock_connection),
        patch.object(scheduler_service, "_release_cycle_lock") as release,
        patch.object(scheduler_service, "ensure_monthly_report", return_value=(None, False)),
        patch.object(reporting_service, "process_pending_reports", return_value=[]),
        patch.object(
            notification_service,
            "process_due_notifications",
            return_value={"processed": 0, "sent": 0, "pending": 0, "failed": 0},
        ),
        patch.object(reporting_service, "refresh_report_delivery_statuses", return_value=0),
    ):
        result = scheduler_service.run_scheduler_cycle(
            settings=settings,
            now=now,
            session_factory=lambda: db,  # type: ignore[arg-type]
            acquire_lock=True,
        )
    assert result.lock_acquired is True
    release.assert_called_once_with(lock_connection)


# --------------------------------------------------------------------------- #
# Report delivery status sync after notification retries
# --------------------------------------------------------------------------- #
def _report_for_delivery_sync(
    *, delivery_status: str = ReportDeliveryStatus.PENDING.value, notification_status: str = "sent"
) -> SimpleNamespace:
    notification = SimpleNamespace(
        channel="email",
        status=notification_status,
        last_error=None if notification_status == "sent" else "SMTP down",
    )
    return SimpleNamespace(
        status=ReportStatus.COMPLETED.value,
        send_email=True,
        delivery_status=delivery_status,
        last_delivery_error="previous error",
        notifications=[notification],
    )


def test_refresh_report_delivery_statuses_marks_report_sent_after_retry_success() -> None:
    report = _report_for_delivery_sync(
        delivery_status=ReportDeliveryStatus.PENDING.value, notification_status="sent"
    )
    db = FakeSession()
    db.scalars_result = [report]
    changed = reporting_service.refresh_report_delivery_statuses(db)  # type: ignore[arg-type]
    assert changed == 1
    assert report.delivery_status == ReportDeliveryStatus.SENT.value
    assert report.last_delivery_error is None
    assert db.commits == 1


def test_refresh_report_delivery_statuses_marks_report_failed_after_exhausted_retries() -> None:
    report = _report_for_delivery_sync(
        delivery_status=ReportDeliveryStatus.PENDING.value, notification_status="failed"
    )
    db = FakeSession()
    db.scalars_result = [report]
    changed = reporting_service.refresh_report_delivery_statuses(db)  # type: ignore[arg-type]
    assert changed == 1
    assert report.delivery_status == ReportDeliveryStatus.FAILED.value
    assert report.last_delivery_error == "SMTP down"
    assert db.commits == 1


def test_refresh_report_delivery_statuses_noop_when_unchanged_or_no_ids() -> None:
    report = _report_for_delivery_sync(
        delivery_status=ReportDeliveryStatus.SENT.value, notification_status="sent"
    )
    report.last_delivery_error = None
    db = FakeSession()
    db.scalars_result = [report]
    changed = reporting_service.refresh_report_delivery_statuses(db)  # type: ignore[arg-type]
    assert changed == 0
    assert db.commits == 0

    filtered = reporting_service.refresh_report_delivery_statuses(db, report_ids=set())
    assert filtered == 0


# --------------------------------------------------------------------------- #
# Scheduler endpoints and application lifecycle
# --------------------------------------------------------------------------- #
def test_scheduler_endpoints_are_owner_only_and_return_cycle_result(
    test_settings: Settings,
) -> None:
    scheduler_service.reset_scheduler_state()
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    employee = make_auth(role=UserRole.EMPLOYEE)
    app.dependency_overrides[get_auth_context] = lambda: employee
    with TestClient(app) as client:
        assert client.get("/api/v1/scheduler/status").status_code == 403
        assert client.post("/api/v1/scheduler/run").status_code == 403

    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner
    now = utc_now()
    result = scheduler_service.SchedulerCycleResult(
        started_at=now,
        finished_at=now,
        lock_acquired=True,
        monthly_report_period="2026-11",
        monthly_report_id=uuid.uuid4(),
        monthly_report_created=True,
        reports_processed=1,
        notifications_processed=2,
        notifications_sent=2,
    )
    with (
        patch.object(scheduler_service, "run_scheduler_cycle", return_value=result) as run_cycle,
        TestClient(app) as client,
    ):
        status_response = client.get("/api/v1/scheduler/status")
        run_response = client.post("/api/v1/scheduler/run")

    assert status_response.status_code == 200
    status_body = status_response.json()
    assert status_body["enabled"] is False  # test environment disables automatic loop
    assert status_body["loop_running"] is False
    assert status_body["timezone"] == "Africa/Dar_es_Salaam"
    assert status_body["monthly_report_day"] == 1
    assert status_body["monthly_report_hour"] == 1

    assert run_response.status_code == 200
    body = run_response.json()
    assert body["lock_acquired"] is True
    assert body["monthly_report_period"] == "2026-11"
    assert body["monthly_report_id"] == str(result.monthly_report_id)
    assert body["monthly_report_created"] is True
    assert body["reports_processed"] == 1
    assert body["notifications_processed"] == 2
    assert body["notifications_sent"] == 2
    run_cycle.assert_called_once_with(settings=test_settings)


def test_lifespan_starts_and_stops_scheduler_loop_when_enabled() -> None:
    scheduler_service.reset_scheduler_state()
    dev_settings = _settings(
        app_env="development",
        debug=True,
        scheduler_run_on_startup=False,
        scheduler_poll_interval_seconds=60,
    )
    started = threading.Event()
    stopped = threading.Event()

    async def _fake_loop(_settings: Settings) -> None:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    app = create_app(dev_settings)
    with (
        patch.object(scheduler_service, "scheduler_loop", side_effect=_fake_loop),
        TestClient(app) as client,
    ):
        assert started.wait(2)
        assert client.get("/health").status_code == 200
    assert stopped.wait(2)


def test_in_process_scheduler_disabled_in_test_environment(test_settings: Settings) -> None:
    scheduler_service.reset_scheduler_state()
    app = create_app(test_settings)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
    assert test_settings.scheduler_active is False
