from __future__ import annotations

import sqlite3
from threading import Lock

from app.shared.paths import sqlite_path

_lock = Lock()
_initialized = False


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(sqlite_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_schema() -> None:
    global _initialized
    with _lock:
        if _initialized:
            return
        with connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS vehicles (
                    id TEXT PRIMARY KEY,
                    plate TEXT NOT NULL,
                    brand TEXT,
                    vin TEXT,
                    image_path TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_vehicles_plate ON vehicles(plate);

                CREATE TABLE IF NOT EXISTS tyres (
                    id TEXT PRIMARY KEY,
                    vehicle_id TEXT NOT NULL,
                    position TEXT NOT NULL,
                    analysis_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(vehicle_id, position),
                    FOREIGN KEY(vehicle_id) REFERENCES vehicles(id)
                );
                CREATE INDEX IF NOT EXISTS idx_tyres_vehicle ON tyres(vehicle_id);

                CREATE TABLE IF NOT EXISTS lookup_cache (
                    plate TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    cached_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    vehicle_id TEXT,
                    video_path TEXT NOT NULL,
                    transcript TEXT,
                    segments_json TEXT NOT NULL,
                    findings_json TEXT NOT NULL,
                    kilometers INTEGER,
                    extras_json TEXT NOT NULL,
                    pdf_path TEXT,
                    email_to TEXT,
                    email_sent INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            conn.commit()
        _initialized = True
