# Rodi Vision API

HackEPS 2026 backend for Rodi Motor Services — modular vehicle inspection API.

**Full documentation:** [arnaugarcia/rodi-vision-docs](https://github.com/arnaugarcia/rodi-vision-docs)  
**Operator UI:** [arnaugarcia/rodi-vision-ui](https://github.com/arnaugarcia/rodi-vision-ui) — [docs](https://github.com/arnaugarcia/rodi-vision-docs/blob/main/ui/README.md)  
**Live cloud:** [deploy.md](https://github.com/arnaugarcia/rodi-vision-docs/blob/main/deploy.md) · API https://web-seminar-controller-polyester.trycloudflare.com

## Quick start

```bash
brew install tesseract   # macOS — optional if using Gemini only
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # set GEMINI_API_KEY; optional VEHICLE_LOOKUP_*
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- **All-flows test UI:** http://localhost:8000/
- Vehicle-only harness: http://localhost:8000/vehicles
- Tyre-only harness: http://localhost:8000/tyres
- OpenAPI: http://localhost:8000/docs

## API (summary)

| Method | Path | Notes |
|--------|------|--------|
| POST | `/api/vehicles` | Plate photo + optional `plate` → full vehicle + **4 tyre stubs** |
| GET | `/api/vehicles` | List vehicles (+ report filters / `latestReport`) |
| GET | `/api/vehicles/{id}` | Vehicle + `hasReport` / `reportGenerated` / `latestReport` |
| DELETE | `/api/vehicles/{id}` | Delete vehicle + tyres + reports |
| GET | `/api/vehicles/{id}/reports` | List reports for a vehicle |
| GET | `/api/vehicles/{id}/tyres` | All tyres for the vehicle |
| POST | `/api/vehicles/{id}/tyres/analyze` | Form `tyreId` + sidewall `file` |
| GET | `/api/vehicles/{id}/tyres/{tyreId}` | Tyre record |
| POST | `/api/vehicles/{id}/reports/video` | Upload video (analyze only) |
| POST | `/api/vehicles/{id}/reports/{reportId}` | Build PDF + email when `canGenerateReport` |
| GET | `/api/vehicles/{id}/reports/{reportId}` | Status (`canGenerateReport`, `videoUrl`, …) |
| GET | `/api/vehicles/{id}/reports/{reportId}/pdf` | Download PDF when ready |
| GET | `/api/vehicles/{id}/reports/{reportId}/video` | Play inspection / 360 video |
| GET | `/api/health` | Liveness |

```bash
curl -X POST http://localhost:8000/api/vehicles \
  -F "file=@plate.jpg" -F "plate=1234ABC"

curl -X POST http://localhost:8000/api/vehicles/<vehicleId>/tyres/analyze \
  -F "file=@sidewall.jpg" -F "tyreId=<id-from-vehicle.tires>"

curl http://localhost:8000/api/vehicles/<vehicleId>/tyres
curl http://localhost:8000/api/vehicles/<vehicleId>/tyres/<tyreId>

# Analyze only, then generate PDF:
curl -X POST http://localhost:8000/api/vehicles/<vehicleId>/reports/video \
  -F "file=@walkaround.mp4"
# poll GET …/reports/{reportId} until canGenerateReport=true / status=analyzed
curl -X POST http://localhost:8000/api/vehicles/<vehicleId>/reports/<reportId>
```

Requires `ffmpeg` on the host. PDF email uses **Resend** free SMTP/API (100/day):
create a key at https://resend.com/api-keys (sign up with the same address as
`REPORT_EMAIL_TO`), set `RESEND_API_KEY=re_…` in `.env`.

Generate (`POST …/reports/{reportId}`) sends a **Rodi-branded HTML** email (same yellow/charcoal
look as the PDF: summary chips, findings, transcript) with the PDF attached, plus a plain-text
fallback. See [api/reports.md](https://github.com/arnaugarcia/rodi-vision-docs/blob/main/api/reports.md#email-generate-step).

## Layout

```
app/modules/vehicles/   # domain · application · ports · adapters · api
app/modules/tyres/      # domain · application · ports · adapters · api
app/modules/reports/    # Whisper · PDF · branded email · R2/S3
app/shared/             # imaging, health, sqlite, paths
```

## Env

See `.env.example` — `GEMINI_API_KEY`, `VEHICLE_LOOKUP_*`, Whisper (`WHISPER_MODEL`),
`REPORT_EMAIL_TO`, `SMTP_*`, `RODI_DATA_DIR` (default `./data`), `LOG_LEVEL`.

## Confidentiality

Do not commit Rodi workshop images, customer data, or API credentials.
Private samples: `samples/private/` (gitignored).
