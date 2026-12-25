"""Health check endpoints for container orchestration and monitoring (SDD §14.4, §21 Stage 1)."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.time import utc_now
from app.db.session import check_database_connection

router = APIRouter(tags=["Health"])


class LivenessResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


class ReadinessCheckDetail(BaseModel):
    status: Literal["ok", "error"]
    detail: str | None = None


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, ReadinessCheckDetail]
    timestamp: datetime


@router.get("/health", response_model=LivenessResponse, summary="Liveness probe")
def liveness() -> LivenessResponse:
    """Confirms the API process is alive and serving requests."""
    settings = get_settings()
    return LivenessResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=utc_now(),
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe (PostgreSQL)",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
def readiness(response: Response) -> ReadinessResponse:
    """Confirms required backing services (PostgreSQL) are reachable."""
    db_ok, db_error = check_database_connection()
    checks = {
        "database": ReadinessCheckDetail(
            status="ok" if db_ok else "error",
            detail=db_error,
        )
    }
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="not_ready",
            checks=checks,
            timestamp=utc_now(),
        )
    return ReadinessResponse(
        status="ready",
        checks=checks,
        timestamp=utc_now(),
    )
