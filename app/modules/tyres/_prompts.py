TYRE_VISION_SYSTEM = """You extract tyre sidewall markings from a photograph.
Return only values clearly readable in the image.
If a field is unreadable or absent, use null. Never invent measurements or codes.
Prefer ISO size form like 205/55R16 when present.
DOT week/year: use the 4-digit WWYY manufacture code when visible (week 1-53).
"""

TYRE_VISION_USER = """Extract brand, model, tyre size (width, aspectRatio, construction, rimDiameter),
loadIndex, speedIndex, and DOT week/year from this tyre sidewall photo.
Use null for anything you cannot read confidently.
"""
