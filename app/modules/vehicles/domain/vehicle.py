from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.modules.tyres.domain.tyre import Tyre, TyrePosition


@dataclass
class VehicleTireSlot:
    """Fitted tyre slot returned on the vehicle API (joined from tyre aggregate)."""

    tyre_id: str
    position: TyrePosition
    name: str | None = None
    width: int | None = None
    height: int | None = None
    diameter: int | None = None
    load_index: int | None = None
    speed_index: str | None = None

    @classmethod
    def from_tyre(cls, tyre: Tyre) -> VehicleTireSlot:
        analysis = tyre.analysis
        name = None
        if analysis.width and analysis.aspect_ratio and analysis.rim_diameter:
            construction = analysis.construction or "R"
            name = f"{analysis.width}/{analysis.aspect_ratio}{construction}{analysis.rim_diameter}"
        return cls(
            tyre_id=tyre.id,
            position=tyre.position,
            name=name,
            width=analysis.width,
            height=analysis.aspect_ratio,
            diameter=analysis.rim_diameter,
            load_index=analysis.load_index,
            speed_index=analysis.speed_index,
        )


@dataclass
class Vehicle:
    id: str
    plate: str
    attrs: dict[str, Any]
    image_path: str
    created_at: str
    tires: list[VehicleTireSlot] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        plate: str,
        attrs: dict[str, Any],
        image_path: str,
    ) -> Vehicle:
        cleaned = {k: v for k, v in attrs.items() if not _is_blank(v)}
        cleaned["plate"] = plate
        # Never expose plate-API homologated catalog on the public vehicle.
        cleaned.pop("tires", None)
        return cls(
            id=str(uuid4()),
            plate=plate,
            attrs=cleaned,
            image_path=image_path,
            created_at=datetime.now(timezone.utc).isoformat(),
            tires=[],
        )

    def to_public_dict(self) -> dict[str, Any]:
        payload = dict(self.attrs)
        payload["plate"] = self.plate
        payload["tires"] = [
            {
                "tyreId": slot.tyre_id,
                "position": slot.position.value,
                "name": slot.name,
                "width": slot.width,
                "height": slot.height,
                "diameter": slot.diameter,
                "loadIndex": slot.load_index,
                "speedIndex": slot.speed_index,
            }
            for slot in self.tires
        ]
        return payload


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False
