"""Pydantic schemas for scheduler status and manual cycle trigger responses."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class SchedulerCycleResultResponse(BaseModel):
    """Outcome of one scheduler cycle (automatic or manually triggered)."""

    started_at: datetime
    finished_at: datetime
    lock_acquired: bool = False
    skipped_reason: str | None = None
    monthly_report_period: str | None = Field(
        default=None,
        description="Target report period in YYYY-MM when the schedule was due.",
    )
    monthly_report_id: uuid.UUID | None = None
    monthly_report_created: bool = False
    reports_processed: int = 0
    notifications_processed: int = 0
    notifications_sent: int = 0
    notifications_pending: int = 0
    notifications_failed: int = 0
    report_delivery_statuses_updated: int = 0
    errors: list[str] = Field(default_factory=list)


class SchedulerStatusResponse(BaseModel):
    """Configuration and in-process runtime status of the background scheduler."""

    enabled: bool
    loop_running: bool
    cycle_in_progress: bool
    environment: str
    poll_interval_seconds: int
    run_on_startup: bool
    monthly_report_enabled: bool
    monthly_report_day: int
    monthly_report_hour: int
    monthly_report_minute: int
    timezone: str
    loop_started_at: datetime | None = None
    last_run_started_at: datetime | None = None
    last_run_finished_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None
    last_skip_reason: str | None = None
    cycles_executed: int = 0
    cycles_skipped: int = 0
    cycles_failed: int = 0
    last_result: SchedulerCycleResultResponse | None = None
