from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.modules.reports.adapters.ffmpeg_frames import FfmpegFrameExtractor
from app.modules.reports.adapters.gemini_extraction import resolve_extraction
from app.modules.reports.adapters.reportlab_pdf import ReportlabPdfBuilder
from app.modules.reports.adapters.email_factory import resolve_email_sender
from app.modules.reports.adapters.smtp_email import default_report_email
from app.modules.reports.adapters.sqlite_report_repository import SqliteReportRepository
from app.modules.reports.adapters.whisper_transcription import WhisperTranscription
from app.modules.reports.api.dto import (
    ReportAcceptedResponse,
    ReportStatusResponse,
    report_to_status,
)
from app.modules.reports.application.process_video_report import ProcessVideoReport
from app.modules.reports.domain.report import InspectionReport
from app.modules.tyres.adapters.sqlite_tyre_repository import SqliteTyreRepository
from app.modules.vehicles.adapters.sqlite_vehicle_repository import SqliteVehicleRepository

logger = logging.getLogger("rodi.reports.api")

# Always scoped to a registered vehicle.
router = APIRouter(
    prefix="/api/vehicles/{vehicle_id}/reports",
    tags=["reports"],
)
_tyre_repo = SqliteTyreRepository()
_vehicle_repo = SqliteVehicleRepository(tyre_repo=_tyre_repo)
_repo = SqliteReportRepository()

_VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}


def _pipeline() -> ProcessVideoReport:
    return ProcessVideoReport(
        reports=_repo,
        vehicles=_vehicle_repo,
        tyres=_tyre_repo,
        transcription=WhisperTranscription(),
        extraction=resolve_extraction(),
        frames=FfmpegFrameExtractor(),
        pdf=ReportlabPdfBuilder(),
        email=resolve_email_sender(),
    )


def _run_pipeline(report_id: str) -> None:
    logger.info("Background pipeline start report_id=%s", report_id)
    try:
        _pipeline().execute(report_id)
    except Exception:  # noqa: BLE001
        logger.exception("Background pipeline crashed report_id=%s", report_id)


def _require_vehicle(vehicle_id: str):
    vehicle = _vehicle_repo.get(vehicle_id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    return vehicle


def _require_report_for_vehicle(vehicle_id: str, report_id: str) -> InspectionReport:
    _require_vehicle(vehicle_id)
    report = _repo.get(report_id)
    if report is None or report.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Report not found for this vehicle")
    return report


@router.post(
    "/video",
    response_model=ReportAcceptedResponse,
    status_code=202,
    summary="Process inspection video for a vehicle",
    description=(
        "Upload an operator walk-around video **for a registered vehicle**. "
        "Whisper transcribes speech, defects / kilometers are extracted, "
        "vehicle + tyre data are included in the PDF, and the PDF is emailed. "
        "Poll `GET /api/vehicles/{vehicleId}/reports/{reportId}`."
    ),
)
async def create_video_report(
    vehicle_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Inspection video (mp4/mov/webm/…)"),
    email_to: str | None = Form(
        default=None,
        alias="emailTo",
        description="Override recipient (default REPORT_EMAIL_TO)",
    ),
) -> ReportAcceptedResponse:
    _require_vehicle(vehicle_id)

    filename = file.filename or "video.mp4"
    suffix = Path(filename).suffix.lower() or ".mp4"
    if suffix not in _VIDEO_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video type '{suffix}'. Use: {sorted(_VIDEO_SUFFIXES)}",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty video upload")

    to = (email_to or "").strip() or default_report_email()
    report = InspectionReport.create(video_path="", vehicle_id=vehicle_id, email_to=to)
    video_path = _repo.store_video(report.id, data, suffix)
    report.video_path = str(video_path)
    _repo.save(report)

    logger.info(
        "Accepted video report_id=%s bytes=%d vehicle_id=%s email_to=%s",
        report.id,
        len(data),
        vehicle_id,
        to,
    )
    background_tasks.add_task(_run_pipeline, report.id)

    return ReportAcceptedResponse(
        reportId=report.id,
        status=report.status.value,
        emailTo=to,
        message=(
            "Processing started. Poll "
            "GET /api/vehicles/{vehicleId}/reports/{reportId}; PDF emailed when ready."
        ),
    )


@router.get(
    "/{report_id}",
    response_model=ReportStatusResponse,
    summary="Get video report status for a vehicle",
)
async def get_report(vehicle_id: str, report_id: str) -> ReportStatusResponse:
    report = _require_report_for_vehicle(vehicle_id, report_id)
    return report_to_status(report)


@router.get(
    "/{report_id}/pdf",
    summary="Download report PDF for a vehicle",
    responses={404: {"description": "Not found or PDF not ready"}},
)
async def get_report_pdf(vehicle_id: str, report_id: str) -> FileResponse:
    report = _require_report_for_vehicle(vehicle_id, report_id)
    if not report.pdf_path or not Path(report.pdf_path).is_file():
        raise HTTPException(status_code=404, detail="PDF not ready yet")
    return FileResponse(
        report.pdf_path,
        media_type="application/pdf",
        filename=f"rodi-report-{report_id[:8]}.pdf",
    )
