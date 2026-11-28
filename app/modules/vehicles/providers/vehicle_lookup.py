from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from app.modules.vehicles._plate import normalize_plate
from app.modules.vehicles.models import VehicleInfo

# Demo plates for offline / hackathon demos when no external API key is set.
_MOCK_CATALOG: dict[str, VehicleInfo] = {
    "1234ABC": VehicleInfo(
        plate="1234ABC",
        make="SEAT",
        model="Leon",
        version="1.5 TSI FR",
        year=2019,
        fuel="Petrol",
        powerCv=150,
        vin="VSSZZZ5FZKR123456",
        tyreSize="225/45R17",
    ),
    "0000BBB": VehicleInfo(
        plate="0000BBB",
        make="Volkswagen",
        model="Golf",
        version="1.6 TDI",
        year=2015,
        fuel="Diesel",
        powerCv=110,
        vin=None,
        tyreSize="205/55R16",
    ),
}


class MockVehicleLookup:
    """Local catalog — always available for demos without an API key."""

    name = "mock"

    def available(self) -> bool:
        return True

    def lookup(self, plate: str) -> VehicleInfo:
        key = normalize_plate(plate)
        if key in _MOCK_CATALOG:
            return _MOCK_CATALOG[key]
        # Graceful demo fallback so registration still works for any plate.
        return VehicleInfo(
            plate=key,
            make="Unknown",
            model="Unknown",
            version=None,
            year=None,
            fuel=None,
            powerCv=None,
            vin=None,
            tyreSize=None,
        )


class HttpVehicleLookup:
    """HTTP plate lookup (APIVehículo-compatible by default).

    Env:
      VEHICLE_LOOKUP_URL   default https://api.apivehiculo.com/v1/vehicles/lookup
      VEHICLE_LOOKUP_API_KEY  Bearer token (required for this adapter)
      VEHICLE_LOOKUP_COUNTRY  default ES
    """

    name = "http"

    def available(self) -> bool:
        return bool(os.getenv("VEHICLE_LOOKUP_API_KEY", "").strip())

    def lookup(self, plate: str) -> VehicleInfo:
        api_key = os.getenv("VEHICLE_LOOKUP_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError(
                "VEHICLE_LOOKUP_API_KEY is not set. "
                "Use VEHICLE_LOOKUP_PROVIDER=mock for offline demos."
            )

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
                "User-Agent": "rodi-vision-api/0.2",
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

        return _map_http_payload(key, payload)


def _map_http_payload(plate: str, payload: dict[str, Any]) -> VehicleInfo:
    """Map common plate-API shapes (APIVehículo + generic aliases) into VehicleInfo."""
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    if not isinstance(data, dict):
        data = {}

    make = _first_str(data, "make", "brand", "marca")
    model = _first_str(data, "model", "modelo")
    version = _first_str(data, "version", "trim", "variant", "versionName")
    fuel = _first_str(data, "fuel", "fuelType", "combustible")
    vin = _first_str(data, "vin", "chassis", "bastidor")
    tyre = _first_str(
        data,
        "tyreSize",
        "tireSize",
        "tyre",
        "neumatico",
        "tyres",
    )
    year = _first_int(data, "year", "registrationYear", "firstRegistrationYear", "ano")
    power = _first_int(data, "powerCv", "power_cv", "cv", "horsePower", "potencia")

    # Nested tyre measure objects
    if tyre is None:
        tyres = data.get("tyres") or data.get("neumaticos")
        if isinstance(tyres, list) and tyres:
            first = tyres[0]
            if isinstance(first, dict):
                tyre = _first_str(first, "size", "measure", "medida")
            elif isinstance(first, str):
                tyre = first
        elif isinstance(tyres, str):
            tyre = tyres

    return VehicleInfo(
        plate=plate,
        make=make,
        model=model,
        version=version,
        year=year,
        fuel=fuel,
        powerCv=power,
        vin=vin,
        tyreSize=tyre,
    )


def _first_str(data: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _first_int(data: dict[str, Any], *keys: str) -> int | None:
    for key in keys:
        value = data.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value)
        if isinstance(value, str) and value.strip().isdigit():
            return int(value.strip())
    return None
