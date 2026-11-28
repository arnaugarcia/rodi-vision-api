from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class MissingField(str, Enum):
    WIDTH = "width"
    ASPECT_RATIO = "aspectRatio"
    CONSTRUCTION = "construction"
    RIM_DIAMETER = "rimDiameter"


class DotCode(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    week: int | None = None
    year: int | None = None


class TreadDepth(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    inner: float | None = None
    center: float | None = None
    outer: float | None = None


class TyreAnalysis(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    brand: str | None = None
    model: str | None = None
    width: int | None = None
    aspect_ratio: int | None = Field(default=None, alias="aspectRatio")
    construction: str | None = None
    rim_diameter: int | None = Field(default=None, alias="rimDiameter")
    load_index: int | None = Field(default=None, alias="loadIndex")
    speed_index: str | None = Field(default=None, alias="speedIndex")
    dot: DotCode | None = None
    tread_depth: TreadDepth = Field(
        default_factory=lambda: TreadDepth(),
        alias="treadDepth",
    )
    recommendations: list[str] = Field(default_factory=list)


class AnalyzeResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    data: TyreAnalysis
    missing: list[MissingField]
    ocr_text: str = Field(default="", alias="ocrText")
    provider: str = "gemini"


class ProviderInfo(BaseModel):
    id: str
    available: bool
    default: bool


class ProvidersResponse(BaseModel):
    providers: list[ProviderInfo]
    default: str
