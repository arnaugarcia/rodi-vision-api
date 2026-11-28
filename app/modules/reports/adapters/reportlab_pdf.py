from __future__ import annotations

import html
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from app.modules.reports.adapters.rodi_brand import (
    PAGE_MARGIN_BOTTOM,
    PAGE_MARGIN_TOP,
    PAGE_MARGIN_X,
    RODI_BLACK,
    RODI_CHARCOAL,
    RODI_MUTED,
    RODI_SURFACE,
    RODI_SURFACE_ALT,
    RODI_WHITE,
    RODI_YELLOW,
    draw_page_chrome,
    kind_label,
    severity_color,
    severity_label,
)
from app.modules.reports.domain.report import Finding, InspectionReport
from app.modules.tyres.domain.tyre import Tyre

logger = logging.getLogger("rodi.reports.pdf")

_POSITION_ES = {
    "FRONT_LEFT": "Delantero izquierdo",
    "FRONT_RIGHT": "Delantero derecho",
    "REAR_LEFT": "Trasero izquierdo",
    "REAR_RIGHT": "Trasero derecho",
    "SPARE": "Repuesto",
}


class ReportlabPdfBuilder:
    def build(
        self,
        report: InspectionReport,
        output: Path,
        *,
        vehicle: dict[str, Any] | None = None,
        tyres: list[Tyre] | None = None,
    ) -> Path:
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.units import mm
            from reportlab.platypus import (
                BaseDocTemplate,
                Frame,
                PageTemplate,
                Paragraph,
                Spacer,
            )
        except ImportError as exc:
            raise RuntimeError("reportlab is not installed") from exc

        output.parent.mkdir(parents=True, exist_ok=True)
        logger.info(
            "Building Rodi-branded PDF report_id=%s vehicle=%s tyres=%d → %s",
            report.id,
            (vehicle or {}).get("plate"),
            len(tyres or []),
            output,
        )

        styles = _styles()
        page_w, page_h = A4
        frame = Frame(
            PAGE_MARGIN_X,
            PAGE_MARGIN_BOTTOM,
            page_w - 2 * PAGE_MARGIN_X,
            page_h - PAGE_MARGIN_TOP - PAGE_MARGIN_BOTTOM,
            id="body",
            showBoundary=0,
        )
        doc = BaseDocTemplate(
            str(output),
            pagesize=A4,
            leftMargin=PAGE_MARGIN_X,
            rightMargin=PAGE_MARGIN_X,
            topMargin=PAGE_MARGIN_TOP,
            bottomMargin=PAGE_MARGIN_BOTTOM,
        )
        doc.addPageTemplates(
            [PageTemplate(id="rodi", frames=[frame], onPage=draw_page_chrome)]
        )

        story: list = []
        story.extend(_title_block(report, styles, vehicle=vehicle))
        story.append(Spacer(1, 4 * mm))
        story.append(_summary_cards(report, styles, vehicle=vehicle, tyres=tyres))
        story.append(Spacer(1, 6 * mm))

        story.append(Paragraph("Vídeo 360 / walk-around", styles["section"]))
        story.append(_yellow_rule())
        story.append(Spacer(1, 2 * mm))
        story.append(_video_block(report, styles))
        story.append(Spacer(1, 6 * mm))

        story.append(Paragraph("Vehículo", styles["section"]))
        story.append(_yellow_rule())
        story.append(Spacer(1, 2 * mm))
        story.append(_vehicle_block(vehicle, styles))
        story.append(Spacer(1, 6 * mm))

        story.append(Paragraph("Neumáticos", styles["section"]))
        story.append(_yellow_rule())
        story.append(Spacer(1, 2 * mm))
        story.append(_tyres_block(tyres or [], styles))
        story.append(Spacer(1, 6 * mm))

        story.append(Paragraph("Hallazgos", styles["section"]))
        story.append(_yellow_rule())
        story.append(Spacer(1, 2 * mm))
        story.append(_findings_block(report, styles))
        story.append(Spacer(1, 6 * mm))

        story.append(Paragraph("Transcripción del operador", styles["section"]))
        story.append(_yellow_rule())
        story.append(Spacer(1, 2 * mm))
        story.append(_transcript_card(report, styles))
        story.append(Spacer(1, 6 * mm))
        framed = [f for f in report.findings if f.frame_path]
        if framed:
            story.append(Paragraph("Evidencias fotográficas", styles["section"]))
            story.append(_yellow_rule())
            story.append(Spacer(1, 3 * mm))
            for finding in framed:
                card = _evidence_card(finding, styles)
                if card is not None:
                    story.append(card)
                    story.append(Spacer(1, 4 * mm))
        elif report.findings:
            story.append(Paragraph("Evidencias fotográficas", styles["section"]))
            story.append(_yellow_rule())
            story.append(Spacer(1, 2 * mm))
            story.append(
                Paragraph(
                    "No se pudieron capturar fotogramas para estos hallazgos.",
                    styles["muted"],
                )
            )

        if report.extras:
            skip_extra = {
                "emailError",
                "videoUrl",
                "videoApiUrl",
                "videoStorage",
                "videoKey",
                "localVideoDeleted",
                "localVideoFreedBytes",
            }
            extras = [
                f"<b>{html.escape(str(k))}</b>: {html.escape(str(v))}"
                for k, v in report.extras.items()
                if v and k not in skip_extra
            ]
            email_err = report.extras.get("emailError")
            if extras or email_err:
                story.append(Spacer(1, 4 * mm))
                story.append(Paragraph("Notas adicionales", styles["section"]))
                story.append(_yellow_rule())
                story.append(Spacer(1, 2 * mm))
                for line in extras:
                    story.append(Paragraph(line, styles["body"]))
                if email_err:
                    story.append(
                        Paragraph(
                            f"<font color='#C62828'>Email: {html.escape(str(email_err))}</font>",
                            styles["body"],
                        )
                    )

        doc.build(story)
        logger.info(
            "Rodi PDF ready %s (%s bytes) brand=vector-wordmark",
            output,
            output.stat().st_size,
        )
        return output


def _styles():
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.styles import ParagraphStyle

    return {
        "title": ParagraphStyle(
            "RodiTitle",
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=RODI_CHARCOAL,
            spaceAfter=0,
            alignment=TA_LEFT,
        ),
        "subtitle": ParagraphStyle(
            "RodiSubtitle",
            fontName="Helvetica",
            fontSize=10,
            leading=13,
            textColor=RODI_MUTED,
            spaceAfter=6,
        ),
        "section": ParagraphStyle(
            "RodiSection",
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=RODI_CHARCOAL,
            spaceBefore=2,
            spaceAfter=2,
        ),
        "body": ParagraphStyle(
            "RodiBody",
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=RODI_BLACK,
        ),
        "muted": ParagraphStyle(
            "RodiMuted",
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=RODI_MUTED,
        ),
        "meta": ParagraphStyle(
            "RodiMeta",
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            textColor=RODI_MUTED,
        ),
        "chip_label": ParagraphStyle(
            "RodiChipLabel",
            fontName="Helvetica",
            fontSize=7.5,
            leading=9,
            textColor=RODI_MUTED,
            alignment=TA_CENTER,
        ),
        "chip_value": ParagraphStyle(
            "RodiChipValue",
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=RODI_CHARCOAL,
            alignment=TA_CENTER,
        ),
        "caption": ParagraphStyle(
            "RodiCaption",
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=RODI_WHITE,
        ),
        "caption_sub": ParagraphStyle(
            "RodiCaptionSub",
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            textColor=RODI_YELLOW,
        ),
        "table_header": ParagraphStyle(
            "RodiTh",
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=RODI_WHITE,
        ),
        "table_cell": ParagraphStyle(
            "RodiTd",
            fontName="Helvetica",
            fontSize=8.5,
            leading=11,
            textColor=RODI_CHARCOAL,
        ),
    }


def _title_block(
    report: InspectionReport,
    styles: dict,
    *,
    vehicle: dict[str, Any] | None = None,
) -> list:
    from reportlab.platypus import Paragraph, Spacer
    from reportlab.lib.units import mm

    created = _fmt_dt(report.created_at)
    plate = (vehicle or {}).get("plate") or "—"
    meta_bits = [
        f"Matrícula <b>{html.escape(str(plate))}</b>",
        f"ID <font face='Courier'>{html.escape(report.id[:8])}…</font>",
        html.escape(created),
        f"Estado: <b>{html.escape(report.status.value)}</b>",
    ]

    return [
        Paragraph("Informe de inspección", styles["title"]),
        Paragraph(
            "Revisión guiada por voz · vehículo, neumáticos y hallazgos",
            styles["subtitle"],
        ),
        Paragraph(" · ".join(meta_bits), styles["meta"]),
        Spacer(1, 1 * mm),
    ]


def _video_block(report: InspectionReport, styles: dict):
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    video_url = (report.extras or {}).get("videoUrl")
    storage = (report.extras or {}).get("videoStorage") or "local"
    if not video_url:
        return Paragraph(
            "Vídeo aún no publicado. Vuelve a generar el informe tras el upload.",
            styles["muted"],
        )

    safe = html.escape(str(video_url))
    rows = [
        [
            Paragraph("<b>Reproducir</b>", styles["table_cell"]),
            Paragraph(
                f'<link href="{safe}" color="#1a73e8"><u>Abrir vídeo 360</u></link>',
                styles["table_cell"],
            ),
        ],
        [
            Paragraph("<b>URL</b>", styles["table_cell"]),
            Paragraph(
                f'<font face="Courier" size="7"><link href="{safe}">{safe}</link></font>',
                styles["table_cell"],
            ),
        ],
        [
            Paragraph("<b>Almacenamiento</b>", styles["table_cell"]),
            Paragraph(html.escape(str(storage)), styles["table_cell"]),
        ],
    ]
    table = Table(rows, colWidths=[28 * mm, None])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), RODI_SURFACE_ALT),
                ("BOX", (0, 0), (-1, -1), 0.4, RODI_YELLOW),
                ("INNERGRID", (0, 0), (-1, -1), 0.2, RODI_YELLOW),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def _summary_cards(
    report: InspectionReport,
    styles: dict,
    *,
    vehicle: dict[str, Any] | None = None,
    tyres: list[Tyre] | None = None,
):
    from reportlab.platypus import Table, TableStyle
    from reportlab.lib.units import cm

    km = f"{report.kilometers:,}".replace(",", ".") if report.kilometers is not None else "—"
    plate = str((vehicle or {}).get("plate") or "—")
    findings_n = str(len(report.findings))
    tyres_n = str(len(tyres or []))

    cells = [
        [
            _chip("Matrícula", plate, styles),
            _chip("Kilómetros", km, styles),
            _chip("Hallazgos", findings_n, styles),
            _chip("Neumáticos", tyres_n, styles),
        ]
    ]
    table = Table(cells, colWidths=[4.1 * cm, 4.1 * cm, 4.1 * cm, 4.1 * cm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), RODI_SURFACE),
                ("BOX", (0, 0), (-1, -1), 0.6, RODI_CHARCOAL),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, RODI_SURFACE_ALT),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LINEABOVE", (0, 0), (-1, 0), 3, RODI_YELLOW),
            ]
        )
    )
    return table


def _vehicle_block(vehicle: dict[str, Any] | None, styles: dict):
    from reportlab.platypus import Paragraph, Table, TableStyle
    from reportlab.lib.units import cm

    if not vehicle:
        return Paragraph("Vehículo no disponible.", styles["muted"])

    fields = [
        ("Matrícula", vehicle.get("plate")),
        ("Marca", vehicle.get("brand")),
        ("Modelo", vehicle.get("model")),
        ("Versión", vehicle.get("version") or vehicle.get("modelEn")),
        ("VIN", vehicle.get("vin")),
        ("Combustible", vehicle.get("fuelType")),
        ("Potencia", _fmt_power(vehicle)),
        ("Primera matriculación", vehicle.get("firstRegistrationDateEs") or vehicle.get("firstRegistrationDate")),
    ]
    rows = []
    for label, value in fields:
        if value in (None, ""):
            continue
        rows.append(
            [
                Paragraph(f"<b>{html.escape(label)}</b>", styles["table_cell"]),
                Paragraph(html.escape(str(value)), styles["table_cell"]),
            ]
        )
    if not rows:
        return Paragraph("Sin datos técnicos del vehículo.", styles["muted"])

    table = Table(rows, colWidths=[4.5 * cm, 12.0 * cm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), RODI_SURFACE),
                ("BOX", (0, 0), (-1, -1), 0.5, RODI_CHARCOAL),
                ("INNERGRID", (0, 0), (-1, -1), 0.3, RODI_SURFACE_ALT),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LINEBEFORE", (0, 0), (0, -1), 3, RODI_YELLOW),
            ]
        )
    )
    return table


def _tyres_block(tyres: list[Tyre], styles: dict):
    from reportlab.platypus import Paragraph, Table, TableStyle
    from reportlab.lib.units import cm

    if not tyres:
        return Paragraph(
            "Este vehículo aún no tiene neumáticos registrados.",
            styles["muted"],
        )

    rows = [
        [
            Paragraph("Posición", styles["table_header"]),
            Paragraph("Medida", styles["table_header"]),
            Paragraph("Marca / modelo", styles["table_header"]),
            Paragraph("DOT", styles["table_header"]),
            Paragraph("Estado", styles["table_header"]),
        ]
    ]
    for tyre in tyres:
        a = tyre.analysis
        size = "—"
        if a.width and a.aspect_ratio and a.rim_diameter:
            size = f"{a.width}/{a.aspect_ratio}{a.construction or 'R'}{a.rim_diameter}"
            if a.load_index or a.speed_index:
                size += f" {a.load_index or ''}{a.speed_index or ''}".strip()
        brand_model = " / ".join(x for x in [a.brand, a.model] if x) or "—"
        dot = "—"
        if a.dot and (a.dot.week or a.dot.year):
            dot = f"{a.dot.week or '??'}/{a.dot.year or '????'}"
        missing = []
        if a.width is None:
            missing.append("ancho")
        if a.aspect_ratio is None:
            missing.append("perfil")
        if a.rim_diameter is None:
            missing.append("llanta")
        status = "Completo" if not missing else f"Parcial ({', '.join(missing)})"
        pos = _POSITION_ES.get(tyre.position.value, tyre.position.value)
        rows.append(
            [
                Paragraph(html.escape(pos), styles["table_cell"]),
                Paragraph(html.escape(size), styles["table_cell"]),
                Paragraph(html.escape(brand_model), styles["table_cell"]),
                Paragraph(html.escape(dot), styles["table_cell"]),
                Paragraph(html.escape(status), styles["table_cell"]),
            ]
        )

    table = Table(rows, colWidths=[3.4 * cm, 3.2 * cm, 4.2 * cm, 2.2 * cm, 3.5 * cm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), RODI_CHARCOAL),
                ("TEXTCOLOR", (0, 0), (-1, 0), RODI_WHITE),
                ("LINEBELOW", (0, 0), (-1, 0), 2, RODI_YELLOW),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [RODI_WHITE, RODI_SURFACE]),
                ("BOX", (0, 0), (-1, -1), 0.5, RODI_CHARCOAL),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _fmt_power(vehicle: dict[str, Any]) -> str | None:
    hp = vehicle.get("powerHP")
    kw = vehicle.get("powerKW")
    if hp and kw:
        return f"{hp} CV / {kw} kW"
    if hp:
        return f"{hp} CV"
    if kw:
        return f"{kw} kW"
    return None


def _chip(label: str, value: str, styles: dict):
    from reportlab.platypus import Paragraph, Table, TableStyle

    inner = Table(
        [
            [Paragraph(html.escape(label).upper(), styles["chip_label"])],
            [Paragraph(html.escape(value), styles["chip_value"])],
        ]
    )
    inner.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ]
        )
    )
    return inner


def _findings_block(report: InspectionReport, styles: dict):
    from reportlab.platypus import Paragraph, Table, TableStyle
    from reportlab.lib.units import cm

    if not report.findings:
        return Paragraph(
            "No se detectaron defectos ni notas en la transcripción.",
            styles["muted"],
        )

    rows = [
        [
            Paragraph("Tipo", styles["table_header"]),
            Paragraph("Tiempo", styles["table_header"]),
            Paragraph("Severidad", styles["table_header"]),
            Paragraph("Descripción", styles["table_header"]),
        ]
    ]
    style_cmds: list = [
        ("BACKGROUND", (0, 0), (-1, 0), RODI_CHARCOAL),
        ("TEXTCOLOR", (0, 0), (-1, 0), RODI_WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("BOX", (0, 0), (-1, -1), 0.5, RODI_CHARCOAL),
        ("LINEBELOW", (0, 0), (-1, 0), 2, RODI_YELLOW),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [RODI_WHITE, RODI_SURFACE]),
    ]

    for idx, finding in enumerate(report.findings, start=1):
        sev = severity_label(finding.severity)
        sev_color = severity_color(finding.severity)
        rows.append(
            [
                Paragraph(html.escape(kind_label(finding.kind)), styles["table_cell"]),
                Paragraph(f"{finding.timestamp_sec:.1f}s", styles["table_cell"]),
                Paragraph(
                    f"<font color='{sev_color.hexval()}'><b>{html.escape(sev)}</b></font>",
                    styles["table_cell"],
                ),
                Paragraph(html.escape(finding.text[:320]), styles["table_cell"]),
            ]
        )
        # Accent first column for defects
        if (finding.kind or "").lower() == "defect":
            style_cmds.append(("LINEBEFORE", (0, idx), (0, idx), 3, RODI_YELLOW))

    table = Table(rows, colWidths=[2.6 * cm, 2.0 * cm, 2.4 * cm, 9.5 * cm])
    table.setStyle(TableStyle(style_cmds))
    return table


def _transcript_card(report: InspectionReport, styles: dict):
    from reportlab.platypus import Paragraph, Table, TableStyle
    from reportlab.lib.units import cm

    raw = (report.transcript or "").strip()
    if not raw:
        body = Paragraph(
            "Sin transcripción disponible (audio vacío o sin voz detectable).",
            styles["muted"],
        )
    else:
        clipped = html.escape(raw[:6000]).replace("\n", "<br/>")
        body = Paragraph(clipped, styles["body"])

    # Yellow accent column + content
    accent = Table([[""]], colWidths=[0.25 * cm])
    accent.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), RODI_YELLOW),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    content = Table([[body]], colWidths=[16.0 * cm])
    content.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), RODI_SURFACE),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    card = Table([[accent, content]], colWidths=[0.25 * cm, 16.0 * cm])
    card.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("BOX", (0, 0), (-1, -1), 0.4, RODI_SURFACE_ALT),
            ]
        )
    )
    return card


def _evidence_card(finding: Finding, styles: dict):
    from reportlab.platypus import Image, KeepTogether, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.units import cm, mm

    path = Path(finding.frame_path or "")
    if not path.is_file():
        logger.warning("Missing frame file %s", path)
        return None

    try:
        img = Image(str(path))
        max_w, max_h = 15.5 * cm, 9 * cm
        iw, ih = float(img.imageWidth), float(img.imageHeight)
        scale = min(max_w / iw, max_h / ih)
        img.drawWidth = iw * scale
        img.drawHeight = ih * scale
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not embed frame %s: %s", path, exc)
        return None

    title = (
        f"{html.escape(kind_label(finding.kind))} · {finding.timestamp_sec:.1f}s"
    )
    if finding.severity:
        title += f" · {html.escape(severity_label(finding.severity))}"
    caption = Paragraph(title, styles["caption"])
    subtitle = Paragraph(html.escape(finding.text[:220]), styles["caption_sub"])

    header = Table([[caption], [subtitle]], colWidths=[16.25 * cm])
    header.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), RODI_CHARCOAL),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (0, 0), 6),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 6),
                ("TOPPADDING", (0, 1), (-1, 1), 0),
                ("LINEBELOW", (0, -1), (-1, -1), 2.5, RODI_YELLOW),
            ]
        )
    )

    photo = Table([[img]], colWidths=[16.25 * cm])
    photo.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), RODI_SURFACE_ALT),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("BOX", (0, 0), (-1, -1), 0.6, RODI_CHARCOAL),
            ]
        )
    )

    return KeepTogether([header, photo, Spacer(1, 1 * mm)])


def _yellow_rule():
    from reportlab.platypus import Table, TableStyle
    from reportlab.lib.units import cm, mm

    rule = Table([[""]], colWidths=[16.5 * cm], rowHeights=[1.6 * mm])
    rule.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), RODI_YELLOW),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return rule


def _fmt_dt(value: datetime) -> str:
    try:
        return value.astimezone().strftime("%d/%m/%Y %H:%M")
    except Exception:  # noqa: BLE001
        return value.isoformat()
