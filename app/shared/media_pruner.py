from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.modules.reports.adapters.sqlite_report_repository import SqliteReportRepository
from app.shared.db import connect, ensure_schema
from app.shared.paths import images_dir

logger = logging.getLogger("rodi.media.prune")


def image_retention_hours() -> int:
    raw = os.getenv("IMAGE_RETENTION_HOURS", "24").strip() or "24"
    try:
        return max(0, int(raw))
    except ValueError:
        return 24


def image_keep_latest() -> int:
    raw = os.getenv("IMAGE_KEEP_LATEST", "10").strip() or "10"
    try:
        return max(0, int(raw))
    except ValueError:
        return 10


def prune_all_media() -> dict[str, object]:
    """Prune old report videos/frames and plate images. Safe to run often."""
    ensure_schema()
    report_summary = SqliteReportRepository().prune_old_media()
    image_summary = prune_old_images()
    summary = {"reports": report_summary, "images": image_summary}
    logger.info("Scheduled media prune finished %s", summary)
    return summary


def prune_old_images() -> dict[str, int]:
    """
    Delete plate photos past retention (or orphans).
    Always keeps images for the N newest vehicles.
    """
    keep_n = image_keep_latest()
    retention_h = image_retention_hours()
    cutoff = (
        datetime.now(timezone.utc) - timedelta(hours=retention_h)
        if retention_h > 0
        else None
    )

    with connect() as conn:
        rows = conn.execute(
            "SELECT id, image_path, created_at FROM vehicles ORDER BY created_at DESC"
        ).fetchall()

    keep_ids = {r["id"] for r in rows[:keep_n]}
    protect_names: set[str] = set()
    for row in rows:
        if row["id"] not in keep_ids:
            continue
        name = Path((row["image_path"] or "").strip()).name
        if name:
            protect_names.add(name)

    # Vehicles still inside retention window also keep their photo.
    for row in rows:
        if row["id"] in keep_ids:
            continue
        created = _parse_created(row["created_at"])
        if cutoff is not None and created >= cutoff:
            name = Path((row["image_path"] or "").strip()).name
            if name:
                protect_names.add(name)

    pruned = 0
    orphan = 0
    freed = 0
    root = images_dir()
    if not root.is_dir():
        return {"prunedImages": 0, "orphanImages": 0, "freedBytes": 0}

    known_ids = {r["id"] for r in rows}
    for path in list(root.iterdir()):
        if not path.is_file():
            continue
        if path.name in protect_names:
            continue
        # Linked to an expired vehicle, or orphan file.
        is_known = path.stem in known_ids
        try:
            size = path.stat().st_size
            path.unlink(missing_ok=True)
            freed += size
            if is_known:
                pruned += 1
                logger.info("Pruned vehicle image %s bytes=%d", path.name, size)
            else:
                orphan += 1
                logger.info("Removed orphan image %s bytes=%d", path.name, size)
        except OSError as exc:
            logger.warning("Image prune failed %s: %s", path, exc)

    return {"prunedImages": pruned, "orphanImages": orphan, "freedBytes": freed}


def _parse_created(value: str) -> datetime:
    try:
        created = datetime.fromisoformat(value)
    except ValueError:
        return datetime.now(timezone.utc)
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return created
