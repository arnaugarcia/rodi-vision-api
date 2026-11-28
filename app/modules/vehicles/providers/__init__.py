from __future__ import annotations

import os

from app.modules.vehicles.providers.gemini_plate import GeminiPlateProvider
from app.modules.vehicles.providers.port import (
    PlateOcrPort,
    PlateOcrResult,
    VehicleLookupPort,
)
from app.modules.vehicles.providers.tesseract_plate import TesseractPlateProvider
from app.modules.vehicles.providers.vehicle_lookup import (
    HttpVehicleLookup,
    MockVehicleLookup,
)

_OCR_PROVIDERS: dict[str, PlateOcrPort] = {
    "gemini": GeminiPlateProvider(),
    "tesseract": TesseractPlateProvider(),
}

_LOOKUP_PROVIDERS: dict[str, VehicleLookupPort] = {
    "mock": MockVehicleLookup(),
    "http": HttpVehicleLookup(),
}

DEFAULT_OCR_PROVIDER = "gemini"
DEFAULT_LOOKUP_PROVIDER = "mock"


def resolve_ocr_provider(name: str | None = None) -> PlateOcrPort:
    chosen = (name or _default_ocr_name()).strip().lower()
    if chosen not in _OCR_PROVIDERS:
        raise ValueError(
            f"Unknown plate OCR provider '{chosen}'. "
            f"Use one of: {', '.join(_OCR_PROVIDERS)}"
        )
    provider = _OCR_PROVIDERS[chosen]
    if not provider.available():
        hint = {
            "gemini": "Set GEMINI_API_KEY (free: https://aistudio.google.com/apikey)",
            "tesseract": "Install tesseract on the host",
        }.get(chosen, "")
        raise RuntimeError(
            f"Plate OCR provider '{chosen}' is not available. {hint}".strip()
        )
    return provider


def resolve_lookup_provider(name: str | None = None) -> VehicleLookupPort:
    chosen = (name or _default_lookup_name()).strip().lower()
    if chosen not in _LOOKUP_PROVIDERS:
        raise ValueError(
            f"Unknown vehicle lookup provider '{chosen}'. "
            f"Use one of: {', '.join(_LOOKUP_PROVIDERS)}"
        )
    provider = _LOOKUP_PROVIDERS[chosen]
    if not provider.available():
        hint = {
            "http": "Set VEHICLE_LOOKUP_API_KEY (or use VEHICLE_LOOKUP_PROVIDER=mock)",
            "mock": "",
        }.get(chosen, "")
        raise RuntimeError(
            f"Vehicle lookup provider '{chosen}' is not available. {hint}".strip()
        )
    return provider


def _default_ocr_name() -> str:
    configured = (
        os.getenv("VEHICLE_OCR_PROVIDER")
        or os.getenv("TYRE_VISION_PROVIDER")
        or DEFAULT_OCR_PROVIDER
    ).strip().lower() or DEFAULT_OCR_PROVIDER
    if configured in _OCR_PROVIDERS and _OCR_PROVIDERS[configured].available():
        return configured
    for name, provider in _OCR_PROVIDERS.items():
        if provider.available():
            return name
    return configured


def _default_lookup_name() -> str:
    configured = (
        os.getenv("VEHICLE_LOOKUP_PROVIDER", DEFAULT_LOOKUP_PROVIDER).strip().lower()
        or DEFAULT_LOOKUP_PROVIDER
    )
    if configured in _LOOKUP_PROVIDERS and _LOOKUP_PROVIDERS[configured].available():
        return configured
    if _LOOKUP_PROVIDERS["mock"].available():
        return "mock"
    return configured


__all__ = [
    "PlateOcrPort",
    "PlateOcrResult",
    "VehicleLookupPort",
    "resolve_ocr_provider",
    "resolve_lookup_provider",
    "DEFAULT_OCR_PROVIDER",
    "DEFAULT_LOOKUP_PROVIDER",
]
