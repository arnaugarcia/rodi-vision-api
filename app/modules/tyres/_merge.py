from __future__ import annotations

from app.modules.tyres.models import DotCode, MissingField, TreadDepth, TyreAnalysis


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
    """Fill nulls from incoming; never overwrite a non-null with a different value."""
    return TyreAnalysis(
        brand=_first(existing.brand, incoming.brand),
        model=_first(existing.model, incoming.model),
        width=_first(existing.width, incoming.width),
        aspectRatio=_first(existing.aspect_ratio, incoming.aspect_ratio),
        construction=_first(existing.construction, incoming.construction),
        rimDiameter=_first(existing.rim_diameter, incoming.rim_diameter),
        loadIndex=_first(existing.load_index, incoming.load_index),
        speedIndex=_first(existing.speed_index, incoming.speed_index),
        dot=_merge_dot(existing.dot, incoming.dot),
        treadDepth=_merge_tread(existing.tread_depth, incoming.tread_depth),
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
