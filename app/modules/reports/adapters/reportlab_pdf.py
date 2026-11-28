from __future__ import annotations

import logging
from pathlib import Path

from app.modules.reports.domain.report import InspectionReport

logger = logging.getLogger("rodi.reports.pdf")


class ReportlabPdfBuilder:
    def build(self, report: InspectionReport, output: Path) -> Path:
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
            from reportlab.lib.units import cm
            from reportlab.platypus import (
                Image,
                Paragraph,
                SimpleDocTemplate,
                Spacer,
                Table,
                TableStyle,
            )
        except ImportError as exc:
            raise RuntimeError("reportlab is not installed") from exc

        output.parent.mkdir(parents=True, exist_ok=True)
        logger.info("Building PDF report_id=%s → %s", report.id, output)

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "RodiTitle",
            parent=styles["Heading1"],
            fontSize=18,
            spaceAfter=12,
        )
        h2 = ParagraphStyle("RodiH2", parent=styles["Heading2"], fontSize=13, spaceBefore=14)
        body = styles["BodyText"]

        doc = SimpleDocTemplate(
            str(output),
            pagesize=A4,
            leftMargin=1.8 * cm,
            rightMargin=1.8 * cm,
            topMargin=1.8 * cm,
            bottomMargin=1.8 * cm,
        )
        story: list = []
        story.append(Paragraph("Rodi Vision — Inspection Report", title_style))
        story.append(Paragraph(f"Report ID: <b>{report.id}</b>", body))
        story.append(
            Paragraph(
                f"Created: {report.created_at.isoformat()} · Status: {report.status.value}",
                body,
            )
        )
        if report.vehicle_id:
            story.append(Paragraph(f"Vehicle ID: {report.vehicle_id}", body))
        if report.kilometers is not None:
            story.append(Paragraph(f"Kilometers: <b>{report.kilometers}</b>", body))
        if report.extras:
            extras = ", ".join(f"{k}={v}" for k, v in report.extras.items() if v)
            if extras:
                story.append(Paragraph(f"Other: {extras}", body))

        story.append(Paragraph("Operator transcript", h2))
        transcript = report.transcript or "(empty)"
        story.append(Paragraph(transcript.replace("\n", "<br/>")[:6000], body))

        story.append(Paragraph("Findings", h2))
        if not report.findings:
            story.append(Paragraph("No defects or notes extracted.", body))
        else:
            rows = [["Kind", "Time", "Severity", "Description"]]
            for f in report.findings:
                rows.append(
                    [
                        f.kind,
                        f"{f.timestamp_sec:.1f}s",
                        f.severity or "—",
                        Paragraph(f.text[:300], body),
                    ]
                )
            table = Table(rows, colWidths=[2.2 * cm, 2 * cm, 2.2 * cm, 11 * cm])
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.lightgrey]),
                    ]
                )
            )
            story.append(table)

        framed = [f for f in report.findings if f.frame_path]
        if framed:
            story.append(Paragraph("Attached frames", h2))
            for f in framed:
                path = Path(f.frame_path)
                if not path.is_file():
                    logger.warning("Missing frame file %s", path)
                    continue
                story.append(
                    Paragraph(
                        f"<b>{f.kind}</b> @ {f.timestamp_sec:.1f}s — {f.text[:200]}",
                        body,
                    )
                )
                try:
                    img = Image(str(path))
                    max_w, max_h = 14 * cm, 9 * cm
                    iw, ih = img.imageWidth, img.imageHeight
                    scale = min(max_w / iw, max_h / ih)
                    img.drawWidth = iw * scale
                    img.drawHeight = ih * scale
                    story.append(img)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Could not embed frame %s: %s", path, exc)
                story.append(Spacer(1, 0.4 * cm))

        doc.build(story)
        logger.info("PDF ready %s (%s bytes)", output, output.stat().st_size)
        return output
