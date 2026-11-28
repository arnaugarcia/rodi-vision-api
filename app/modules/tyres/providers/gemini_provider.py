from __future__ import annotations

import io
import json
import os
import time
from typing import Any

from PIL import Image

from app.modules.tyres._prompts import TYRE_VISION_SYSTEM, TYRE_VISION_USER
from app.modules.tyres.models import DotCode, TyreAnalysis
from app.modules.tyres.providers.port import VisionResult

# Prefer lite for speed / less 503 pressure; override with GEMINI_VISION_MODEL
_DEFAULT_MODEL = "gemini-3.5-flash-lite"
_FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
)
_MAX_RETRIES = 2
_DEFAULT_MAX_SIDE = 768
_DEFAULT_JPEG_QUALITY = 60


class GeminiVisionProvider:
    """Google Gemini multimodal — free quota via AI Studio API key."""

    name = "gemini"

    def available(self) -> bool:
        return bool(os.getenv("GEMINI_API_KEY", "").strip())

    def extract(self, image: Image.Image) -> VisionResult:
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

        # Cap hung requests (ms). Override with GEMINI_HTTP_TIMEOUT_MS.
        timeout_ms = _env_int("GEMINI_HTTP_TIMEOUT_MS", 60_000)
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        primary = os.getenv("GEMINI_VISION_MODEL", _DEFAULT_MODEL).strip() or _DEFAULT_MODEL
        models: list[str] = []
        for name in (primary, *_FALLBACK_MODELS):
            if name and name not in models:
                models.append(name)
        max_side = _env_int("GEMINI_IMAGE_MAX_SIDE", _DEFAULT_MAX_SIDE)
        quality = _env_int("GEMINI_JPEG_QUALITY", _DEFAULT_JPEG_QUALITY)
        jpeg = _to_jpeg_bytes(image, max_side=max_side, quality=quality)
        verbose = os.getenv("GEMINI_VERBOSE", "").strip() not in {"", "0", "false"}

        schema = {
            "type": "object",
            "properties": {
                "brand": {"type": "string", "nullable": True},
                "model": {"type": "string", "nullable": True},
                "width": {"type": "integer", "nullable": True},
                "aspectRatio": {"type": "integer", "nullable": True},
                "construction": {"type": "string", "nullable": True},
                "rimDiameter": {"type": "integer", "nullable": True},
                "loadIndex": {"type": "integer", "nullable": True},
                "speedIndex": {"type": "string", "nullable": True},
                "dot": {
                    "type": "object",
                    "nullable": True,
                    "properties": {
                        "week": {"type": "integer", "nullable": True},
                        "year": {"type": "integer", "nullable": True},
                    },
                },
                "ocrText": {"type": "string"},
            },
            "required": [
                "brand",
                "model",
                "width",
                "aspectRatio",
                "construction",
                "rimDiameter",
                "loadIndex",
                "speedIndex",
                "dot",
                "ocrText",
            ],
        }

        last_exc: Exception | None = None
        response = None
        used_model = primary
        for model in models:
            used_model = model
            for attempt in range(1, _MAX_RETRIES + 1):
                if verbose:
                    print(
                        f"[gemini] attempt {attempt}/{_MAX_RETRIES}  model={model}  "
                        f"jpeg={len(jpeg)}B  timeout_ms={timeout_ms}",
                        flush=True,
                    )
                t_call = time.perf_counter()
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
                                    types.Part.from_text(
                                        text=f"{TYRE_VISION_SYSTEM}\n\n{TYRE_VISION_USER}"
                                    ),
                                ],
                            )
                        ],
                        config=types.GenerateContentConfig(
                            temperature=0,
                            response_mime_type="application/json",
                            response_schema=schema,
                        ),
                    )
                    if verbose:
                        print(
                            f"[gemini] ok model={model} in {time.perf_counter() - t_call:.1f}s",
                            flush=True,
                        )
                    break
                except Exception as exc:
                    last_exc = exc
                    elapsed = time.perf_counter() - t_call
                    msg = str(exc).lower()
                    retryable = (
                        "503" in msg or "unavailable" in msg or "high demand" in msg
                    )
                    if verbose:
                        print(
                            f"[gemini] fail after {elapsed:.1f}s: {exc}",
                            flush=True,
                        )
                    if retryable and attempt < _MAX_RETRIES:
                        wait = min(4, 2 * attempt)
                        if verbose:
                            print(f"[gemini] retrying in {wait}s…", flush=True)
                        time.sleep(wait)
                        continue
                    if retryable:
                        if verbose:
                            print(
                                f"[gemini] switching model after 503 on {model}…",
                                flush=True,
                            )
                        break
                    raise RuntimeError(
                        f"Gemini vision request failed: {exc}"
                    ) from exc
            if response is not None:
                break
        if response is None:
            raise RuntimeError(f"Gemini vision request failed: {last_exc}")
        if verbose:
            print(f"[gemini] using_model={used_model}", flush=True)
        raw = (response.text or "{}").strip()
        data = json.loads(raw)
        ocr_text = str(data.get("ocrText") or "")
        tyre = TyreAnalysis(
            brand=data.get("brand"),
            model=data.get("model"),
            width=data.get("width"),
            aspectRatio=data.get("aspectRatio"),
            construction=_normalize_construction(data.get("construction")),
            rimDiameter=data.get("rimDiameter"),
            loadIndex=data.get("loadIndex"),
            speedIndex=data.get("speedIndex"),
            dot=_parse_dot(data.get("dot")),
        )
        return VisionResult(tyre=tyre, ocr_text=ocr_text, provider=self.name)


def _parse_dot(value: Any) -> DotCode | None:
    if not isinstance(value, dict):
        return None
    week = value.get("week")
    year = value.get("year")
    if week is None and year is None:
        return None
    if isinstance(week, int) and not 1 <= week <= 53:
        week = None
    # Gemini lite often returns YY (e.g. 22) instead of 20YY
    if isinstance(year, int) and 0 <= year <= 99:
        year = 2000 + year
    return DotCode(week=week, year=year)


def _normalize_construction(value: str | None) -> str | None:
    if not value:
        return None
    upper = value.strip().upper()
    if upper == "ZR":
        return "R"
    if upper in {"R", "B", "D"}:
        return upper
    if "R" in upper:
        return "R"
    return upper[:8]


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
    """Downscale long edge and re-encode JPEG before calling Gemini."""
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
