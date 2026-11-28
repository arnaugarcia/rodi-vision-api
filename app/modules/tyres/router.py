from __future__ import annotations

from fastapi import APIRouter, File, Header, HTTPException, Response, UploadFile

from app.modules.tyres._merge import is_complete, merge_tyre, missing_fields
from app.modules.tyres._ocr import OcrUnavailableError, extract_text
from app.modules.tyres._parser import parse_tyre_text
from app.modules.tyres.models import AnalyzeResponse, TyreAnalysis
from app.shared.imaging import load_image
from app.shared.scan_store import InMemoryScanStore

SCAN_ID_HEADER = "X-Tyre-Scan-Id"

router = APIRouter(prefix="/api/tyres", tags=["tyres"])
_store: InMemoryScanStore[TyreAnalysis] = InMemoryScanStore()


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_tyre(
    response: Response,
    file: UploadFile = File(...),
    x_tyre_scan_id: str | None = Header(default=None, alias=SCAN_ID_HEADER),
) -> AnalyzeResponse:
    image = await load_image(file)

    try:
        ocr_text = extract_text(image)
    except OcrUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    incoming = parse_tyre_text(ocr_text)

    if x_tyre_scan_id:
        existing = _store.get(x_tyre_scan_id)
        if existing is None:
            raise HTTPException(
                status_code=404,
                detail="Unknown X-Tyre-Scan-Id. Start a new scan without the header.",
            )
        merged = merge_tyre(existing, incoming)
        scan_id = x_tyre_scan_id
        _store.put(scan_id, merged)
    else:
        merged = incoming
        scan_id = _store.create(merged)

    missing = missing_fields(merged)
    response.headers[SCAN_ID_HEADER] = scan_id
    response.status_code = 200 if is_complete(merged) else 202

    return AnalyzeResponse(data=merged, missing=missing)
