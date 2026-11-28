from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, RedirectResponse

from app.modules.reports.adapters.ffmpeg_frames import FfmpegFrameExtractor
from app.modules.reports.adapters.gemini_extraction import resolve_extraction
from app.modules.reports.adapters.reportlab_pdf import ReportlabPdfBuilder
from app.modules.reports.adapters.email_factory import resolve_email_sender
from app.modules.reports.adapters.smtp_email import default_report_email
from app.modules.reports.adapters.sqlite_report_repository import (
    SqliteReportRepository,
    video_max_bytes,
)
from app.modules.reports.adapters.whisper_transcription import WhisperTranscription
from app.modules.reports.api.dto import (
    CreateVideoReportRequest,
    GenerateReportRequest,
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
_READ_CHUNK = 1024 * 1024
_MultipartForm = Form(media_type="multipart/form-data")


async def _read_video_capped(upload: UploadFile, max_bytes: int) -> bytes:
    """Stream the upload and reject early if it exceeds max_bytes."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(_READ_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"Video too large ({total} bytes). "
                    f"Max allowed is {max_bytes} bytes "
                    f"({max_bytes // (1024 * 1024)} MB). "
                    "Compress or trim the walk-around clip."
                ),
            )
        chunks.append(chunk)
    return b"".join(chunks)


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


def _run_full_pipeline(report_id: str) -> None:
    logger.info("Background FULL pipeline start report_id=%s", report_id)
    try:
        _pipeline().execute(report_id)
    except Exception:  # noqa: BLE001
        logger.exception("Background FULL pipeline crashed report_id=%s", report_id)


def _run_analyze_only(report_id: str) -> None:
    logger.info("Background ANALYZE start report_id=%s", report_id)
    try:
        _pipeline().analyze(report_id)
    except Exception:  # noqa: BLE001
        logger.exception("Background ANALYZE crashed report_id=%s", report_id)


def _run_generate_only(report_id: str) -> None:
    logger.info("Background GENERATE start report_id=%s", report_id)
    try:
        _pipeline().generate(report_id)
    except Exception:  # noqa: BLE001
        logger.exception("Background GENERATE crashed report_id=%s", report_id)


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
    summary="Upload inspection / 360 video for a vehicle",
    description=(
        "Upload an operator walk-around video for a registered vehicle. "
        "By default (`generateReport=true`) runs the full pipeline "
        "(Whisper → findings → PDF → email). "
        "Set `generateReport=false` to only analyze the video "
        "(transcript / findings / playable URL); then call "
        "`POST .../reports/{reportId}` when you want the PDF. "
        "Poll `GET .../reports/{reportId}` — use `canGenerateReport` "
        "to know if generate can be requested."
    ),
)
async def create_video_report(
    vehicle_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    body: Annotated[CreateVideoReportRequest, _MultipartForm],
) -> ReportAcceptedResponse:
    _require_vehicle(vehicle_id)

    max_bytes = video_max_bytes()
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            # Multipart overhead is small vs video; reject obvious oversized bodies.
            if int(content_length) > max_bytes + (2 * 1024 * 1024):
                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"Upload too large (Content-Length {content_length}). "
                        f"Max video size is {max_bytes // (1024 * 1024)} MB."
                    ),
                )
        except ValueError:
            pass

    filename = body.file.filename or "video.mp4"
    suffix = Path(filename).suffix.lower() or ".mp4"
    if suffix not in _VIDEO_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video type '{suffix}'. Use: {sorted(_VIDEO_SUFFIXES)}",
        )

    data = await _read_video_capped(body.file, max_bytes)
    if not data:
        raise HTTPException(status_code=400, detail="Empty video upload")

    # Reclaim disk before accepting a new clip.
    try:
        _repo.prune_old_media()
    except Exception:  # noqa: BLE001
        logger.exception("Pre-upload prune failed (continuing)")

    to = (body.email_to or "").strip() or default_report_email()
    report = InspectionReport.create(video_path="", vehicle_id=vehicle_id, email_to=to)
    video_path = _repo.store_video(report.id, data, suffix)
    report.video_path = str(video_path)
    _repo.save(report)

    logger.info(
        "Accepted video report_id=%s bytes=%d generate_report=%s vehicle_id=%s email_to=%s",
        report.id,
        len(data),
        body.generate_report,
        vehicle_id,
        to,
    )
    if body.generate_report:
        background_tasks.add_task(_run_full_pipeline, report.id)
        message = (
            "Full processing started (analyze + PDF + email). Poll "
            "GET /api/vehicles/{vehicleId}/reports/{reportId}."
        )
    else:
        background_tasks.add_task(_run_analyze_only, report.id)
        message = (
            "Video accepted — analysis started (no PDF yet). Poll GET for "
            "status=analyzed / canGenerateReport=true, then "
            "POST /api/vehicles/{vehicleId}/reports/{reportId}."
        )

    return ReportAcceptedResponse(
        reportId=report.id,
        status=report.status.value,
        emailTo=to,
        generateReport=body.generate_report,
        message=message,
    )


@router.post(
    "/{report_id}",
    response_model=ReportAcceptedResponse,
    status_code=202,
    summary="Generate PDF + email for an uploaded/analyzed video",
    description=(
        "Builds the Rodi PDF and emails it. Call after "
        "`POST .../video` with `generateReport=false`, when GET shows "
        "`canGenerateReport=true` (typically status=`analyzed`)."
    ),
)
async def generate_report(
    vehicle_id: str,
    report_id: str,
    background_tasks: BackgroundTasks,
    body: Annotated[GenerateReportRequest, _MultipartForm],
) -> ReportAcceptedResponse:
    from app.modules.reports.application.process_video_report import can_generate_report
    from app.modules.reports.domain.report import ReportStatus

    report = _require_report_for_vehicle(vehicle_id, report_id)
    has_video = _repo.find_video_file(report_id) is not None
    if not can_generate_report(report, has_video_file=has_video):
        if report.status == ReportStatus.PROCESSING:
            raise HTTPException(
                status_code=409,
                detail="Report is still processing — poll GET until canGenerateReport=true",
            )
        raise HTTPException(
            status_code=409,
            detail=(
                "Cannot generate report yet. Upload a video first "
                "(POST .../reports/video) and wait until canGenerateReport=true."
            ),
        )

    if body.email_to and body.email_to.strip():
        report.email_to = body.email_to.strip()
        _repo.save(report)

    to = (report.email_to or "").strip() or default_report_email()
    background_tasks.add_task(_run_generate_only, report.id)
    logger.info("Generate accepted report_id=%s email_to=%s", report.id, to)
    return ReportAcceptedResponse(
        reportId=report.id,
        status=report.status.value,
        emailTo=to,
        generateReport=True,
        message=(
            "PDF generation started. Poll "
            "GET /api/vehicles/{vehicleId}/reports/{reportId} until status=ready."
        ),
    )


@router.get(
    "",
    response_model=list[ReportStatusResponse],
    summary="List reports for a vehicle",
    description="All walk-around / 360 reports for this vehicle, newest first.",
)
async def list_reports(vehicle_id: str) -> list[ReportStatusResponse]:
    _require_vehicle(vehicle_id)
    reports = _repo.list_by_vehicle(vehicle_id)
    return [
        report_to_status(
            report,
            has_video_file=_repo.find_video_file(report.id) is not None,
        )
        for report in reports
    ]


@router.get(
    "/{report_id}",
    response_model=ReportStatusResponse,
    summary="Get video report status for a vehicle",
)
async def get_report(vehicle_id: str, report_id: str) -> ReportStatusResponse:
    report = _require_report_for_vehicle(vehicle_id, report_id)
    has_video = _repo.find_video_file(report_id) is not None
    return report_to_status(report, has_video_file=has_video)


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


@router.get(
    "/{report_id}/video",
    summary="Play inspection / 360 video for a vehicle report",
    responses={404: {"description": "Not found or video no longer available"}},
)
async def get_report_video(vehicle_id: str, report_id: str):
    report = _require_report_for_vehicle(vehicle_id, report_id)
    extras = report.extras or {}
    cloud_url = str(extras.get("videoUrl") or "").strip()
    storage = str(extras.get("videoStorage") or "").strip().lower()

    # Prefer cloud object URL when the video was uploaded to S3/R2.
    if storage in {"s3", "r2"} and cloud_url.startswith("http"):
        return RedirectResponse(url=cloud_url, status_code=302)

    path = _repo.find_video_file(report_id)
    if path is None or not path.is_file():
        # Last resort: redirect to stored URL if any.
        if cloud_url.startswith("http") and "/reports/" not in cloud_url:
            return RedirectResponse(url=cloud_url, status_code=302)
        raise HTTPException(status_code=404, detail="Video not available")

    media_types = {
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
        ".webm": "video/webm",
        ".mkv": "video/x-matroska",
        ".avi": "video/x-msvideo",
        ".m4v": "video/x-m4v",
    }
    return FileResponse(
        path,
        media_type=media_types.get(path.suffix.lower(), "video/mp4"),
        filename=f"rodi-inspection-{report_id[:8]}{path.suffix.lower()}",
        content_disposition_type="inline",
    )
