#!/usr/bin/env python3
"""Run EasyOCR on samples/public sidewall photos (local, no Gemini).

Usage:
  source .venv/bin/activate
  pip install easyocr
  python scripts/try_easyocr_samples.py
  python scripts/try_easyocr_samples.py samples/public/IMG_0214.jpg
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    args = [Path(a) for a in sys.argv[1:]]
    images = args or sorted((ROOT / "samples" / "public").glob("IMG_*.jpg"))
    if not images:
        print("No images found.")
        return 1

    try:
        import easyocr
    except ImportError:
        print("easyocr not installed. pip install easyocr")
        return 1

    from PIL import Image
    import numpy as np

    from app.modules.tyres._parser import parse_tyre_text

    print("Loading EasyOCR reader (first run downloads models)…", flush=True)
    t_load = time.perf_counter()
    reader = easyocr.Reader(["en"], gpu=False)
    print(f"reader ready in {time.perf_counter() - t_load:.1f}s\n", flush=True)

    for path in images:
        if not path.is_file():
            print(f"SKIP {path}")
            continue

        print(f"→ {path.name}", flush=True)
        image = Image.open(path).convert("RGB")
        # Full-resolution photo (no downscale)
        arr = np.array(image)

        t0 = time.perf_counter()
        detections = reader.readtext(arr, detail=1, paragraph=False)
        secs = time.perf_counter() - t0

        lines = []
        for item in detections:
            # (bbox, text, confidence)
            if len(item) >= 3:
                text, conf = item[1], float(item[2])
            else:
                text, conf = item[1], None
            lines.append({"text": text, "confidence": round(conf, 4) if conf is not None else None})

        ocr_text = "\n".join(x["text"] for x in lines)
        parsed = parse_tyre_text(ocr_text)

        payload = {
            "file": str(path),
            "seconds": round(secs, 2),
            "imageSize": list(image.size),
            "detections": lines,
            "ocrText": ocr_text,
            "data": parsed.model_dump(by_alias=True),
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False), flush=True)
        print("-" * 40, flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
