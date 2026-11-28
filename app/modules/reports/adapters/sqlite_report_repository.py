from __future__ import annotations

import json
import logging
import os
import shutil
from datetime import datetime, timedelta, timezone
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

def video_max_bytes() -> int:
    """Max inspection video upload size (default 40 MiB)."""
    raw = os.getenv("REPORT_VIDEO_MAX_MB", "40").strip() or "40"
    try:
        mb = max(1, int(raw))
    except ValueError:
        mb = 40
    return mb * 1024 * 1024


def video_retention_hours() -> int:
    """Delete heavy media older than this many hours (default 12). 0 = only keep-latest."""
    raw = os.getenv("REPORT_VIDEO_RETENTION_HOURS", "12").strip() or "12"
    try:
        return max(0, int(raw))
    except ValueError:
        return 12


def video_keep_latest() -> int:
    """Always keep heavy media for the N newest reports (default 2)."""
    raw = os.getenv("REPORT_VIDEO_KEEP_LATEST", "2").strip() or "2"
    try:
        return max(0, int(raw))
    except ValueError:
        return 2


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

    def delete_heavy_media(self, report_id: str, *, keep_video: bool = False) -> int:
        """
        Remove frames / temp audio (and video unless keep_video=True).
        Keeps PDF + DB row. Returns bytes freed.
        """
        folder = data_dir() / "reports" / report_id
        if not folder.is_dir():
            return 0
        freed = 0
        for child in list(folder.iterdir()):
            name = child.name.lower()
            is_video = name.startswith("video") or name.endswith(
                (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v")
            )
            heavy = (
                is_video
                or name in {"frames", "audio.wav", "audio"}
                or name.endswith(".wav")
            )
            if not heavy:
                continue
            if keep_video and is_video:
                continue
            try:
                if child.is_dir():
                    size = sum(p.stat().st_size for p in child.rglob("*") if p.is_file())
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    size = child.stat().st_size
                    child.unlink(missing_ok=True)
                freed += size
            except OSError as exc:
                logger.warning("Could not delete %s: %s", child, exc)
        if freed:
            logger.info(
                "Pruned heavy media report_id=%s keep_video=%s freed_bytes=%d",
                report_id,
                keep_video,
                freed,
            )
        return freed

    def find_video_file(self, report_id: str) -> Path | None:
        folder = data_dir() / "reports" / report_id
        if not folder.is_dir():
            return None
        for pattern in ("video.*", "*.mp4", "*.mov", "*.webm", "*.mkv", "*.avi", "*.m4v"):
            matches = sorted(folder.glob(pattern))
            for path in matches:
                if path.is_file() and path.name.lower() != "report.pdf":
                    return path
        return None

    def delete_local_video(self, report_id: str) -> int:
        """Delete only the local video file(s); keep frames/PDF. Returns bytes freed."""
        folder = data_dir() / "reports" / report_id
        if not folder.is_dir():
            return 0
        freed = 0
        for child in list(folder.iterdir()):
            name = child.name.lower()
            is_video = name.startswith("video") or name.endswith(
                (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v")
            )
            if not is_video or not child.is_file():
                continue
            try:
                size = child.stat().st_size
                child.unlink(missing_ok=True)
                freed += size
            except OSError as exc:
                logger.warning("Could not delete local video %s: %s", child, exc)
        if freed:
            logger.info(
                "Deleted local video report_id=%s freed_bytes=%d", report_id, freed
            )
        return freed

    def prune_old_media(self) -> dict[str, int]:
        """
        Drop heavy media for old reports + orphan folders.
        Keeps PDFs and SQLite rows. Controlled by REPORT_VIDEO_* env vars.
        """
        _ensure_reports_schema()
        keep_n = video_keep_latest()
        retention_h = video_retention_hours()
        cutoff = (
            datetime.now(timezone.utc) - timedelta(hours=retention_h)
            if retention_h > 0
            else None
        )

        with connect() as conn:
            rows = conn.execute(
                "SELECT id, created_at FROM reports ORDER BY created_at DESC"
            ).fetchall()
        keep_ids = {r["id"] for r in rows[:keep_n]}
        known_ids = {r["id"] for r in rows}

        pruned_reports = 0
        freed = 0
        for row in rows:
            rid = row["id"]
            if rid in keep_ids:
                continue
            try:
                created = datetime.fromisoformat(row["created_at"])
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
            except ValueError:
                created = datetime.now(timezone.utc)
            # Keep heavy media for the newest N; for the rest, drop once past
            # retention (or immediately when retention hours is 0).
            if cutoff is not None and created >= cutoff:
                continue
            bytes_freed = self.delete_heavy_media(rid)
            if bytes_freed:
                pruned_reports += 1
                freed += bytes_freed

        # Orphan dirs (upload crashed before DB insert, etc.)
        reports_root = data_dir() / "reports"
        orphan_dirs = 0
        if reports_root.is_dir():
            for child in reports_root.iterdir():
                if not child.is_dir() or child.name in known_ids:
                    continue
                try:
                    size = sum(p.stat().st_size for p in child.rglob("*") if p.is_file())
                    shutil.rmtree(child, ignore_errors=True)
                    orphan_dirs += 1
                    freed += size
                    logger.info("Removed orphan report dir %s bytes=%d", child.name, size)
                except OSError as exc:
                    logger.warning("Orphan prune failed %s: %s", child, exc)

        summary = {
            "prunedReports": pruned_reports,
            "orphanDirs": orphan_dirs,
            "freedBytes": freed,
        }
        logger.info("Storage prune done %s", summary)
        return summary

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

    def list_by_vehicle(self, vehicle_id: str) -> list[InspectionReport]:
        _ensure_reports_schema()
        with connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM reports
                WHERE vehicle_id = ?
                ORDER BY created_at DESC
                """,
                (vehicle_id,),
            ).fetchall()
        return [_row_to_report(row) for row in rows]

    def latest_by_vehicle(self, vehicle_id: str) -> InspectionReport | None:
        reports = self.list_by_vehicle(vehicle_id)
        return reports[0] if reports else None

    def latest_by_vehicles(
        self, vehicle_ids: list[str]
    ) -> dict[str, InspectionReport]:
        """Latest report per vehicle id (by created_at)."""
        if not vehicle_ids:
            return {}
        _ensure_reports_schema()
        placeholders = ",".join("?" * len(vehicle_ids))
        with connect() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM reports
                WHERE vehicle_id IN ({placeholders})
                ORDER BY created_at DESC
                """,
                vehicle_ids,
            ).fetchall()
        latest: dict[str, InspectionReport] = {}
        for row in rows:
            vid = row["vehicle_id"]
            if vid and vid not in latest:
                latest[vid] = _row_to_report(row)
        return latest

    def count_by_vehicles(self, vehicle_ids: list[str]) -> dict[str, int]:
        if not vehicle_ids:
            return {}
        _ensure_reports_schema()
        placeholders = ",".join("?" * len(vehicle_ids))
        with connect() as conn:
            rows = conn.execute(
                f"""
                SELECT vehicle_id, COUNT(*) AS n
                FROM reports
                WHERE vehicle_id IN ({placeholders})
                GROUP BY vehicle_id
                """,
                vehicle_ids,
            ).fetchall()
        return {row["vehicle_id"]: int(row["n"]) for row in rows if row["vehicle_id"]}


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
