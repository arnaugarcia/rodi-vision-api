from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class MissingField(str, Enum):
    """Size fields required for a complete tyre scan (ISO metric size)."""

    WIDTH = "width"
    ASPECT_RATIO = "aspectRatio"
    CONSTRUCTION = "construction"
    RIM_DIAMETER = "rimDiameter"


class DotCode(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={
            "examples": [{"week": 14, "year": 2022}],
        },
    )

    week: int | None = Field(
        default=None,
        ge=1,
        le=53,
        description="DOT manufacture week (1–53) from the WWYY sidewall code.",
        examples=[14],
    )
    year: int | None = Field(
        default=None,
        description="DOT manufacture year (4-digit, e.g. 2022).",
        examples=[2022],
    )


class TreadDepth(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    inner: float | None = Field(
        default=None, description="Inner tread depth in mm (Level 3 — usually null)."
    )
    center: float | None = Field(
        default=None, description="Center tread depth in mm (Level 3 — usually null)."
    )
    outer: float | None = Field(
        default=None, description="Outer tread depth in mm (Level 3 — usually null)."
    )


class TyreAnalysis(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={
            "examples": [
                {
                    "brand": "Goodyear",
                    "model": None,
                    "width": 205,
                    "aspectRatio": 55,
                    "construction": "R",
                    "rimDiameter": 16,
                    "loadIndex": 94,
                    "speedIndex": "W",
                    "dot": {"week": 14, "year": 2022},
                    "treadDepth": {"inner": None, "center": None, "outer": None},
                    "recommendations": [],
                }
            ],
        },
    )

    brand: str | None = Field(
        default=None, description="Tyre manufacturer if readable.", examples=["Goodyear"]
    )
    model: str | None = Field(
        default=None,
        description="Commercial model/line if readable.",
        examples=["EfficientGrip"],
    )
    width: int | None = Field(
        default=None,
        description="Section width in mm (first number in 205/55R16).",
        examples=[205],
    )
    aspect_ratio: int | None = Field(
        default=None,
        alias="aspectRatio",
        description="Aspect ratio % (middle number in 205/55R16).",
        examples=[55],
    )
    construction: str | None = Field(
        default=None,
        description="Carcass construction: usually R (radial).",
        examples=["R"],
    )
    rim_diameter: int | None = Field(
        default=None,
        alias="rimDiameter",
        description="Rim diameter in inches (last number in 205/55R16).",
        examples=[16],
    )
    load_index: int | None = Field(
        default=None,
        alias="loadIndex",
        description="Load index number after the size code.",
        examples=[94],
    )
    speed_index: str | None = Field(
        default=None,
        alias="speedIndex",
        description="Speed rating letter (e.g. H, V, W, Y).",
        examples=["W"],
    )
    dot: DotCode | None = Field(
        default=None,
        description="DOT week/year from the WWYY manufacture stamp when visible.",
    )
    tread_depth: TreadDepth = Field(
        default_factory=lambda: TreadDepth(),
        alias="treadDepth",
        description="Tread depths (mm). Stubbed null until Level 3.",
    )
    recommendations: list[str] = Field(
        default_factory=list,
        description="Advisory strings (empty until report Level 4).",
    )


class AnalyzeResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={
            "examples": [
                {
                    "data": {
                        "brand": "Goodyear",
                        "model": None,
                        "width": 205,
                        "aspectRatio": 55,
                        "construction": "R",
                        "rimDiameter": 16,
                        "loadIndex": 94,
                        "speedIndex": "W",
                        "dot": {"week": 14, "year": 2022},
                        "treadDepth": {"inner": None, "center": None, "outer": None},
                        "recommendations": [],
                    },
                    "missing": [],
                    "ocrText": "205/55R16 94W GOODYEAR DOT 1422",
                    "provider": "gemini",
                }
            ],
        },
    )

    data: TyreAnalysis = Field(
        description="Merged tyre fields for this scan (null = not read yet)."
    )
    missing: list[MissingField] = Field(
        description=(
            "Size fields still missing for completeness. "
            "Empty list means the scan is complete (HTTP 200); "
            "non-empty means capture another angle (HTTP 202)."
        ),
        examples=[[], ["width", "aspectRatio"]],
    )
    ocr_text: str = Field(
        default="",
        alias="ocrText",
        description="Raw text the vision model reported from the photo.",
    )
    provider: str = Field(
        default="gemini",
        description="Vision backend used for this request.",
        examples=["gemini"],
    )
