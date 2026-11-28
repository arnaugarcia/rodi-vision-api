from __future__ import annotations

import logging
from pathlib import Path

from app.modules.reports.adapters.smtp_email import default_report_email
from app.modules.reports.domain.report import InspectionReport
from app.modules.reports.ports.email import EmailPort
from app.modules.reports.ports.extraction import ExtractionPort
from app.modules.reports.ports.frames import FrameExtractorPort
from app.modules.reports.ports.pdf import PdfBuilderPort
from app.modules.reports.ports.repositories import ReportRepository
from app.modules.reports.ports.transcription import TranscriptionPort
from app.modules.tyres.ports.repositories import TyreRepository
from app.modules.vehicles.ports.repositories import VehicleRepository

logger = logging.getLogger("rodi.reports.process")


class ProcessVideoReport:
    def __init__(
        self,
        *,
        reports: ReportRepository,
        vehicles: VehicleRepository,
        tyres: TyreRepository,
        transcription: TranscriptionPort,
        extraction: ExtractionPort,
        frames: FrameExtractorPort,
        pdf: PdfBuilderPort,
        email: EmailPort,
    ) -> None:
        self._reports = reports
        self._vehicles = vehicles
        self._tyres = tyres
        self._transcription = transcription
        self._extraction = extraction
        self._frames = frames
        self._pdf = pdf
        self._email = email

    def execute(self, report_id: str) -> InspectionReport:
        report = self._reports.get(report_id)
        if report is None:
            raise LookupError(f"Unknown reportId '{report_id}'")
        if not report.vehicle_id:
            raise ValueError("Report is missing required vehicleId")

        vehicle = self._vehicles.get(report.vehicle_id)
        if vehicle is None:
            raise LookupError(f"Unknown vehicleId '{report.vehicle_id}'")
        tyres = self._tyres.list_by_vehicle(report.vehicle_id)
        logger.info(
            "Report context vehicle_id=%s plate=%s tyres=%d",
            vehicle.id,
            vehicle.plate,
            len(tyres),
        )

        report.mark_processing()
        self._reports.save(report)
        logger.info("Processing report_id=%s video=%s", report.id, report.video_path)

        try:
            video = Path(report.video_path)
            transcription = self._transcription.transcribe(video)
            report.transcript = transcription.text
            report.segments = transcription.segments
            self._reports.save(report)
            logger.info(
                "Transcript ready report_id=%s chars=%d segments=%d",
                report.id,
                len(report.transcript),
                len(report.segments),
            )

            extracted = self._extraction.extract(
                transcript=report.transcript, segments=report.segments
            )
            report.findings = extracted.findings
            report.kilometers = extracted.kilometers
            report.extras = extracted.extras or {}
            self._reports.save(report)
            logger.info(
                "Extraction ready report_id=%s findings=%d km=%s",
                report.id,
                len(report.findings),
                report.kilometers,
            )

            frame_dir = self._reports.report_dir(report.id) / "frames"
            frame_dir.mkdir(parents=True, exist_ok=True)
            for idx, finding in enumerate(report.findings):
                out = frame_dir / f"frame_{idx:02d}_{int(finding.timestamp_sec * 1000)}.jpg"
                try:
                    path = self._frames.extract_frame(
                        video=video,
                        timestamp_sec=finding.timestamp_sec,
                        output=out,
                    )
                    finding.frame_path = str(path)
                except Exception as exc:  # noqa: BLE001
                    logger.exception(
                        "Frame extract failed report_id=%s t=%.2f: %s",
                        report.id,
                        finding.timestamp_sec,
                        exc,
                    )
            self._reports.save(report)

            # Refresh tyres right before PDF so late sidewall analyzes are included.
            tyres = self._tyres.list_by_vehicle(report.vehicle_id)
            vehicle = self._vehicles.get(report.vehicle_id) or vehicle

            pdf_path = self._reports.report_dir(report.id) / "report.pdf"
            self._pdf.build(
                report,
                pdf_path,
                vehicle=vehicle.to_public_dict(),
                tyres=tyres,
            )
            report.pdf_path = str(pdf_path)
            self._reports.save(report)

            to = report.email_to or default_report_email()
            report.email_to = to
            subject = f"Rodi inspection {vehicle.plate} · {report.id[:8]}"
            if report.kilometers is not None:
                subject += f" — {report.kilometers} km"
            body = (
                f"Inspection report {report.id}\n"
                f"Vehicle: {vehicle.plate} ({vehicle.id})\n"
                f"Status: ready\n"
                f"Kilometers: {report.kilometers}\n"
                f"Findings: {len(report.findings)}\n"
                f"Tyres: {len(tyres)}\n\n"
                f"Transcript preview:\n{report.transcript[:1500]}\n"
            )
            try:
                self._email.send_report(
                    to=to, subject=subject, body=body, pdf_path=pdf_path
                )
                report.email_sent = True
                logger.info("Report emailed report_id=%s to=%s", report.id, to)
            except Exception as exc:  # noqa: BLE001
                logger.exception(
                    "Email failed report_id=%s to=%s: %s", report.id, to, exc
                )
                report.extras = {
                    **(report.extras or {}),
                    "emailError": str(exc),
                }

            report.mark_ready()
            self._reports.save(report)
            # Free disk ASAP — PDF is enough for download / email retries.
            try:
                freed = self._reports.delete_heavy_media(report.id)
                logger.info(
                    "Post-ready media prune report_id=%s freed_bytes=%d",
                    report.id,
                    freed,
                )
            except Exception:  # noqa: BLE001
                logger.exception(
                    "Post-ready media prune failed report_id=%s", report.id
                )
            logger.info("Report READY report_id=%s pdf=%s", report.id, report.pdf_path)
            return report
        except Exception as exc:
            logger.exception("Report FAILED report_id=%s: %s", report.id, exc)
            report.mark_failed(str(exc))
            self._reports.save(report)
            raise
