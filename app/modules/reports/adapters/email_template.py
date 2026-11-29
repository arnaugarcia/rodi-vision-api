"""Rodi-branded HTML + plain-text email for inspection reports.

Mirrors the PDF chrome in rodi_brand / reportlab_pdf: yellow header bar,
charcoal footer, summary chips, yellow section rules.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.modules.reports.adapters.rodi_brand import kind_label, severity_label
from app.modules.reports.domain.report import Finding, InspectionReport
from app.modules.tyres.domain.tyre import Tyre

# Same palette as rodi_brand.py (hex for inline CSS / email clients)
_YELLOW = "#F6D000"
_CHARCOAL = "#36373A"
_CHARCOAL_SOFT = "#404140"
_SURFACE = "#F5F6F6"
_SURFACE_ALT = "#F1F1F1"
_MUTED = "#666666"
_WHITE = "#FFFFFF"
_BLACK = "#000000"
_SEVERITY_HIGH = "#C62828"
_SEVERITY_MEDIUM = "#A68500"
_LINK = "#1a73e8"


@dataclass(frozen=True)
class ReportEmailContent:
    subject: str
    text: str
    html: str


def build_report_email(
    report: InspectionReport,
    *,
    vehicle: dict[str, Any],
    tyres: list[Tyre],
    pdf_url: str,
    video_url: str = "",
) -> ReportEmailContent:
    plate = str(vehicle.get("plate") or "—")
    brand = str(vehicle.get("brand") or "").strip()
    model = str(vehicle.get("model") or "").strip()
    vehicle_line = " ".join(x for x in [brand, model] if x) or "—"
    km = (
        f"{report.kilometers:,}".replace(",", ".")
        if report.kilometers is not None
        else "—"
    )
    findings_n = len(report.findings)
    tyres_n = len(tyres)
    created = _fmt_dt(report.created_at)
    short_id = report.id[:8]

    subject = f"Rodi · Informe {plate} · {short_id}"
    if report.kilometers is not None:
        subject += f" — {report.kilometers} km"

    text = _plain_text(
        plate=plate,
        vehicle_line=vehicle_line,
        km=km,
        findings_n=findings_n,
        tyres_n=tyres_n,
        created=created,
        report_id=report.id,
        pdf_url=pdf_url,
        video_url=video_url,
        findings=report.findings,
        transcript=report.transcript or "",
    )
    html_body = _html(
        plate=plate,
        vehicle_line=vehicle_line,
        km=km,
        findings_n=findings_n,
        tyres_n=tyres_n,
        created=created,
        short_id=short_id,
        report_id=report.id,
        pdf_url=pdf_url,
        video_url=video_url,
        findings=report.findings,
        transcript=report.transcript or "",
    )
    return ReportEmailContent(subject=subject, text=text, html=html_body)


def _severity_hex(severity: str | None) -> str:
    key = (severity or "").strip().lower()
    if key in {"high", "alta", "alto"}:
        return _SEVERITY_HIGH
    if key in {"medium", "media", "medio", "med"}:
        return _SEVERITY_MEDIUM
    return _MUTED


def _fmt_dt(value: datetime) -> str:
    try:
        return value.astimezone().strftime("%d/%m/%Y %H:%M")
    except Exception:  # noqa: BLE001
        return value.isoformat()


def _plain_text(
    *,
    plate: str,
    vehicle_line: str,
    km: str,
    findings_n: int,
    tyres_n: int,
    created: str,
    report_id: str,
    pdf_url: str,
    video_url: str,
    findings: list[Finding],
    transcript: str,
) -> str:
    lines = [
        "RODI MOTOR SERVICES · Vision · Inspección",
        "",
        "Informe de inspección",
        "Revisión guiada por voz · vehículo, neumáticos y hallazgos",
        "",
        f"Matrícula: {plate}",
        f"Vehículo: {vehicle_line}",
        f"Kilómetros: {km}",
        f"Hallazgos: {findings_n}",
        f"Neumáticos: {tyres_n}",
        f"Fecha: {created}",
        f"ID: {report_id}",
        "",
        f"PDF: {pdf_url}",
    ]
    if video_url:
        lines.append(f"Vídeo 360: {video_url}")
    if findings:
        lines.extend(["", "Hallazgos:"])
        for f in findings[:12]:
            sev = severity_label(f.severity)
            lines.append(
                f"  · {kind_label(f.kind)} @ {f.timestamp_sec:.1f}s"
                f" [{sev}] — {f.text[:200]}"
            )
    preview = (transcript or "").strip()
    if preview:
        lines.extend(["", "Transcripción (extracto):", preview[:1200]])
    lines.extend(
        [
            "",
            "—",
            "Rodi Motor Services · Informe de inspección",
            "El PDF completo va adjunto a este correo.",
        ]
    )
    return "\n".join(lines)


def _chip_cell(label: str, value: str, *, last: bool = False) -> str:
    border = "" if last else f"border-right:1px solid {_SURFACE_ALT};"
    return (
        f'<td width="25%" style="padding:12px 8px;text-align:center;{border}">'
        f'<div style="font-size:10px;letter-spacing:0.06em;color:{_MUTED};'
        f'text-transform:uppercase;font-family:Helvetica,Arial,sans-serif;">'
        f"{html.escape(label)}</div>"
        f'<div style="font-size:16px;font-weight:700;color:{_CHARCOAL};'
        f'margin-top:4px;font-family:Helvetica,Arial,sans-serif;">'
        f"{html.escape(value)}</div>"
        f"</td>"
    )


def _findings_rows(findings: list[Finding]) -> str:
    if not findings:
        return (
            f'<p style="margin:0;color:{_MUTED};font-size:13px;'
            f'font-family:Helvetica,Arial,sans-serif;">'
            "No se detectaron defectos ni notas en la transcripción.</p>"
        )

    header = (
        f'<tr style="background:{_CHARCOAL};color:{_WHITE};">'
        f'<th align="left" style="padding:8px 10px;font-size:11px;'
        f'font-family:Helvetica,Arial,sans-serif;border-bottom:2px solid {_YELLOW};">'
        "Tipo</th>"
        f'<th align="left" style="padding:8px 10px;font-size:11px;'
        f'font-family:Helvetica,Arial,sans-serif;border-bottom:2px solid {_YELLOW};">'
        "Tiempo</th>"
        f'<th align="left" style="padding:8px 10px;font-size:11px;'
        f'font-family:Helvetica,Arial,sans-serif;border-bottom:2px solid {_YELLOW};">'
        "Severidad</th>"
        f'<th align="left" style="padding:8px 10px;font-size:11px;'
        f'font-family:Helvetica,Arial,sans-serif;border-bottom:2px solid {_YELLOW};">'
        "Descripción</th>"
        "</tr>"
    )
    rows: list[str] = [header]
    for i, finding in enumerate(findings[:15]):
        bg = _WHITE if i % 2 == 0 else _SURFACE
        sev = severity_label(finding.severity)
        sev_color = _severity_hex(finding.severity)
        accent = (
            f"border-left:3px solid {_YELLOW};"
            if (finding.kind or "").lower() == "defect"
            else ""
        )
        rows.append(
            f'<tr style="background:{bg};">'
            f'<td style="padding:8px 10px;font-size:12px;color:{_CHARCOAL};'
            f'font-family:Helvetica,Arial,sans-serif;{accent}">'
            f"{html.escape(kind_label(finding.kind))}</td>"
            f'<td style="padding:8px 10px;font-size:12px;color:{_CHARCOAL};'
            f'font-family:Helvetica,Arial,sans-serif;">'
            f"{finding.timestamp_sec:.1f}s</td>"
            f'<td style="padding:8px 10px;font-size:12px;color:{sev_color};'
            f'font-weight:700;font-family:Helvetica,Arial,sans-serif;">'
            f"{html.escape(sev)}</td>"
            f'<td style="padding:8px 10px;font-size:12px;color:{_CHARCOAL};'
            f'font-family:Helvetica,Arial,sans-serif;">'
            f"{html.escape(finding.text[:280])}</td>"
            "</tr>"
        )
    return (
        f'<table width="100%" cellpadding="0" cellspacing="0" border="0" '
        f'style="border:1px solid {_CHARCOAL};border-collapse:collapse;">'
        f"{''.join(rows)}</table>"
    )


def _section(title: str, body: str) -> str:
    return (
        f'<tr><td style="padding:0 24px 8px 24px;">'
        f'<div style="font-size:14px;font-weight:700;color:{_CHARCOAL};'
        f'font-family:Helvetica,Arial,sans-serif;margin:0 0 6px 0;">'
        f"{html.escape(title)}</div>"
        f'<div style="height:3px;background:{_YELLOW};line-height:3px;'
        f'font-size:0;">&nbsp;</div>'
        f"</td></tr>"
        f'<tr><td style="padding:10px 24px 18px 24px;">{body}</td></tr>'
    )


def _html(
    *,
    plate: str,
    vehicle_line: str,
    km: str,
    findings_n: int,
    tyres_n: int,
    created: str,
    short_id: str,
    report_id: str,
    pdf_url: str,
    video_url: str,
    findings: list[Finding],
    transcript: str,
) -> str:
    safe_pdf = html.escape(pdf_url)
    safe_video = html.escape(video_url) if video_url else ""

    chips = (
        f'<table width="100%" cellpadding="0" cellspacing="0" border="0" '
        f'style="background:{_SURFACE};border:1px solid {_CHARCOAL};'
        f'border-top:3px solid {_YELLOW};border-collapse:collapse;">'
        f"<tr>"
        f"{_chip_cell('Matrícula', plate)}"
        f"{_chip_cell('Kilómetros', km)}"
        f"{_chip_cell('Hallazgos', str(findings_n))}"
        f"{_chip_cell('Neumáticos', str(tyres_n), last=True)}"
        f"</tr></table>"
    )

    links_bits = [
        f'<a href="{safe_pdf}" style="color:{_LINK};font-weight:700;">'
        "Descargar PDF</a>"
        f' <span style="color:{_MUTED};">· adjunto a este correo</span>'
    ]
    if safe_video:
        links_bits.append(
            f'<br/><a href="{safe_video}" style="color:{_LINK};">'
            "Abrir vídeo 360</a>"
        )
    links_block = (
        f'<div style="font-size:13px;font-family:Helvetica,Arial,sans-serif;'
        f'color:{_CHARCOAL};line-height:1.6;">{"".join(links_bits)}</div>'
    )

    vehicle_block = (
        f'<table width="100%" cellpadding="0" cellspacing="0" border="0" '
        f'style="border:1px solid {_CHARCOAL};border-collapse:collapse;'
        f'border-left:3px solid {_YELLOW};">'
        f'<tr style="background:{_SURFACE};">'
        f'<td width="32%" style="padding:8px 10px;font-size:12px;font-weight:700;'
        f'color:{_CHARCOAL};font-family:Helvetica,Arial,sans-serif;">Matrícula</td>'
        f'<td style="padding:8px 10px;font-size:12px;color:{_CHARCOAL};'
        f'font-family:Helvetica,Arial,sans-serif;">{html.escape(plate)}</td>'
        f"</tr>"
        f'<tr style="background:{_WHITE};">'
        f'<td style="padding:8px 10px;font-size:12px;font-weight:700;'
        f'color:{_CHARCOAL};font-family:Helvetica,Arial,sans-serif;">Vehículo</td>'
        f'<td style="padding:8px 10px;font-size:12px;color:{_CHARCOAL};'
        f'font-family:Helvetica,Arial,sans-serif;">{html.escape(vehicle_line)}</td>'
        f"</tr>"
        f'<tr style="background:{_SURFACE};">'
        f'<td style="padding:8px 10px;font-size:12px;font-weight:700;'
        f'color:{_CHARCOAL};font-family:Helvetica,Arial,sans-serif;">Fecha</td>'
        f'<td style="padding:8px 10px;font-size:12px;color:{_CHARCOAL};'
        f'font-family:Helvetica,Arial,sans-serif;">{html.escape(created)}</td>'
        f"</tr>"
        f"</table>"
    )

    preview = (transcript or "").strip()
    if preview:
        clipped = html.escape(preview[:1500]).replace("\n", "<br/>")
        transcript_block = (
            f'<table width="100%" cellpadding="0" cellspacing="0" border="0">'
            f"<tr>"
            f'<td width="4" style="background:{_YELLOW};font-size:0;line-height:0;">'
            "&nbsp;</td>"
            f'<td style="background:{_SURFACE};padding:12px 14px;font-size:13px;'
            f'line-height:1.45;color:{_BLACK};font-family:Helvetica,Arial,sans-serif;">'
            f"{clipped}</td>"
            f"</tr></table>"
        )
    else:
        transcript_block = (
            f'<p style="margin:0;color:{_MUTED};font-size:13px;'
            f'font-family:Helvetica,Arial,sans-serif;">'
            "Sin transcripción disponible.</p>"
        )

    meta = (
        f'<p style="margin:0;font-size:12px;color:{_MUTED};'
        f'font-family:Helvetica,Arial,sans-serif;">'
        f"Matrícula <strong style=\"color:{_CHARCOAL};\">{html.escape(plate)}</strong>"
        f" · ID <span style=\"font-family:Courier,monospace;\">{html.escape(short_id)}…</span>"
        f" · {html.escape(created)}"
        f"</p>"
    )

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Informe de inspección · {html.escape(plate)}</title>
</head>
<body style="margin:0;padding:0;background:{_SURFACE_ALT};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
 style="background:{_SURFACE_ALT};padding:16px 0;">
<tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0"
 style="width:600px;max-width:600px;background:{_WHITE};
 border-collapse:collapse;font-family:Helvetica,Arial,sans-serif;">

<!-- Header (matches PDF yellow bar) -->
<tr>
<td style="background:{_YELLOW};padding:18px 24px;">
  <table width="100%" cellpadding="0" cellspacing="0" border="0">
  <tr>
    <td align="left" style="vertical-align:middle;">
      <span style="font-size:22px;font-weight:700;color:{_CHARCOAL};
       letter-spacing:0.02em;">RODI</span>
      <span style="font-size:10px;color:{_CHARCOAL_SOFT};margin-left:6px;
       letter-spacing:0.04em;">MOTOR SERVICES</span>
    </td>
    <td align="right" style="vertical-align:middle;font-size:11px;color:{_CHARCOAL};">
      Vision · Inspección
    </td>
  </tr>
  </table>
</td>
</tr>

<!-- Title -->
<tr>
<td style="padding:22px 24px 8px 24px;">
  <div style="font-size:22px;font-weight:700;color:{_CHARCOAL};line-height:1.2;">
    Informe de inspección
  </div>
  <div style="font-size:13px;color:{_MUTED};margin-top:4px;">
    Revisión guiada por voz · vehículo, neumáticos y hallazgos
  </div>
  <div style="margin-top:8px;">{meta}</div>
</td>
</tr>

<!-- Summary chips -->
<tr><td style="padding:12px 24px 8px 24px;">{chips}</td></tr>

{_section("Enlaces", links_block)}
{_section("Vehículo", vehicle_block)}
{_section("Hallazgos", _findings_rows(findings))}
{_section("Transcripción del operador", transcript_block)}

<!-- Footer (matches PDF charcoal bar) -->
<tr>
<td style="background:{_CHARCOAL};padding:0;">
  <div style="height:3px;background:{_YELLOW};line-height:3px;font-size:0;">&nbsp;</div>
  <div style="padding:14px 24px;font-size:11px;color:{_WHITE};">
    Rodi Motor Services · Informe de inspección
    <span style="color:{_MUTED};"> · ID {html.escape(report_id)}</span>
  </div>
</td>
</tr>

</table>
</td></tr>
</table>
</body>
</html>"""
