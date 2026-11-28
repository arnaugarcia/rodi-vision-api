from __future__ import annotations

from threading import Lock
from typing import Generic, TypeVar
from uuid import uuid4

T = TypeVar("T")


class InMemoryScanStore(Generic[T]):
    """Thread-safe in-memory store for multi-image scan sessions."""

    def __init__(self) -> None:
        self._items: dict[str, T] = {}
        self._lock = Lock()

    def create(self, value: T) -> str:
        scan_id = str(uuid4())
        with self._lock:
            self._items[scan_id] = value
        return scan_id

    def get(self, scan_id: str) -> T | None:
        with self._lock:
            return self._items.get(scan_id)

    def put(self, scan_id: str, value: T) -> None:
        with self._lock:
            self._items[scan_id] = value
