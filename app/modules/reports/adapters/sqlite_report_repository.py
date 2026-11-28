from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

from app.modules.reports.domain.report import (
    Finding,
    InspectionReport,
    ReportStatus,
    TranscriptSegment,
)
from app.shared.db import connect, ensure_schema
from app.shared.paths import data_dir

logger = logging.getLogger("rodi.reports.repo")


def _ensure_reports_schema() -> None:
    ensure_schema()
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                vehicle_id TEXT,
                video_path TEXT NOT NULL,
                transcript TEXT,
                segments_json TEXT NOT NULL,
                findings_json TEXT NOT NULL,
                kilometers INTEGER,
                extras_json TEXT NOT NULL,
                pdf_path TEXT,
                email_to TEXT,
                email_sent INTEGER NOT NULL DEFAULT 0,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


class SqliteReportRepository:
    def __init__(self) -> None:
        _ensure_reports_schema()

    def report_dir(self, report_id: str) -> Path:
        path = data_dir() / "reports" / report_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def store_video(self, report_id: str, data: bytes, suffix: str) -> Path:
        folder = self.report_dir(report_id)
        path = folder / f"video{suffix}"
        path.write_bytes(data)
        logger.info("Stored video report_id=%s path=%s bytes=%d", report_id, path, len(data))
        return path

    def save(self, report: InspectionReport) -> None:
        _ensure_reports_schema()
        with connect() as conn:
            conn.execute(
                """
                INSERT INTO reports (
                    id, status, vehicle_id, video_path, transcript, segments_json,
                    findings_json, kilometers, extras_json, pdf_path, email_to,
                    email_sent, error, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status=excluded.status,
                    vehicle_id=excluded.vehicle_id,
                    video_path=excluded.video_path,
                    transcript=excluded.transcript,
                    segments_json=excluded.segments_json,
                    findings_json=excluded.findings_json,
                    kilometers=excluded.kilometers,
                    extras_json=excluded.extras_json,
                    pdf_path=excluded.pdf_path,
                    email_to=excluded.email_to,
                    email_sent=excluded.email_sent,
                    error=excluded.error,
                    updated_at=excluded.updated_at
                """,
                (
                    report.id,
                    report.status.value,
                    report.vehicle_id,
                    report.video_path,
                    report.transcript,
                    json.dumps([s.__dict__ for s in report.segments]),
                    json.dumps([f.__dict__ for f in report.findings]),
                    report.kilometers,
                    json.dumps(report.extras or {}),
                    report.pdf_path,
                    report.email_to,
                    1 if report.email_sent else 0,
                    report.error,
                    report.created_at.isoformat(),
                    report.updated_at.isoformat(),
                ),
            )
            conn.commit()
        logger.debug("Saved report id=%s status=%s", report.id, report.status)

    def get(self, report_id: str) -> InspectionReport | None:
        _ensure_reports_schema()
        with connect() as conn:
            row = conn.execute(
                "SELECT * FROM reports WHERE id = ?", (report_id,)
            ).fetchone()
        if row is None:
            return None
        return _row_to_report(row)


def _row_to_report(row) -> InspectionReport:
    segments = [
        TranscriptSegment(**s) for s in json.loads(row["segments_json"] or "[]")
    ]
    findings = [Finding(**f) for f in json.loads(row["findings_json"] or "[]")]
    return InspectionReport(
        id=row["id"],
        status=ReportStatus(row["status"]),
        video_path=row["video_path"],
        vehicle_id=row["vehicle_id"],
        transcript=row["transcript"] or "",
        segments=segments,
        findings=findings,
        kilometers=row["kilometers"],
        pdf_path=row["pdf_path"],
        email_to=row["email_to"],
        email_sent=bool(row["email_sent"]),
        error=row["error"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
        extras=json.loads(row["extras_json"] or "{}"),
    )
