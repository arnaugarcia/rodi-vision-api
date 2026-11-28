from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class MissingField(str, Enum):
    WIDTH = "width"
    ASPECT_RATIO = "aspectRatio"
    CONSTRUCTION = "construction"
    RIM_DIAMETER = "rimDiameter"


@dataclass
class DotCode:
    week: int | None = None
    year: int | None = None


@dataclass
class TreadDepth:
    inner: float | None = None
    center: float | None = None
    outer: float | None = None


@dataclass
class TyreAnalysis:
    brand: str | None = None
    model: str | None = None
    width: int | None = None
    aspect_ratio: int | None = None
    construction: str | None = None
    rim_diameter: int | None = None
    load_index: int | None = None
    speed_index: str | None = None
    dot: DotCode | None = None
    tread_depth: TreadDepth = field(default_factory=TreadDepth)
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "brand": self.brand,
            "model": self.model,
            "width": self.width,
            "aspectRatio": self.aspect_ratio,
            "construction": self.construction,
            "rimDiameter": self.rim_diameter,
            "loadIndex": self.load_index,
            "speedIndex": self.speed_index,
            "dot": (
                None
                if self.dot is None
                else {"week": self.dot.week, "year": self.dot.year}
            ),
            "treadDepth": {
                "inner": self.tread_depth.inner,
                "center": self.tread_depth.center,
                "outer": self.tread_depth.outer,
            },
            "recommendations": list(self.recommendations),
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> TyreAnalysis:
        if not data:
            return cls()
        dot_raw = data.get("dot")
        tread_raw = data.get("treadDepth") or data.get("tread_depth") or {}
        return cls(
            brand=data.get("brand"),
            model=data.get("model"),
            width=data.get("width"),
            aspect_ratio=data.get("aspectRatio", data.get("aspect_ratio")),
            construction=data.get("construction"),
            rim_diameter=data.get("rimDiameter", data.get("rim_diameter")),
            load_index=data.get("loadIndex", data.get("load_index")),
            speed_index=data.get("speedIndex", data.get("speed_index")),
            dot=(
                None
                if not isinstance(dot_raw, dict)
                else DotCode(week=dot_raw.get("week"), year=dot_raw.get("year"))
            ),
            tread_depth=TreadDepth(
                inner=tread_raw.get("inner"),
                center=tread_raw.get("center"),
                outer=tread_raw.get("outer"),
            ),
            recommendations=list(data.get("recommendations") or []),
        )


def missing_fields(tyre: TyreAnalysis) -> list[MissingField]:
    missing: list[MissingField] = []
    if tyre.width is None:
        missing.append(MissingField.WIDTH)
    if tyre.aspect_ratio is None:
        missing.append(MissingField.ASPECT_RATIO)
    if tyre.construction is None:
        missing.append(MissingField.CONSTRUCTION)
    if tyre.rim_diameter is None:
        missing.append(MissingField.RIM_DIAMETER)
    return missing


def is_complete(tyre: TyreAnalysis) -> bool:
    return not missing_fields(tyre)


def merge_tyre(existing: TyreAnalysis, incoming: TyreAnalysis) -> TyreAnalysis:
    """Fill nulls from incoming; never overwrite a non-null value."""
    return TyreAnalysis(
        brand=_first(existing.brand, incoming.brand),
        model=_first(existing.model, incoming.model),
        width=_first(existing.width, incoming.width),
        aspect_ratio=_first(existing.aspect_ratio, incoming.aspect_ratio),
        construction=_first(existing.construction, incoming.construction),
        rim_diameter=_first(existing.rim_diameter, incoming.rim_diameter),
        load_index=_first(existing.load_index, incoming.load_index),
        speed_index=_first(existing.speed_index, incoming.speed_index),
        dot=_merge_dot(existing.dot, incoming.dot),
        tread_depth=_merge_tread(existing.tread_depth, incoming.tread_depth),
        recommendations=list(existing.recommendations) or list(incoming.recommendations),
    )


def _first(current, incoming):
    return current if current is not None else incoming


def _merge_dot(existing: DotCode | None, incoming: DotCode | None) -> DotCode | None:
    if existing is None:
        return incoming
    if incoming is None:
        return existing
    return DotCode(
        week=_first(existing.week, incoming.week),
        year=_first(existing.year, incoming.year),
    )


def _merge_tread(existing: TreadDepth, incoming: TreadDepth) -> TreadDepth:
    return TreadDepth(
        inner=_first(existing.inner, incoming.inner),
        center=_first(existing.center, incoming.center),
        outer=_first(existing.outer, incoming.outer),
    )
