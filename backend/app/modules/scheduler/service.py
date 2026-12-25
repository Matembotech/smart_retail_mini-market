"""Background scheduler: monthly report automation and notification retry processing.

The scheduler runs as an asyncio task inside the API process (started from FastAPI lifespan).
A PostgreSQL session-level advisory lock ensures only one API worker executes a cycle at a
time, while failed stages are isolated and logged without crashing the loop.
"""

import asyncio
import copy
import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.time import utc_now
from app.db.session import get_engine, get_session_factory
from app.modules.notifications import service as notification_service
from app.modules.reporting import service as reporting_service
from app.modules.reporting.models import Report
from app.modules.scheduler.schemas import (
    SchedulerCycleResultResponse,
    SchedulerStatusResponse,
)

logger = logging.getLogger("app.scheduler")

# Stable 64-bit key for pg_try_advisory_lock ("SRET_SCH" in ASCII).
_CYCLE_LOCK_KEY = 0x535245545F534348
_SCHEDULED_REPORT_REASON = "Automatic scheduled monthly report"


def _tz(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:  # pragma: no cover - fallback when tzdata is missing
        return ZoneInfo("UTC")


@dataclass
class SchedulerCycleResult:
    """Outcome of one scheduler cycle, serialised by the manual trigger endpoint."""

    started_at: datetime
    finished_at: datetime
    lock_acquired: bool = False
    skipped_reason: str | None = None
    monthly_report_period: str | None = None
    monthly_report_id: uuid.UUID | None = None
    monthly_report_created: bool = False
    reports_processed: int = 0
    notifications_processed: int = 0
    notifications_sent: int = 0
    notifications_pending: int = 0
    notifications_failed: int = 0
    report_delivery_statuses_updated: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SchedulerStateSnapshot:
    loop_running: bool = False
    cycle_in_progress: bool = False
    loop_started_at: datetime | None = None
    last_run_started_at: datetime | None = None
    last_run_finished_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None
    last_skip_reason: str | None = None
    cycles_executed: int = 0
    cycles_skipped: int = 0
    cycles_failed: int = 0
    last_result: SchedulerCycleResult | None = None


class _SchedulerState:
    """Thread-safe runtime state for status reporting and observability."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values = SchedulerStateSnapshot()

    def reset(self) -> None:
        with self._lock:
            self._values = SchedulerStateSnapshot()

    def mark_loop_started(self, at: datetime) -> None:
        with self._lock:
            self._values = replace(self._values, loop_running=True, loop_started_at=at)

    def mark_loop_stopped(self) -> None:
        with self._lock:
            self._values = replace(self._values, loop_running=False)

    def begin_cycle(self, started_at: datetime) -> None:
        with self._lock:
            self._values = replace(
                self._values,
                cycle_in_progress=True,
                last_run_started_at=started_at,
            )

    def finish_cycle(self, result: SchedulerCycleResult) -> None:
        snapshot = copy.deepcopy(result)
        with self._lock:
            values = self._values
            executed = values.cycles_executed
            skipped = values.cycles_skipped
            failed = values.cycles_failed
            last_success_at = values.last_success_at
            last_error = values.last_error
            last_skip_reason = values.last_skip_reason
            if result.skipped_reason:
                skipped += 1
                last_skip_reason = result.skipped_reason
            else:
                executed += 1
                last_skip_reason = None
            if result.errors:
                failed += 1
                last_error = "; ".join(result.errors)[:2000]
            elif not result.skipped_reason:
                last_success_at = result.finished_at
                last_error = None
            self._values = replace(
                values,
                cycle_in_progress=False,
                last_run_finished_at=result.finished_at,
                last_success_at=last_success_at,
                last_error=last_error,
                last_skip_reason=last_skip_reason,
                cycles_executed=executed,
                cycles_skipped=skipped,
                cycles_failed=failed,
                last_result=snapshot,
            )

    def record_loop_error(self, error: str) -> None:
        with self._lock:
            values = self._values
            self._values = replace(
                values,
                cycle_in_progress=False,
                last_error=error[:2000],
                cycles_failed=values.cycles_failed + 1,
            )

    def snapshot(self) -> SchedulerStateSnapshot:
        with self._lock:
            return copy.deepcopy(self._values)


_state = _SchedulerState()
_scheduler_task: asyncio.Task[None] | None = None


def previous_month(year: int, month: int) -> tuple[int, int]:
    """Return the (year, month) immediately preceding the supplied calendar month."""
    if month == 1:
        return year - 1, 12
    return year, month - 1


def scheduled_monthly_report_period(now: datetime, settings: Settings) -> tuple[int, int] | None:
    """Return the report period due at ``now``, or None when the schedule is not due yet.

    The schedule fires once per calendar month in the configured shop timezone. If the worker
    was offline at the exact scheduled minute, the next cycle after the scheduled instant
    catches up by generating the previous month's report (idempotently).
    """
    if not settings.scheduler_monthly_report_enabled:
        return None
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware.")
    local_now = now.astimezone(_tz(settings.app_timezone))
    due_at = datetime(
        local_now.year,
        local_now.month,
        settings.scheduler_monthly_report_day,
        settings.scheduler_monthly_report_hour,
        settings.scheduler_monthly_report_minute,
        tzinfo=local_now.tzinfo,
    )
    if local_now < due_at:
        return None
    year, month = previous_month(local_now.year, local_now.month)
    if year < 2000:
        return None
    return year, month


def ensure_monthly_report(
    db: Session,
    *,
    year: int,
    month: int,
    settings: Settings,
) -> tuple[Report | None, bool]:
    """Ensure a report exists for the period; return ``(report, newly_requested)``.

    Idempotent under concurrent workers: the unique ``(period_year, period_month)`` constraint
    is caught and the existing report is returned.
    """
    existing = reporting_service.get_report_by_period(db, year, month)
    if existing is not None:
        return existing, False
    try:
        report = reporting_service.request_monthly_report(
            db,
            actor_id=None,
            year=year,
            month=month,
            reason=_SCHEDULED_REPORT_REASON,
            send_email=True,
            settings=settings,
        )
        return report, True
    except IntegrityError:
        db.rollback()
        existing = reporting_service.get_report_by_period(db, year, month)
        return existing, False


def _try_acquire_cycle_lock() -> Connection | None:
    """Try to acquire the cross-worker PostgreSQL advisory lock for one scheduler cycle."""
    conn = get_engine().connect()
    try:
        acquired = bool(
            conn.execute(
                text("SELECT pg_try_advisory_lock(:key)"), {"key": _CYCLE_LOCK_KEY}
            ).scalar()
        )
        conn.commit()
    except Exception:
        conn.close()
        raise
    if not acquired:
        conn.close()
        return None
    return conn


def _release_cycle_lock(conn: Connection) -> None:
    try:
        conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": _CYCLE_LOCK_KEY})
        conn.commit()
    finally:
        conn.close()


def _execute_due_jobs(
    db: Session,
    result: SchedulerCycleResult,
    *,
    settings: Settings,
    now: datetime,
) -> None:
    period = scheduled_monthly_report_period(now, settings)
    if period is not None:
        year, month = period
        result.monthly_report_period = f"{year:04d}-{month:02d}"
        try:
            report, created = ensure_monthly_report(db, year=year, month=month, settings=settings)
            result.monthly_report_created = created
            result.monthly_report_id = report.id if report is not None else None
        except Exception as exc:  # noqa: BLE001 - isolate stage failures
            db.rollback()
            result.errors.append(f"monthly_report: {exc}"[:500])
            logger.exception("scheduler_monthly_report_stage_failed")

    try:
        processed_reports = reporting_service.process_pending_reports(
            db,
            settings=settings,
            limit=settings.scheduler_report_batch_size,
        )
        result.reports_processed = len(processed_reports)
    except Exception as exc:  # noqa: BLE001 - isolate stage failures
        db.rollback()
        result.errors.append(f"report_processing: {exc}"[:500])
        logger.exception("scheduler_report_processing_stage_failed")

    try:
        summary = notification_service.process_due_notifications(
            db,
            settings=settings,
            limit=settings.scheduler_notification_batch_size,
        )
        result.notifications_processed = int(summary.get("processed", 0))
        result.notifications_sent = int(summary.get("sent", 0))
        result.notifications_pending = int(summary.get("pending", 0))
        result.notifications_failed = int(summary.get("failed", 0))
    except Exception as exc:  # noqa: BLE001 - isolate stage failures
        db.rollback()
        result.errors.append(f"notification_processing: {exc}"[:500])
        logger.exception("scheduler_notification_processing_stage_failed")

    try:
        result.report_delivery_statuses_updated = (
            reporting_service.refresh_report_delivery_statuses(db)
        )
    except Exception as exc:  # noqa: BLE001 - isolate stage failures
        db.rollback()
        result.errors.append(f"report_delivery_sync: {exc}"[:500])
        logger.exception("scheduler_report_delivery_sync_stage_failed")


def _log_cycle_result(result: SchedulerCycleResult) -> None:
    fields = {
        "lock_acquired": result.lock_acquired,
        "skipped_reason": result.skipped_reason,
        "monthly_report_period": result.monthly_report_period,
        "monthly_report_created": result.monthly_report_created,
        "reports_processed": result.reports_processed,
        "notifications_processed": result.notifications_processed,
        "notifications_sent": result.notifications_sent,
        "notifications_pending": result.notifications_pending,
        "notifications_failed": result.notifications_failed,
        "report_delivery_statuses_updated": result.report_delivery_statuses_updated,
        "errors": result.errors,
    }
    if result.errors:
        logger.error("scheduler_cycle_finished_with_errors", extra={"extra_fields": fields})
    elif result.skipped_reason:
        logger.debug("scheduler_cycle_skipped", extra={"extra_fields": fields})
    elif (
        result.monthly_report_created
        or result.reports_processed
        or result.notifications_processed
        or result.report_delivery_statuses_updated
    ):
        logger.info("scheduler_cycle_finished", extra={"extra_fields": fields})
    else:
        logger.debug("scheduler_cycle_idle", extra={"extra_fields": fields})


def run_scheduler_cycle(
    *,
    settings: Settings,
    now: datetime | None = None,
    session_factory: Callable[[], Session] | None = None,
    acquire_lock: bool = True,
) -> SchedulerCycleResult:
    """Execute one scheduler cycle: monthly report catch-up, pending reports, due retries."""
    started_at = now or utc_now()
    if started_at.tzinfo is None or started_at.utcoffset() is None:
        raise ValueError("now must be timezone-aware.")
    result = SchedulerCycleResult(started_at=started_at, finished_at=started_at)
    _state.begin_cycle(started_at)
    lock_conn: Connection | None = None
    try:
        if acquire_lock:
            try:
                lock_conn = _try_acquire_cycle_lock()
            except Exception as exc:  # noqa: BLE001 - DB outages must not kill the loop
                result.errors.append(f"advisory_lock: {exc}"[:500])
                return result
            if lock_conn is None:
                result.skipped_reason = "cycle_lock_not_acquired"
                return result
        result.lock_acquired = True
        factory = session_factory or get_session_factory()
        db = factory()
        try:
            _execute_due_jobs(db, result, settings=settings, now=started_at)
        finally:
            db.close()
        return result
    except Exception as exc:  # noqa: BLE001 - defensive boundary for the background loop
        result.errors.append(f"cycle: {exc}"[:500])
        return result
    finally:
        if lock_conn is not None:
            try:
                _release_cycle_lock(lock_conn)
            except Exception as exc:  # noqa: BLE001 - lock release failure should be visible
                result.errors.append(f"advisory_unlock: {exc}"[:500])
        result.finished_at = utc_now()
        _state.finish_cycle(result)
        _log_cycle_result(result)


def cycle_result_response(result: SchedulerCycleResult) -> SchedulerCycleResultResponse:
    return SchedulerCycleResultResponse(
        started_at=result.started_at,
        finished_at=result.finished_at,
        lock_acquired=result.lock_acquired,
        skipped_reason=result.skipped_reason,
        monthly_report_period=result.monthly_report_period,
        monthly_report_id=result.monthly_report_id,
        monthly_report_created=result.monthly_report_created,
        reports_processed=result.reports_processed,
        notifications_processed=result.notifications_processed,
        notifications_sent=result.notifications_sent,
        notifications_pending=result.notifications_pending,
        notifications_failed=result.notifications_failed,
        report_delivery_statuses_updated=result.report_delivery_statuses_updated,
        errors=list(result.errors),
    )


def scheduler_status(settings: Settings) -> SchedulerStatusResponse:
    snapshot = _state.snapshot()
    last_result = (
        cycle_result_response(snapshot.last_result) if snapshot.last_result is not None else None
    )
    return SchedulerStatusResponse(
        enabled=settings.scheduler_active,
        loop_running=snapshot.loop_running,
        cycle_in_progress=snapshot.cycle_in_progress,
        environment=settings.app_env,
        poll_interval_seconds=settings.scheduler_poll_interval_seconds,
        run_on_startup=settings.scheduler_run_on_startup,
        monthly_report_enabled=settings.scheduler_monthly_report_enabled,
        monthly_report_day=settings.scheduler_monthly_report_day,
        monthly_report_hour=settings.scheduler_monthly_report_hour,
        monthly_report_minute=settings.scheduler_monthly_report_minute,
        timezone=settings.app_timezone,
        loop_started_at=snapshot.loop_started_at,
        last_run_started_at=snapshot.last_run_started_at,
        last_run_finished_at=snapshot.last_run_finished_at,
        last_success_at=snapshot.last_success_at,
        last_error=snapshot.last_error,
        last_skip_reason=snapshot.last_skip_reason,
        cycles_executed=snapshot.cycles_executed,
        cycles_skipped=snapshot.cycles_skipped,
        cycles_failed=snapshot.cycles_failed,
        last_result=last_result,
    )


async def _run_cycle_safely_async(settings: Settings) -> None:
    try:
        await asyncio.to_thread(run_scheduler_cycle, settings=settings)
    except Exception as exc:  # noqa: BLE001 - keep the scheduler loop alive
        logger.exception("scheduler_cycle_crashed")
        _state.record_loop_error(str(exc))


async def scheduler_loop(settings: Settings) -> None:
    """Long-running asyncio loop; cancelled gracefully during application shutdown."""
    _state.mark_loop_started(utc_now())
    logger.info(
        "scheduler_loop_started",
        extra={
            "extra_fields": {
                "poll_interval_seconds": settings.scheduler_poll_interval_seconds,
                "run_on_startup": settings.scheduler_run_on_startup,
                "monthly_report_day": settings.scheduler_monthly_report_day,
                "monthly_report_time": (
                    f"{settings.scheduler_monthly_report_hour:02d}:"
                    f"{settings.scheduler_monthly_report_minute:02d}"
                ),
                "timezone": settings.app_timezone,
            }
        },
    )
    try:
        if settings.scheduler_run_on_startup:
            await _run_cycle_safely_async(settings)
        while True:
            await asyncio.sleep(settings.scheduler_poll_interval_seconds)
            await _run_cycle_safely_async(settings)
    except asyncio.CancelledError:
        raise
    finally:
        _state.mark_loop_stopped()
        logger.info("scheduler_loop_stopped")


def start_background_scheduler(settings: Settings) -> asyncio.Task[None] | None:
    """Start the in-process scheduler task when enabled for the current environment."""
    global _scheduler_task
    if not settings.scheduler_active:
        return None
    if _scheduler_task is not None and not _scheduler_task.done():
        return _scheduler_task
    _scheduler_task = asyncio.create_task(scheduler_loop(settings), name="smart-retail-scheduler")
    return _scheduler_task


async def stop_background_scheduler() -> None:
    """Cancel and await the background scheduler task during application shutdown."""
    global _scheduler_task
    task = _scheduler_task
    _scheduler_task = None
    if task is None:
        return
    if not task.done():
        task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    except Exception:  # pragma: no cover - defensive shutdown guard
        logger.exception("scheduler_task_failed_during_shutdown")


def reset_scheduler_state() -> None:
    """Reset runtime state (used by tests to isolate scheduler status assertions)."""
    _state.reset()
