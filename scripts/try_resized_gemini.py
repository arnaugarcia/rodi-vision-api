#!/usr/bin/env python3
"""Resize sample sidewalls and run Gemini locally (no server).

Loads .env from the repo root. Writes resized JPEGs under samples/public/_resized/
and prints step-by-step progress (where time is spent).

Usage:
  source .venv/bin/activate
  python scripts/try_resized_gemini.py
  python scripts/try_resized_gemini.py samples/public/IMG_0214.jpg
  GEMINI_IMAGE_MAX_SIDE=768 GEMINI_JPEG_QUALITY=60 python scripts/try_resized_gemini.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_dotenv() -> None:
    """Load repo .env into os.environ (file wins so key updates apply)."""
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        os.environ[key] = value


def _log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main() -> int:
    _load_dotenv()
    # Faster defaults unless .env already set them
    os.environ.setdefault("GEMINI_VISION_MODEL", "gemini-3.5-flash-lite")
    os.environ.setdefault("GEMINI_IMAGE_MAX_SIDE", "768")
    os.environ.setdefault("GEMINI_JPEG_QUALITY", "60")
    os.environ.setdefault("GEMINI_HTTP_TIMEOUT_MS", "60000")
    # Always show Gemini attempt logs for this script
    os.environ["GEMINI_VERBOSE"] = "1"

    from PIL import Image

    from app.modules.tyres.providers.gemini_provider import (
        GeminiVisionProvider,
        _to_jpeg_bytes,
    )

    args = [Path(a) for a in sys.argv[1:]]
    images = args or sorted((ROOT / "samples" / "public").glob("IMG_*.jpg"))
    if not images:
        print("No images found.")
        return 1

    key = os.getenv("GEMINI_API_KEY", "").strip()
    _log(f"GEMINI_API_KEY set={bool(key)}  len={len(key)}")

    provider = GeminiVisionProvider()
    if not provider.available():
        print("GEMINI_API_KEY missing. Put it in .env")
        return 1

    out_dir = ROOT / "samples" / "public" / "_resized"
    out_dir.mkdir(parents=True, exist_ok=True)

    max_side = int(os.environ.get("GEMINI_IMAGE_MAX_SIDE", "1024"))
    quality = int(os.environ.get("GEMINI_JPEG_QUALITY", "70"))
    model = os.environ.get("GEMINI_VISION_MODEL", "gemini-3.8-flash")
    timeout_ms = os.environ.get("GEMINI_HTTP_TIMEOUT_MS", "90000")

    _log(
        f"model={model}  max_side={max_side}  jpeg_quality={quality}  "
        f"http_timeout_ms={timeout_ms}  images={len(images)}"
    )
    _log(
        "Most time is spent waiting on Google's generate_content API "
        "(not local resize). Watch [gemini] lines below."
    )
    print()

    results = []
    for index, path in enumerate(images, start=1):
        if not path.is_file():
            _log(f"SKIP missing {path}")
            continue

        _log(f"=== image {index}/{len(images)}: {path.name} ===")
        resized_path = out_dir / f"{path.stem}_s{max_side}_q{quality}.jpg"
        if resized_path.is_file():
            jpeg = resized_path.read_bytes()
            _log(
                f"resize: REUSE {resized_path.relative_to(ROOT)} ({len(jpeg)/1e3:.0f}KB)"
            )
            image = Image.open(resized_path)
            image.load()
        else:
            t_resize = time.perf_counter()
            image = Image.open(path)
            jpeg = _to_jpeg_bytes(image, max_side=max_side, quality=quality)
            resized_path.write_bytes(jpeg)
            _log(
                f"resize: {path.stat().st_size/1e6:.2f}MB → {len(jpeg)/1e3:.0f}KB "
                f"in {time.perf_counter() - t_resize:.2f}s → {resized_path.relative_to(ROOT)}"
            )

        _log("gemini: calling API (this can take 10–180s or hit 503)…")
        t0 = time.perf_counter()
        try:
            result = provider.extract(image)
            secs = time.perf_counter() - t0
            _log(f"gemini: done in {secs:.1f}s")
            entry = {
                "file": str(path),
                "resized": str(resized_path.relative_to(ROOT)),
                "resizedBytes": len(jpeg),
                "seconds": round(secs, 2),
                "provider": result.provider,
                "data": result.tyre.model_dump(by_alias=True),
                "ocrText": result.ocr_text,
            }
            print(json.dumps(entry, indent=2, ensure_ascii=False), flush=True)
            results.append(entry)
        except Exception as exc:
            secs = time.perf_counter() - t0
            _log(f"gemini: ERROR after {secs:.1f}s")
            entry = {
                "file": str(path),
                "resized": str(resized_path.relative_to(ROOT)),
                "resizedBytes": len(jpeg),
                "seconds": round(secs, 2),
                "error": str(exc),
            }
            print(json.dumps(entry, indent=2, ensure_ascii=False), flush=True)
            results.append(entry)
        print("-" * 40, flush=True)

    summary = ROOT / "samples" / "public" / "_resized" / "last_run.json"
    summary.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    ok = sum(1 for r in results if "error" not in r)
    avg = (
        sum(r["seconds"] for r in results) / len(results) if results else 0
    )
    _log(f"SUMMARY ok={ok}/{len(results)} avg_s={avg:.1f}  wrote {summary}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
