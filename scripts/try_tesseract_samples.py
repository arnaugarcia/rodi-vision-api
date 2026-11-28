#!/usr/bin/env python3
"""Run Tesseract tyre OCR on samples/public locally (no Gemini, no server).

Usage:
  source .venv/bin/activate
  python scripts/try_tesseract_samples.py
  python scripts/try_tesseract_samples.py samples/public/IMG_0214.jpg
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image

from app.modules.tyres.providers.tesseract_provider import TesseractVisionProvider


def main() -> int:
    args = [Path(a) for a in sys.argv[1:]]
    if args:
        images = args
    else:
        images = sorted((ROOT / "samples" / "public").glob("IMG_*.jpg"))

    if not images:
        print("No images found. Pass paths or put JPG files in samples/public/")
        return 1

    provider = TesseractVisionProvider()
    if not provider.available():
        print("Tesseract not available. Install with: brew install tesseract")
        return 1

    print(f"provider=tesseract  images={len(images)}\n")
    for path in images:
        if not path.is_file():
            print(f"SKIP missing {path}")
            continue
        image = Image.open(path)
        t0 = time.perf_counter()
        result = provider.extract(image)
        secs = time.perf_counter() - t0
        payload = {
            "file": str(path),
            "seconds": round(secs, 2),
            "provider": result.provider,
            "data": result.tyre.model_dump(),
            "ocrText": result.ocr_text,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        print("-" * 40)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
