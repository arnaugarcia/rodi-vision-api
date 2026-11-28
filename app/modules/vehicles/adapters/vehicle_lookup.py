from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from app.modules.vehicles.domain.plate import normalize_plate
from app.shared.db import connect, ensure_schema

_MOCK: dict[str, dict[str, Any]] = {
    "1234ABC": {
        "plate": "1234ABC",
        "country": "ES",
        "brand": "SEAT",
        "model": "Leon",
        "modelEn": "Leon",
        "version": "1.5 TSI FR",
        "firstRegistrationDate": "2019-03-15",
        "fuelType": "Petrol",
        "powerHP": "150",
        "powerKW": "110",
        "vin": "VSSZZZ5FZKR123456",
        "gearboxType": "Manual",
        "vehicleType": "Passenger Car",
    },
    "0000BBB": {
        "plate": "0000BBB",
        "country": "ES",
        "brand": "Volkswagen",
        "model": "Golf",
        "version": "1.6 TDI",
        "firstRegistrationDate": "2015-06-01",
        "fuelType": "Diesel",
        "powerHP": "110",
        "vin": None,
        "gearboxType": "Manual",
    },
}


class MockVehicleLookup:
    name = "mock"

    def available(self) -> bool:
        return True

    def lookup(self, plate: str) -> dict[str, Any]:
        key = normalize_plate(plate)
        if key in _MOCK:
            return dict(_MOCK[key])
        return {"plate": key, "brand": "Unknown", "model": "Unknown"}


class HttpVehicleLookup:
    name = "http"

    def available(self) -> bool:
        return bool(os.getenv("VEHICLE_LOOKUP_API_KEY", "").strip())

    def lookup(self, plate: str) -> dict[str, Any]:
        api_key = os.getenv("VEHICLE_LOOKUP_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("VEHICLE_LOOKUP_API_KEY is not set")

        base = (
            os.getenv(
                "VEHICLE_LOOKUP_URL",
                "https://api.apivehiculo.com/v1/vehicles/lookup",
            ).strip()
            or "https://api.apivehiculo.com/v1/vehicles/lookup"
        )
        country = os.getenv("VEHICLE_LOOKUP_COUNTRY", "ES").strip() or "ES"
        key = normalize_plate(plate)
        query = urllib.parse.urlencode({"plate": key, "country": country})
        url = f"{base}?{query}" if "?" not in base else f"{base}&{query}"
        request = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
                "User-Agent": "rodi-vision-api/0.3",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            if exc.code == 404:
                raise LookupError(f"No vehicle found for plate {key}") from exc
            raise RuntimeError(
                f"Vehicle lookup API failed ({exc.code}): {body[:300]}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Vehicle lookup API unreachable: {exc}") from exc

        return map_apivehiculo_payload(key, payload)


class CachedVehicleLookup:
    """Decorator: SQLite plate cache in front of an inner lookup port."""

    name = "cache"

    def __init__(self, inner) -> None:
        self._inner = inner
        ensure_schema()

    def available(self) -> bool:
        return self._inner.available()

    def lookup(self, plate: str) -> dict[str, Any]:
        key = normalize_plate(plate)
        cached = _cache_get(key)
        if cached is not None:
            return cached
        data = self._inner.lookup(key)
        if not _is_unknown(data):
            _cache_put(key, self._inner.name, data)
        return data


def resolve_lookup_provider():
    configured = (
        os.getenv("VEHICLE_LOOKUP_PROVIDER", "mock").strip().lower() or "mock"
    )
    if configured == "http":
        inner = HttpVehicleLookup()
        if not inner.available():
            raise RuntimeError(
                "VEHICLE_LOOKUP_API_KEY is not set (or use VEHICLE_LOOKUP_PROVIDER=mock)"
            )
        return CachedVehicleLookup(inner)
    return CachedVehicleLookup(MockVehicleLookup())


def map_apivehiculo_payload(plate: str, payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    if not isinstance(data, dict):
        data = {}
    # Pass through known fields; drop blank noise and homologated tires list.
    out: dict[str, Any] = {"plate": plate}
    skip = {"tires", "tyres", "neumaticos"}
    for key, value in data.items():
        if key in skip:
            continue
        if _is_blank(value):
            continue
        out[key] = value
    if "brand" not in out and data.get("make"):
        out["brand"] = data["make"]
    out["plate"] = plate
    return out


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _is_unknown(data: dict[str, Any]) -> bool:
    brand = str(data.get("brand") or "").strip().lower()
    model = str(data.get("model") or "").strip().lower()
    return brand in {"", "unknown"} and model in {"", "unknown"}


def _cache_ttl_hours() -> int:
    raw = os.getenv("VEHICLE_LOOKUP_CACHE_TTL_HOURS", "").strip()
    if not raw:
        return 24 * 30
    try:
        return max(0, int(raw))
    except ValueError:
        return 24 * 30


def _cache_get(plate: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT raw_json, cached_at FROM lookup_cache WHERE plate = ?",
            (plate,),
        ).fetchone()
    if row is None:
        return None
    try:
        cached_at = datetime.fromisoformat(row["cached_at"])
    except ValueError:
        return None
    if cached_at.tzinfo is None:
        cached_at = cached_at.replace(tzinfo=timezone.utc)
    ttl = _cache_ttl_hours()
    if ttl > 0 and datetime.now(timezone.utc) - cached_at > timedelta(hours=ttl):
        return None
    try:
        return json.loads(row["raw_json"])
    except json.JSONDecodeError:
        return None


def _cache_put(plate: str, provider: str, data: dict[str, Any]) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO lookup_cache (plate, provider, raw_json, cached_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(plate) DO UPDATE SET
                provider = excluded.provider,
                raw_json = excluded.raw_json,
                cached_at = excluded.cached_at
            """,
            (
                plate,
                provider,
                json.dumps(data),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
