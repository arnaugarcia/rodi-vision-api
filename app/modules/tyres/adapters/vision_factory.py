from __future__ import annotations

import os

from app.modules.tyres.adapters.gemini_vision import GeminiVisionAdapter
from app.modules.tyres.adapters.tesseract_vision import TesseractVisionAdapter
from app.modules.tyres.ports.vision import TyreVisionPort

_PROVIDERS: dict[str, TyreVisionPort] = {
    "gemini": GeminiVisionAdapter(),
    "tesseract": TesseractVisionAdapter(),
}


def resolve_vision_provider(name: str | None = None) -> TyreVisionPort:
    configured = (
        (name or os.getenv("TYRE_VISION_PROVIDER", "gemini")).strip().lower() or "gemini"
    )
    if configured in _PROVIDERS and _PROVIDERS[configured].available():
        return _PROVIDERS[configured]
    for provider in _PROVIDERS.values():
        if provider.available():
            return provider
    if configured not in _PROVIDERS:
        raise ValueError(f"Unknown provider '{configured}'")
    raise RuntimeError(f"Provider '{configured}' is not available")
