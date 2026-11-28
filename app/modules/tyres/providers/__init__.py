from __future__ import annotations

import os

from app.modules.tyres.providers.gemini_provider import GeminiVisionProvider
from app.modules.tyres.providers.port import TyreVisionPort, VisionResult
from app.modules.tyres.providers.tesseract_provider import TesseractVisionProvider

_PROVIDERS: dict[str, TyreVisionPort] = {
    "gemini": GeminiVisionProvider(),
    "tesseract": TesseractVisionProvider(),
}

DEFAULT_PROVIDER = "gemini"


def list_providers() -> list[dict[str, object]]:
    default = _default_name()
    return [
        {
            "id": name,
            "available": provider.available(),
            "default": name == default,
        }
        for name, provider in _PROVIDERS.items()
    ]


def resolve_provider(name: str | None) -> TyreVisionPort:
    chosen = (name or _default_name()).strip().lower()
    if chosen not in _PROVIDERS:
        raise ValueError(
            f"Unknown provider '{chosen}'. Use one of: {', '.join(_PROVIDERS)}"
        )
    provider = _PROVIDERS[chosen]
    if not provider.available():
        hint = {
            "gemini": "Set GEMINI_API_KEY (free: https://aistudio.google.com/apikey)",
            "tesseract": "Install tesseract on the host",
        }.get(chosen, "")
        raise RuntimeError(f"Provider '{chosen}' is not available. {hint}".strip())
    return provider


def _default_name() -> str:
    configured = (
        os.getenv("TYRE_VISION_PROVIDER", DEFAULT_PROVIDER).strip().lower()
        or DEFAULT_PROVIDER
    )
    if configured in _PROVIDERS and _PROVIDERS[configured].available():
        return configured
    for name, provider in _PROVIDERS.items():
        if provider.available():
            return name
    return configured


__all__ = [
    "VisionResult",
    "TyreVisionPort",
    "list_providers",
    "resolve_provider",
    "DEFAULT_PROVIDER",
]
