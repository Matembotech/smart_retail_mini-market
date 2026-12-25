"""Reporting, dashboard, monitoring and audit-log routes (SDD §12, §14, Stage 8–10)."""

import uuid
from datetime import date, datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    require_any_permission,
    require_owner,
)
from app.modules.identity.models import PermissionCode
from app.modules.reporting import service
from app.modules.reporting.models import ReportStatus
from app.modules.reporting.schemas import (
    AuditLogListResponse,
    DashboardSummaryResponse,
    MonitoringOverviewResponse,
    MonthlyReportGenerateRequest,
    ReportDetailResponse,
    ReportListResponse,
    ReportSummaryResponse,
)

router = APIRouter()

_dashboard_access = require_any_permission(
    PermissionCode.VIEW_DASHBOARD_REPORTS,
    PermissionCode.VIEW_RECORD_EXPENSES,
)


@router.get(
    "/dashboard/summary",
    response_model=DashboardSummaryResponse,
    tags=["Reporting"],
    summary="Owner dashboard summary",
    description=(
        "Aggregates persisted sales, payment-method totals, inventory levels, low-stock "
        "products, purchases, expenses, employee sales activity and sync queue state. "
        "Defaults to today's local business date when dates are omitted."
    ),
)
def dashboard_summary_endpoint(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    _auth: AuthContext = Depends(_dashboard_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DashboardSummaryResponse:
    return service.dashboard_summary(
        db, start_date=start_date, end_date=end_date, settings=settings
    )


@router.get(
    "/reports/monthly",
    response_model=ReportListResponse,
    tags=["Reporting"],
    summary="List monthly reports with generation/delivery status",
)
def list_monthly_reports_endpoint(
    status_filter: ReportStatus | None = Query(default=None, alias="status"),
    year: int | None = Query(default=None, ge=2000, le=2100),
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(_dashboard_access),
    db: Session = Depends(get_db),
) -> ReportListResponse:
    return service.list_reports(
        db, status_filter=status_filter, year=year, limit=limit, offset=offset
    )


@router.post(
    "/reports/monthly/generate",
    response_model=ReportSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Reporting"],
    summary="Generate (asynchronously) and deliver the monthly owner report",
    description=(
        "Creates a report job for the requested calendar month (single shop timezone). "
        "Content is computed from persisted sales, stock movements, payments, purchases, "
        "expenses and employee activity. The report becomes available in the dashboard "
        "and is queued to the owner's registered email with retry/status tracking. "
        "Repeating the request for an existing period returns the existing report."
    ),
)
def generate_monthly_report_endpoint(
    payload: MonthlyReportGenerateRequest,
    background_tasks: BackgroundTasks,
    auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReportSummaryResponse:
    report = service.request_monthly_report(
        db,
        actor_id=auth.user.id,
        year=payload.year,
        month=payload.month,
        reason=payload.reason,
        send_email=payload.send_email,
        settings=settings,
    )
    if report.status == ReportStatus.PENDING.value:
        background_tasks.add_task(service.process_report_job, report.id)
    return service.report_summary_response(report)


@router.post(
    "/reports/monthly/process-pending",
    response_model=list[ReportSummaryResponse],
    tags=["Reporting"],
    summary="Process pending report jobs now (owner-only manual worker trigger)",
)
def process_pending_reports_endpoint(
    limit: int = Query(default=10, ge=1, le=50),
    _auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ReportSummaryResponse]:
    processed = service.process_pending_reports(db, settings=settings, limit=limit)
    return [service.report_summary_response(report) for report in processed]


@router.get(
    "/reports/monthly/{report_id}",
    response_model=ReportDetailResponse,
    tags=["Reporting"],
    summary="Get a monthly report with full content (SDD §14.2)",
)
def get_monthly_report_endpoint(
    report_id: uuid.UUID,
    _auth: AuthContext = Depends(_dashboard_access),
    db: Session = Depends(get_db),
) -> ReportDetailResponse:
    report = service.get_report_or_404(db, report_id)
    return service.report_detail_response(report)


@router.post(
    "/reports/monthly/{report_id}/retry",
    response_model=ReportDetailResponse,
    tags=["Reporting"],
    summary="Retry report generation or delivery (owner only)",
)
def retry_monthly_report_endpoint(
    report_id: uuid.UUID,
    auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReportDetailResponse:
    report = service.retry_report(db, actor_id=auth.user.id, report_id=report_id, settings=settings)
    return service.report_detail_response(report)


@router.get(
    "/reports/monthly/{report_id}/download",
    response_class=FileResponse,
    tags=["Reporting"],
    summary="Download a generated report file (authenticated access only)",
)
def download_monthly_report_endpoint(
    report_id: uuid.UUID,
    _auth: AuthContext = Depends(_dashboard_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    report = service.get_report_or_404(db, report_id)
    if report.status != ReportStatus.COMPLETED.value or not report.file_reference:
        raise AppError(
            ErrorCode.CONFLICT,
            "Report file is not available yet.",
            status.HTTP_409_CONFLICT,
        )
    path = Path(report.file_reference)
    # Reports generated before the PDF switch have a legacy JSON artifact on disk.
    # Materialise the PDF from persisted report content on first download.
    if path.suffix.lower() != ".pdf" and report.content is not None:
        regenerated = service.regenerate_report_pdf(db, report, settings=settings)
        if regenerated is None:
            raise AppError(
                ErrorCode.NOT_FOUND,
                "Report file was not found on disk. Use retry to regenerate it.",
                status.HTTP_404_NOT_FOUND,
            )
        path = regenerated
    if not path.is_file():
        raise AppError(
            ErrorCode.NOT_FOUND,
            "Report file was not found on disk. Use retry to regenerate it.",
            status.HTTP_404_NOT_FOUND,
        )
    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        filename=path.name,
    )


@router.get(
    "/monitoring/operations",
    response_model=MonitoringOverviewResponse,
    tags=["Monitoring"],
    summary="Operational health overview: queues, retries and payment/sync exceptions",
    description=(
        "Owner-only monitoring snapshot covering pending/failed payments, notification "
        "outbox backlog, report jobs, sync conflicts and failed sync operations."
    ),
)
def monitoring_overview_endpoint(
    _auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> MonitoringOverviewResponse:
    return service.monitoring_overview(db)


@router.get(
    "/audit-logs",
    response_model=AuditLogListResponse,
    tags=["Audit"],
    summary="Query immutable audit trail (owner only)",
    description=(
        "Returns append-only audit records with actor, action, entity, before/after "
        "snapshots, reason, correlation ID and timestamp."
    ),
)
def list_audit_logs_endpoint(
    action: str | None = Query(default=None, max_length=80),
    actor_id: uuid.UUID | None = Query(default=None),
    entity_type: str | None = Query(default=None, max_length=64),
    entity_id: str | None = Query(default=None, max_length=128),
    start_date: datetime | None = Query(default=None, description="ISO-8601 datetime"),
    end_date: datetime | None = Query(default=None, description="ISO-8601 datetime"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> AuditLogListResponse:
    return service.list_audit_logs(
        db,
        action=action,
        actor_id=actor_id,
        entity_type=entity_type,
        entity_id=entity_id,
        start_at=start_date,
        end_at=end_date,
        limit=limit,
        offset=offset,
    )
