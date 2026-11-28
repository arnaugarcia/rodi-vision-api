from __future__ import annotations

import json
from threading import Lock

from app.modules.tyres.adapters.sqlite_tyre_repository import SqliteTyreRepository
from app.modules.tyres.domain.tyre import DEFAULT_POSITIONS
from app.modules.vehicles.domain.vehicle import Vehicle, VehicleTireSlot
from app.shared.db import connect, ensure_schema
from app.shared.paths import images_dir


class SqliteVehicleRepository:
    def __init__(self, tyre_repo: SqliteTyreRepository | None = None) -> None:
        self._lock = Lock()
        self._tyres = tyre_repo or SqliteTyreRepository()
        ensure_schema()

    def store_image(self, vehicle_id: str, image_bytes: bytes, suffix: str) -> str:
        safe = suffix if suffix.startswith(".") else f".{suffix}"
        if safe.lower() == ".jpeg":
            safe = ".jpg"
        absolute = images_dir() / f"{vehicle_id}{safe}"
        absolute.write_bytes(image_bytes)
        return f"images/{vehicle_id}{safe}"

    def save(self, vehicle: Vehicle) -> None:
        with self._lock:
            with connect() as conn:
                conn.execute(
                    """
                    INSERT INTO vehicles (id, plate, brand, vin, image_path, raw_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        plate = excluded.plate,
                        brand = excluded.brand,
                        vin = excluded.vin,
                        image_path = excluded.image_path,
                        raw_json = excluded.raw_json
                    """,
                    (
                        vehicle.id,
                        vehicle.plate,
                        vehicle.attrs.get("brand"),
                        vehicle.attrs.get("vin"),
                        vehicle.image_path,
                        json.dumps(vehicle.attrs),
                        vehicle.created_at,
                    ),
                )
                conn.commit()

    def get(self, vehicle_id: str) -> Vehicle | None:
        with self._lock:
            with connect() as conn:
                row = conn.execute(
                    "SELECT * FROM vehicles WHERE id = ?", (vehicle_id,)
                ).fetchone()
        if row is None:
            return None
        return self._hydrate(row)

    def list_all(self) -> list[Vehicle]:
        with self._lock:
            with connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM vehicles ORDER BY created_at DESC"
                ).fetchall()
        return [self._hydrate(row) for row in rows]

    def _hydrate(self, row) -> Vehicle:
        attrs = json.loads(row["raw_json"])
        vehicle = Vehicle(
            id=row["id"],
            plate=row["plate"],
            attrs=attrs,
            image_path=row["image_path"],
            created_at=row["created_at"],
            tires=[],
        )
        tyres = self._tyres.list_by_vehicle(vehicle.id)
        order = {p.value: i for i, p in enumerate(DEFAULT_POSITIONS)}
        tyres.sort(key=lambda t: order.get(t.position.value, 99))
        vehicle.tires = [VehicleTireSlot.from_tyre(t) for t in tyres]
        return vehicle
