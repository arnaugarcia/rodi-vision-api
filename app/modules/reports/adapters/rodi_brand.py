"""Rodi Motor Services brand tokens for PDF rendering (from rodi.es palette)."""

from __future__ import annotations

from reportlab.lib import colors
from reportlab.lib.units import cm, mm
from reportlab.pdfgen.canvas import Canvas

# Brand palette (rodi.es)
RODI_YELLOW = colors.HexColor("#F6D000")
RODI_CHARCOAL = colors.HexColor("#36373A")
RODI_CHARCOAL_SOFT = colors.HexColor("#404140")
RODI_SURFACE = colors.HexColor("#F5F6F6")
RODI_SURFACE_ALT = colors.HexColor("#F1F1F1")
RODI_MUTED = colors.HexColor("#666666")
RODI_WHITE = colors.white
RODI_BLACK = colors.black
SEVERITY_HIGH = colors.HexColor("#C62828")
# Darker gold than brand yellow so table text stays readable on white/zebra rows
SEVERITY_MEDIUM = colors.HexColor("#A68500")
SEVERITY_LOW = RODI_MUTED

HEADER_H = 22 * mm
FOOTER_H = 14 * mm
PAGE_MARGIN_X = 1.6 * cm
PAGE_MARGIN_TOP = HEADER_H + 10 * mm
PAGE_MARGIN_BOTTOM = FOOTER_H + 10 * mm


def draw_header(canvas: Canvas, doc) -> None:
    width, height = doc.pagesize
    canvas.saveState()
    canvas.setFillColor(RODI_YELLOW)
    canvas.rect(0, height - HEADER_H, width, HEADER_H, fill=1, stroke=0)

    # Wordmark
    canvas.setFillColor(RODI_CHARCOAL)
    canvas.setFont("Helvetica-Bold", 18)
    canvas.drawString(PAGE_MARGIN_X, height - 12 * mm, "RODI")
    rodi_w = canvas.stringWidth("RODI", "Helvetica-Bold", 18)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(RODI_CHARCOAL_SOFT)
    canvas.drawString(PAGE_MARGIN_X + rodi_w + 3 * mm, height - 11.2 * mm, "MOTOR SERVICES")

    # Right-side tagline
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(RODI_CHARCOAL)
    canvas.drawRightString(width - PAGE_MARGIN_X, height - 11.2 * mm, "Vision · Inspección")
    canvas.restoreState()


def draw_footer(canvas: Canvas, doc) -> None:
    width, _height = doc.pagesize
    canvas.saveState()
    canvas.setFillColor(RODI_CHARCOAL)
    canvas.rect(0, 0, width, FOOTER_H, fill=1, stroke=0)
    canvas.setFillColor(RODI_YELLOW)
    canvas.rect(0, FOOTER_H - 1.2 * mm, width, 1.2 * mm, fill=1, stroke=0)

    canvas.setFillColor(RODI_WHITE)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(
        PAGE_MARGIN_X,
        5.5 * mm,
        "Rodi Motor Services · Informe de inspección",
    )
    canvas.drawRightString(width - PAGE_MARGIN_X, 5.5 * mm, f"Pág. {doc.page}")
    canvas.restoreState()


def draw_page_chrome(canvas: Canvas, doc) -> None:
    draw_header(canvas, doc)
    draw_footer(canvas, doc)


def severity_color(severity: str | None):
    key = (severity or "").strip().lower()
    if key in {"high", "alta", "alto"}:
        return SEVERITY_HIGH
    if key in {"medium", "media", "medio", "med"}:
        return SEVERITY_MEDIUM
    if key in {"low", "baja", "bajo"}:
        return SEVERITY_LOW
    return RODI_MUTED


def kind_label(kind: str) -> str:
    mapping = {
        "defect": "Defecto",
        "odometer": "Odómetro",
        "note": "Nota",
    }
    return mapping.get((kind or "").lower(), kind or "—")


def severity_label(severity: str | None) -> str:
    if not severity:
        return "—"
    key = severity.strip().lower()
    return {
        "high": "Alta",
        "medium": "Media",
        "low": "Baja",
        "alta": "Alta",
        "media": "Media",
        "baja": "Baja",
    }.get(key, severity)
