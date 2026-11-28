# Rodi Vision API

HackEPS 2026 backend for Rodi Motor Services — modular vehicle inspection API.

**Tyres module is implemented.** Vehicles / 360° damage is a stub for later.

## Setup

### Local (venv)

```bash
# System OCR dependency
brew install tesseract   # macOS
# apt install tesseract-ocr   # Debian/Ubuntu

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Vision providers (hexagonal)

Adapters behind one port — switch per request or via env:

| Provider | Cost | Env |
|----------|------|-----|
| `gemini` (default) | Free AI Studio quota | `GEMINI_API_KEY` |
| `tesseract` | Free/local | system Tesseract |

```bash
# form field on analyze
-F "provider=gemini"
# or default:
TYRE_VISION_PROVIDER=gemini
```

`GET /api/tyres/providers` lists availability. Test UI has a provider dropdown.

### Docker (Alpine image)

```bash
cp .env.example .env   # set GEMINI_API_KEY
docker compose up --build
# or:
docker build --platform linux/amd64 -t rodi-vision-api .
docker run --rm -p 8000:8000 -e GEMINI_API_KEY -e TYRE_VISION_PROVIDER=gemini rodi-vision-api
```

### Clouding VPS (Alpine Linux)

On the VPS:

```bash
# install Docker (Alpine)
apk update
apk add docker docker-compose git
service docker start
rc-update add docker default

# get the code
git clone https://github.com/arnaugarcia/rodi-vision-api.git
cd rodi-vision-api

docker compose up -d --build
```

Open `http://YOUR_VPS_IP:8000/` (test UI) or `/docs`.  
In Clouding firewall / security group, allow inbound **TCP 8000** (or put Caddy/nginx on 80/443 for HTTPS — needed for phone camera).

- Test UI: http://localhost:8000/
- OpenAPI docs: http://localhost:8000/docs

## Layout

```
app/
  main.py                 # app factory, CORS
  shared/                 # cross-module only
    health.py
    imaging.py
    scan_store.py
  modules/
    tyres/                # implemented
      router.py           # public HTTP
      models.py           # public API models
      _ocr.py             # private
      _parser.py          # private
      _merge.py           # private
    vehicles/             # stub — 360° / damage later
      router.py
```

Private modules are prefixed with `_`. Do not import them from other domains.

## API

| Method | Path | Notes |
|--------|------|--------|
| GET | `/api/health` | Liveness |
| POST | `/api/tyres/analyze` | Sidewall photo → structured tyre JSON |

Vehicles router is mounted empty for future 360° / damage routes.

### `POST /api/tyres/analyze`

Multipart form field: `file` (image only).

Optional header: `X-Tyre-Scan-Id` — continue an incomplete multi-photo scan.

Response body (always):

```json
{
  "data": {
    "brand": null,
    "model": null,
    "width": 225,
    "aspectRatio": null,
    "construction": null,
    "rimDiameter": null,
    "loadIndex": null,
    "speedIndex": null,
    "dot": null,
    "treadDepth": { "inner": null, "center": null, "outer": null },
    "recommendations": []
  },
  "missing": ["aspectRatio", "construction", "rimDiameter"]
}
```

- `missing` uses enum values: `width` | `aspectRatio` | `construction` | `rimDiameter`
- **202** + `X-Tyre-Scan-Id` when `missing` is non-empty (send more photos of the same tyre)
- **200** + same header when size fields are complete (`missing: []`)
- **404** if the scan id is unknown
- **503** if Tesseract is not installed

CORS exposes `X-Tyre-Scan-Id` for browser/mobile clients.

### Frontend flow (Raimon)

1. `POST` photo without header.
2. Read `X-Tyre-Scan-Id` and body `data` / `missing`.
3. If status is **202**, show progress from `data` and capture another photo with the same header.
4. Stop when status is **200** (`missing` is `[]`).

```bash
curl -i -X POST http://localhost:8000/api/tyres/analyze \
  -F "file=@sidewall.jpg"

curl -i -X POST http://localhost:8000/api/tyres/analyze \
  -H "X-Tyre-Scan-Id: <id-from-previous-response>" \
  -F "file=@sidewall_more.jpg"
```

## Confidentiality

Do **not** commit Rodi workshop images, customer data, or API credentials. Put private samples under `samples/private/` (gitignored).

## Roadmap

- Vehicles module: 360° damage detection / localization
- Tread depth estimation
- Consolidated inspection report
