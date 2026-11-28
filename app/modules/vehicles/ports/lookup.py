from __future__ import annotations

from typing import Any, Protocol


class VehicleLookupPort(Protocol):
    name: str

    def available(self) -> bool: ...

    def lookup(self, plate: str) -> dict[str, Any]:
        """Return vehicle tech attrs (APIVehiculo-shaped dict, without public tires)."""
