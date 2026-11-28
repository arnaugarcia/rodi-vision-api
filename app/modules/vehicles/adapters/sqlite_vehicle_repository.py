from __future__ import annotations

import json
import logging
import shutil
from threading import Lock

from app.modules.tyres.adapters.sqlite_tyre_repository import SqliteTyreRepository
from app.modules.tyres.domain.tyre import DEFAULT_POSITIONS
from app.modules.vehicles.domain.vehicle import Vehicle, VehicleTireSlot
from app.shared.db import connect, ensure_schema
from app.shared.paths import data_dir, images_dir

logger = logging.getLogger("rodi.vehicles.repo")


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

    def delete(self, vehicle_id: str) -> bool:
        image_path: str | None = None
        report_ids: list[str] = []
        with self._lock:
            with connect() as conn:
                row = conn.execute(
                    "SELECT image_path FROM vehicles WHERE id = ?",
                    (vehicle_id,),
                ).fetchone()
                if row is None:
                    return False
                image_path = row["image_path"]
                report_ids = [
                    r["id"]
                    for r in conn.execute(
                        "SELECT id FROM reports WHERE vehicle_id = ?",
                        (vehicle_id,),
                    ).fetchall()
                ]
                conn.execute("DELETE FROM tyres WHERE vehicle_id = ?", (vehicle_id,))
                conn.execute("DELETE FROM reports WHERE vehicle_id = ?", (vehicle_id,))
                conn.execute("DELETE FROM vehicles WHERE id = ?", (vehicle_id,))
                conn.commit()

        self._cleanup_files(vehicle_id, image_path=image_path, report_ids=report_ids)
        return True

    def _cleanup_files(
        self,
        vehicle_id: str,
        *,
        image_path: str | None,
        report_ids: list[str],
    ) -> None:
        try:
            if image_path:
                candidate = data_dir() / image_path
                if candidate.is_file():
                    candidate.unlink()
            # Fallback naming used by store_image
            for path in images_dir().glob(f"{vehicle_id}.*"):
                if path.is_file():
                    path.unlink()
            for report_id in report_ids:
                folder = data_dir() / "reports" / report_id
                if folder.is_dir():
                    shutil.rmtree(folder, ignore_errors=True)
        except Exception:  # noqa: BLE001
            logger.exception(
                "Best-effort media cleanup failed vehicle_id=%s", vehicle_id
            )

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
