from __future__ import annotations

import io
import json
import os
import time
from typing import Any

from PIL import Image

from app.modules.vehicles._plate import extract_plate_from_text, normalize_plate
from app.modules.vehicles.providers.port import PlateOcrResult

_DEFAULT_MODEL = "gemini-3.5-flash-lite"
_FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
)
_MAX_RETRIES = 2
_DEFAULT_MAX_SIDE = 768
_DEFAULT_JPEG_QUALITY = 60

_SYSTEM = (
    "You read European (especially Spanish) vehicle licence plates from photos. "
    "Return only what is visible. Never invent a plate."
)
_USER = (
    "Extract the licence plate. Prefer the modern Spanish format NNNNLLL "
    "(4 digits + 3 letters, no province letter). "
    "Also return the raw text you see on the plate area."
)


class GeminiPlateProvider:
    """Gemini multimodal plate reader — same adapter style as tyre vision."""

    name = "gemini"

    def available(self) -> bool:
        return bool(os.getenv("GEMINI_API_KEY", "").strip())

    def extract(self, image: Image.Image) -> PlateOcrResult:
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Get a free key at https://aistudio.google.com/apikey"
            )

        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise RuntimeError(
                "google-genai is not installed. pip install google-genai"
            ) from exc

        timeout_ms = _env_int("GEMINI_HTTP_TIMEOUT_MS", 60_000)
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        primary = (
            os.getenv("GEMINI_VISION_MODEL", _DEFAULT_MODEL).strip() or _DEFAULT_MODEL
        )
        models: list[str] = []
        for name in (primary, *_FALLBACK_MODELS):
            if name and name not in models:
                models.append(name)

        max_side = _env_int("GEMINI_IMAGE_MAX_SIDE", _DEFAULT_MAX_SIDE)
        quality = _env_int("GEMINI_JPEG_QUALITY", _DEFAULT_JPEG_QUALITY)
        jpeg = _to_jpeg_bytes(image, max_side=max_side, quality=quality)

        schema = {
            "type": "object",
            "properties": {
                "plate": {"type": "string", "nullable": True},
                "ocrText": {"type": "string"},
            },
            "required": ["plate", "ocrText"],
        }

        last_exc: Exception | None = None
        response = None
        for model in models:
            for attempt in range(1, _MAX_RETRIES + 1):
                try:
                    response = client.models.generate_content(
                        model=model,
                        contents=[
                            types.Content(
                                role="user",
                                parts=[
                                    types.Part.from_bytes(
                                        data=jpeg, mime_type="image/jpeg"
                                    ),
                                    types.Part.from_text(text=f"{_SYSTEM}\n\n{_USER}"),
                                ],
                            )
                        ],
                        config=types.GenerateContentConfig(
                            temperature=0,
                            response_mime_type="application/json",
                            response_schema=schema,
                        ),
                    )
                    break
                except Exception as exc:
                    last_exc = exc
                    msg = str(exc).lower()
                    retryable = (
                        "503" in msg or "unavailable" in msg or "high demand" in msg
                    )
                    if retryable and attempt < _MAX_RETRIES:
                        time.sleep(min(4, 2 * attempt))
                        continue
                    if retryable:
                        break
                    raise RuntimeError(f"Gemini plate OCR failed: {exc}") from exc
            if response is not None:
                break

        if response is None:
            raise RuntimeError(f"Gemini plate OCR failed: {last_exc}")

        data: dict[str, Any] = json.loads((response.text or "{}").strip())
        ocr_text = str(data.get("ocrText") or "")
        raw_plate = data.get("plate")
        plate = normalize_plate(str(raw_plate)) if raw_plate else None
        if not plate:
            plate = extract_plate_from_text(ocr_text)
        return PlateOcrResult(plate=plate or None, ocr_text=ocr_text, provider=self.name)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def _to_jpeg_bytes(
    image: Image.Image,
    max_side: int = _DEFAULT_MAX_SIDE,
    quality: int = _DEFAULT_JPEG_QUALITY,
) -> bytes:
    rgb = image.convert("RGB")
    width, height = rgb.size
    longest = max(width, height)
    if longest > max_side:
        scale = max_side / longest
        rgb = rgb.resize(
            (max(1, int(width * scale)), max(1, int(height * scale))),
            Image.Resampling.LANCZOS,
        )
    quality = max(40, min(95, quality))
    buffer = io.BytesIO()
    rgb.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()
