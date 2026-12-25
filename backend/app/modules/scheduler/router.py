"""Scheduler status and manual cycle trigger routes (owner-only)."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.modules.identity.dependencies import AuthContext, require_owner
from app.modules.scheduler import service
from app.modules.scheduler.schemas import (
    SchedulerCycleResultResponse,
    SchedulerStatusResponse,
)

router = APIRouter()


@router.get(
    "/scheduler/status",
    response_model=SchedulerStatusResponse,
    tags=["Scheduler"],
    summary="Inspect background scheduler configuration and last cycle result (owner only)",
    description=(
        "Shows whether the in-process scheduler loop is active, the monthly report "
        "schedule (shop timezone), last run timestamps, counters and the most recent "
        "cycle outcome. In the test environment the automatic loop is disabled."
    ),
)
def scheduler_status_endpoint(
    _auth: AuthContext = Depends(require_owner),
    settings: Settings = Depends(get_settings),
) -> SchedulerStatusResponse:
    return service.scheduler_status(settings)


@router.post(
    "/scheduler/run",
    response_model=SchedulerCycleResultResponse,
    tags=["Scheduler"],
    summary="Run due scheduled jobs now (owner-only manual trigger)",
    description=(
        "Runs one scheduler cycle immediately: catches up the scheduled monthly report "
        "when due, processes pending report jobs and delivers due notification retries. "
        "Safe to call repeatedly: period uniqueness and PostgreSQL advisory locks prevent "
        "duplicate work."
    ),
)
def scheduler_run_endpoint(
    _auth: AuthContext = Depends(require_owner),
    settings: Settings = Depends(get_settings),
) -> SchedulerCycleResultResponse:
    result = service.run_scheduler_cycle(settings=settings)
    return service.cycle_result_response(result)
