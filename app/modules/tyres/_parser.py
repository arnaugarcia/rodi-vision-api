from __future__ import annotations

import re

from app.modules.tyres.models import DotCode, TyreAnalysis

# 225/45R17, 225/45ZR17, OCR noise: 225/45RI7, 225/4517 (missing R)
_SIZE_RE = re.compile(
    r"(?P<width>\d{3})\s*/\s*(?P<aspect>\d{2})\s*"
    r"(?P<construction>Z?[RIri])?\s*(?P<rim>\d{2})",
    re.IGNORECASE,
)

# Load/speed after size: 94Y, 91V, 105W (OCR may drop letters)
_LOAD_SPEED_RE = re.compile(
    r"(?P<width>\d{3})\s*/\s*(?P<aspect>\d{2})\s*"
    r"(?P<construction>Z?[RIri])?\s*(?P<rim>\d{2})"
    r"(?:\s*(?P<load>\d{2,3})\s*(?P<speed>[A-Z]))?",
    re.IGNORECASE,
)

# DOT week/year: last 4 digits of a DOT block, or standalone 4-digit WWYY
_DOT_RE = re.compile(
    r"(?:DOT\s*[A-Z0-9\s]{0,12}?)?(?<!\d)(?P<code>\d{4})(?!\d)",
    re.IGNORECASE,
)

_KNOWN_BRANDS = (
    "MICHELIN",
    "CONTINENTAL",
    "PIRELLI",
    "BRIDGESTONE",
    "GOODYEAR",
    "DUNLOP",
    "HANKOOK",
    "YOKOHAMA",
    "FALKEN",
    "NOKIAN",
    "TOYO",
    "KUMHO",
    "NEXEN",
    "BFGOODRICH",
    "BF GOODRICH",
    "UNIROYAL",
    "VREDESTEIN",
    "BARUM",
    "FULDA",
)


def parse_tyre_text(text: str) -> TyreAnalysis:
    """Extract structured tyre fields from OCR / transcribed text. Never invent values."""
    if not text or not text.strip():
        return TyreAnalysis()

    normalized = _normalize_ocr(text)
    result = TyreAnalysis()

    size_match = _LOAD_SPEED_RE.search(normalized) or _SIZE_RE.search(normalized)
    if size_match:
        raw_construction = size_match.group("construction")
        if raw_construction:
            construction = raw_construction.upper().replace("I", "R")
            # ZR → R (Z is a speed category sometimes glued to construction)
            if construction.endswith("R"):
                construction = "R"
            else:
                construction = "R"
        else:
            # Missing letter between aspect and rim is almost always radial (R)
            construction = "R"

        result.width = int(size_match.group("width"))
        result.aspect_ratio = int(size_match.group("aspect"))
        result.construction = construction
        result.rim_diameter = int(size_match.group("rim"))

        load = size_match.groupdict().get("load")
        speed = size_match.groupdict().get("speed")
        if load:
            result.load_index = int(load)
        if speed:
            result.speed_index = speed.upper()

    result.dot = _parse_dot(normalized)
    result.brand = _parse_brand(normalized)
    result.model = _parse_model(normalized, result.brand)

    return result


def _normalize_ocr(text: str) -> str:
    """Light OCR cleanup before regex extraction."""
    normalized = text.upper().replace("\n", " ")
    # Digit confusions only inside numeric runs (keep brand letters intact)
    normalized = re.sub(r"(?<=\d)[OQ](?=\d)", "0", normalized)
    normalized = re.sub(r"(?<=\d)S(?=\d)", "5", normalized)
    normalized = re.sub(r"(?<=\d)B(?=\d)", "8", normalized)
    # Common sidewall OCR glitches around the size code
    normalized = re.sub(r"(\d{3}\s*/\s*\d{2})\s*RI(\d{2})", r"\1R\2", normalized)
    normalized = re.sub(r"(\d{3}\s*/\s*\d{2})(?=\d{2})", r"\1R", normalized)
    return normalized


def _parse_dot(text: str) -> DotCode | None:
    # Prefer an explicit DOT … WWYY block
    explicit = re.search(
        r"DOT\s*[A-Z0-9\s]{0,20}?(?P<week>\d{2})(?P<year>\d{2})(?!\d)",
        text,
        re.IGNORECASE,
    )
    if explicit:
        week = int(explicit.group("week"))
        year_suffix = int(explicit.group("year"))
        if 1 <= week <= 53:
            return DotCode(week=week, year=2000 + year_suffix)
        return None

    # Fallback: last plausible 4-digit WWYY in text after "DOT" if present
    candidates = list(_DOT_RE.finditer(text))
    if not candidates:
        return None

    # Prefer matches near DOT keyword
    chosen = candidates[-1]
    for match in reversed(candidates):
        start = max(0, match.start() - 30)
        if "DOT" in text[start : match.start()]:
            chosen = match
            break

    code = chosen.group("code")
    week = int(code[:2])
    year_suffix = int(code[2:])
    if not 1 <= week <= 53:
        return None
    return DotCode(week=week, year=2000 + year_suffix)


def _parse_brand(text: str) -> str | None:
    for brand in _KNOWN_BRANDS:
        if brand in text:
            if brand == "BF GOODRICH":
                return "BFGoodrich"
            return brand.title() if brand != "BFGOODRICH" else "BFGoodrich"
    return None


def _parse_model(text: str, brand: str | None) -> str | None:
    """Best-effort model token after brand; return null if unclear."""
    if not brand:
        return None

    brand_key = brand.upper().replace("BFGOODRICH", "BFGOODRICH")
    # Locate brand occurrence
    patterns = [brand_key, brand_key.replace("BFGOODRICH", "BF GOODRICH")]
    idx = -1
    matched_len = 0
    for pattern in patterns:
        found = text.find(pattern)
        if found != -1:
            idx = found
            matched_len = len(pattern)
            break
    if idx == -1:
        return None

    after = text[idx + matched_len :].strip()
    # Take up to 4 tokens that look like a model name before size/DOT noise
    tokens: list[str] = []
    for token in re.findall(r"[A-Z0-9]+(?:[/-][A-Z0-9]+)*", after):
        if _SIZE_RE.search(token) or token == "DOT" or re.fullmatch(r"\d{4}", token):
            break
        if re.search(r"\d{3}/\d{2}", token):
            break
        if token in _KNOWN_BRANDS:
            break
        tokens.append(token)
        if len(tokens) >= 4:
            break

    if not tokens:
        return None
    return " ".join(tokens)
