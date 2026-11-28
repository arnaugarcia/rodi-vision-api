from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from app.modules.tyres.domain.analysis import TyreAnalysis, merge_tyre


class TyrePosition(str, Enum):
    FRONT_LEFT = "FRONT_LEFT"
    FRONT_RIGHT = "FRONT_RIGHT"
    REAR_LEFT = "REAR_LEFT"
    REAR_RIGHT = "REAR_RIGHT"
    SPARE = "SPARE"


DEFAULT_POSITIONS: tuple[TyrePosition, ...] = (
    TyrePosition.FRONT_LEFT,
    TyrePosition.FRONT_RIGHT,
    TyrePosition.REAR_LEFT,
    TyrePosition.REAR_RIGHT,
)


@dataclass
class Tyre:
    id: str
    vehicle_id: str
    position: TyrePosition
    analysis: TyreAnalysis
    created_at: str
    updated_at: str

    @classmethod
    def stub(cls, *, vehicle_id: str, position: TyrePosition) -> Tyre:
        now = datetime.now(timezone.utc).isoformat()
        return cls(
            id=str(uuid4()),
            vehicle_id=vehicle_id,
            position=position,
            analysis=TyreAnalysis(),
            created_at=now,
            updated_at=now,
        )

    def merge_analysis(self, incoming: TyreAnalysis) -> None:
        self.analysis = merge_tyre(self.analysis, incoming)
        self.updated_at = datetime.now(timezone.utc).isoformat()
