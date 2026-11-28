from __future__ import annotations

import json
from threading import Lock

from app.modules.tyres.domain.analysis import TyreAnalysis
from app.modules.tyres.domain.tyre import DEFAULT_POSITIONS, Tyre, TyrePosition
from app.shared.db import connect, ensure_schema


class SqliteTyreRepository:
    def __init__(self) -> None:
        self._lock = Lock()
        ensure_schema()

    def get(self, tyre_id: str) -> Tyre | None:
        with self._lock:
            with connect() as conn:
                row = conn.execute(
                    "SELECT * FROM tyres WHERE id = ?", (tyre_id,)
                ).fetchone()
        return _row_to_tyre(row) if row else None

    def save(self, tyre: Tyre) -> None:
        with self._lock:
            with connect() as conn:
                conn.execute(
                    """
                    INSERT INTO tyres (id, vehicle_id, position, analysis_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        analysis_json = excluded.analysis_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        tyre.id,
                        tyre.vehicle_id,
                        tyre.position.value,
                        json.dumps(tyre.analysis.to_dict()),
                        tyre.created_at,
                        tyre.updated_at,
                    ),
                )
                conn.commit()

    def list_by_vehicle(self, vehicle_id: str) -> list[Tyre]:
        with self._lock:
            with connect() as conn:
                rows = conn.execute(
                    """
                    SELECT * FROM tyres
                    WHERE vehicle_id = ?
                    ORDER BY position
                    """,
                    (vehicle_id,),
                ).fetchall()
        return [_row_to_tyre(row) for row in rows]

    def create_stubs(
        self, vehicle_id: str, positions: list[TyrePosition] | None = None
    ) -> list[Tyre]:
        chosen = list(positions or DEFAULT_POSITIONS)
        stubs = [Tyre.stub(vehicle_id=vehicle_id, position=pos) for pos in chosen]
        with self._lock:
            with connect() as conn:
                for tyre in stubs:
                    conn.execute(
                        """
                        INSERT INTO tyres (id, vehicle_id, position, analysis_json, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            tyre.id,
                            tyre.vehicle_id,
                            tyre.position.value,
                            json.dumps(tyre.analysis.to_dict()),
                            tyre.created_at,
                            tyre.updated_at,
                        ),
                    )
                conn.commit()
        return stubs


def _row_to_tyre(row) -> Tyre:
    return Tyre(
        id=row["id"],
        vehicle_id=row["vehicle_id"],
        position=TyrePosition(row["position"]),
        analysis=TyreAnalysis.from_dict(json.loads(row["analysis_json"])),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
