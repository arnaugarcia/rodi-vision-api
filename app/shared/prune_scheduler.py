from __future__ import annotations

import logging
import os
import threading
from typing import Callable

from app.shared.media_pruner import prune_all_media

logger = logging.getLogger("rodi.media.scheduler")

_stop = threading.Event()
_thread: threading.Thread | None = None


def prune_interval_seconds() -> int:
    """How often to run media prune (default 30 minutes). Min 60s."""
    raw = os.getenv("MEDIA_PRUNE_INTERVAL_MINUTES", "15").strip() or "30"
    try:
        minutes = max(1, int(raw))
    except ValueError:
        minutes = 15
    return minutes * 60


def start_prune_scheduler(run: Callable[[], object] | None = None) -> None:
    """Start a daemon thread that periodically prunes videos + images."""
    global _thread
    if _thread is not None and _thread.is_alive():
        logger.info("Media prune scheduler already running")
        return

    job = run or prune_all_media
    _stop.clear()
    interval = prune_interval_seconds()

    def _loop() -> None:
        logger.info("Media prune scheduler started interval_sec=%d", interval)
        # Run once shortly after boot so disk is reclaimed without waiting.
        try:
            job()
        except Exception:  # noqa: BLE001
            logger.exception("Initial media prune failed")
        while not _stop.wait(interval):
            try:
                job()
            except Exception:  # noqa: BLE001
                logger.exception("Scheduled media prune failed")
        logger.info("Media prune scheduler stopped")

    _thread = threading.Thread(
        target=_loop, name="rodi-media-prune", daemon=True
    )
    _thread.start()


def stop_prune_scheduler() -> None:
    global _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=5)
        _thread = None
