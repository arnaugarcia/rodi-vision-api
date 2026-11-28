"""Deprecated path — use `app.modules.vehicles.domain.plate`."""

from app.modules.vehicles.domain.plate import extract_plate_from_text, normalize_plate

__all__ = ["normalize_plate", "extract_plate_from_text"]
