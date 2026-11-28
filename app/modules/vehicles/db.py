from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

from app.modules.vehicles._plate import normalize_plate
from app.modules.vehicles.models import VehicleInfo

_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_DATA_DIR = _ROOT / "data" / "vehicles"
_DEFAULT_CACHE_TTL_HOURS = 24 * 30  # 30 days


@dataclass(frozen=True)
class VehicleRow:
    id: str
    vehicle: VehicleInfo
    image_path: str
    ocr_text: str | None
    ocr_provider: str | None
    lookup_provider: str
    created_at: str


@dataclass(frozen=True)
class LookupCacheHit:
    vehicle: VehicleInfo
    provider: str
    cached_at: str


class VehicleStore:
    """SQLite-backed local store for registered vehicles + plate lookup cache."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._data_dir = data_dir or _resolve_data_dir()
        self._images_dir = self._data_dir / "images"
        self._db_path = self._data_dir / "vehicles.db"
        self._lock = Lock()
        self._ensure()

    @property
    def images_dir(self) -> Path:
        return self._images_dir

    def save(
        self,
        *,
        vehicle: VehicleInfo,
        image_bytes: bytes,
        image_suffix: str,
        ocr_text: str | None,
        ocr_provider: str | None,
        lookup_provider: str,
    ) -> VehicleRow:
        vehicle_id = str(uuid4())
        suffix = image_suffix if image_suffix.startswith(".") else f".{image_suffix}"
        relative_image = f"images/{vehicle_id}{suffix}"
        absolute_image = self._data_dir / relative_image
        created_at = datetime.now(timezone.utc).isoformat()

        with self._lock:
            absolute_image.write_bytes(image_bytes)
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO vehicles (
                        id, plate, make, model, version, year, fuel, power_cv, vin,
                        tyre_size, image_path, ocr_text, ocr_provider, lookup_provider,
                        raw_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        vehicle_id,
                        vehicle.plate,
                        vehicle.make,
                        vehicle.model,
                        vehicle.version,
                        vehicle.year,
                        vehicle.fuel,
                        vehicle.power_cv,
                        vehicle.vin,
                        vehicle.tyre_size,
                        relative_image,
                        ocr_text,
                        ocr_provider,
                        lookup_provider,
                        vehicle.model_dump_json(by_alias=True),
                        created_at,
                    ),
                )
                conn.commit()

        return VehicleRow(
            id=vehicle_id,
            vehicle=vehicle,
            image_path=relative_image,
            ocr_text=ocr_text,
            ocr_provider=ocr_provider,
            lookup_provider=lookup_provider,
            created_at=created_at,
        )

    def get(self, vehicle_id: str) -> VehicleRow | None:
        with self._lock:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT * FROM vehicles WHERE id = ?",
                    (vehicle_id,),
                ).fetchone()
        return _row_to_record(row) if row else None

    def get_by_plate(self, plate: str) -> VehicleRow | None:
        with self._lock:
            with self._connect() as conn:
                row = conn.execute(
                    """
                    SELECT * FROM vehicles
                    WHERE plate = ?
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (plate,),
                ).fetchone()
        return _row_to_record(row) if row else None

    def get_lookup_cache(self, plate: str) -> LookupCacheHit | None:
        """Return a non-expired plate → vehicle cache entry, if any."""
        key = normalize_plate(plate)
        ttl_hours = _cache_ttl_hours()
        with self._lock:
            with self._connect() as conn:
                row = conn.execute(
                    """
                    SELECT plate, provider, raw_json, cached_at
                    FROM lookup_cache
                    WHERE plate = ?
                    """,
                    (key,),
                ).fetchone()
        if row is None:
            return None

        cached_at = _parse_iso(row["cached_at"])
        if cached_at is None:
            return None
        if ttl_hours > 0:
            age = datetime.now(timezone.utc) - cached_at
            if age > timedelta(hours=ttl_hours):
                return None

        try:
            vehicle = VehicleInfo.model_validate_json(row["raw_json"])
        except Exception:
            return None
        return LookupCacheHit(
            vehicle=vehicle.model_copy(update={"plate": key}),
            provider=row["provider"],
            cached_at=row["cached_at"],
        )

    def put_lookup_cache(
        self,
        *,
        plate: str,
        vehicle: VehicleInfo,
        provider: str,
    ) -> None:
        """Upsert plate lookup result so later registers skip the remote API."""
        key = normalize_plate(plate)
        cached_at = datetime.now(timezone.utc).isoformat()
        payload = vehicle.model_copy(update={"plate": key})
        with self._lock:
            with self._connect() as conn:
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
                        key,
                        provider,
                        payload.model_dump_json(by_alias=True),
                        cached_at,
                    ),
                )
                conn.commit()

    def _ensure(self) -> None:
        self._images_dir.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS vehicles (
                    id TEXT PRIMARY KEY,
                    plate TEXT NOT NULL,
                    make TEXT,
                    model TEXT,
                    version TEXT,
                    year INTEGER,
                    fuel TEXT,
                    power_cv INTEGER,
                    vin TEXT,
                    tyre_size TEXT,
                    image_path TEXT NOT NULL,
                    ocr_text TEXT,
                    ocr_provider TEXT,
                    lookup_provider TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_vehicles_plate ON vehicles(plate)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS lookup_cache (
                    plate TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    cached_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn


def _resolve_data_dir() -> Path:
    raw = os.getenv("VEHICLE_DATA_DIR", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return _DEFAULT_DATA_DIR


def _cache_ttl_hours() -> int:
    """Hours before a cached plate lookup expires. 0 = never expire."""
    raw = os.getenv("VEHICLE_LOOKUP_CACHE_TTL_HOURS", "").strip()
    if not raw:
        return _DEFAULT_CACHE_TTL_HOURS
    try:
        value = int(raw)
    except ValueError:
        return _DEFAULT_CACHE_TTL_HOURS
    return max(0, value)


def _parse_iso(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _row_to_record(row: sqlite3.Row) -> VehicleRow:
    raw = row["raw_json"]
    try:
        vehicle = VehicleInfo.model_validate_json(raw)
    except Exception:
        vehicle = VehicleInfo(
            plate=row["plate"],
            make=row["make"],
            model=row["model"],
            version=row["version"],
            year=row["year"],
            fuel=row["fuel"],
            powerCv=row["power_cv"],
            vin=row["vin"],
            tyreSize=row["tyre_size"],
        )
    return VehicleRow(
        id=row["id"],
        vehicle=vehicle,
        image_path=row["image_path"],
        ocr_text=row["ocr_text"],
        ocr_provider=row["ocr_provider"],
        lookup_provider=row["lookup_provider"],
        created_at=row["created_at"],
    )
