"""Real PDF and CSV report generation from persistent ROADGUARD AI database records."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from backend.config import APP_NAME, APP_TAGLINE
from backend.evidence import resolve_evidence_path
from backend.risk_engine import evaluate_terrain_summary

AMBER = colors.HexColor("#F59E0B")
DARK = colors.HexColor("#0F172A")
SLATE = colors.HexColor("#334155")
LIGHT_BG = colors.HexColor("#F1F5F9")
BORDER = colors.HexColor("#CBD5E1")

SEV_COLORS = {
    "Low": colors.HexColor("#10B981"),
    "Moderate": colors.HexColor("#EAB308"),
    "High": colors.HexColor("#F97316"),
    "Critical": colors.HexColor("#EF4444"),
}


def generate_hazards_csv(hazards: list[dict[str, Any]]) -> str:
    """Export hazard records as RFC-4180 CSV."""
    output = io.StringIO()
    fields = [
        "hazard_code",
        "session_id",
        "class_name",
        "display_name",
        "severity",
        "confidence",
        "est_width_cm",
        "est_length_cm",
        "est_area_cm2",
        "is_calibrated",
        "measurement_method",
        "latitude",
        "longitude",
        "gps_accuracy_m",
        "location_status",
        "road_name",
        "nearest_location",
        "speed_kmh",
        "detection_source",
        "captured_at",
        "is_duplicate",
        "verified",
        "notes",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for h in hazards:
        writer.writerow(h)
    return output.getvalue()


def generate_session_pdf(session: dict[str, Any], hazards: list[dict[str, Any]]) -> bytes:
    """Generate a structured PDF intelligence report from actual session & hazard records."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=f"{APP_NAME} Report - {session.get('session_code', '')}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "RGTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=19,
        textColor=DARK,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "RGSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        textColor=SLATE,
        spaceAfter=10,
    )
    section_style = ParagraphStyle(
        "RGSec",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        textColor=DARK,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "RGBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        textColor=SLATE,
        leading=12,
    )

    story: list[Any] = []

    # Header band
    header_tbl = Table(
        [[
            Paragraph(f"<b>{APP_NAME}</b><br/><font size=8 color='#94A3B8'>{APP_TAGLINE}</font>",
                      ParagraphStyle("H", textColor=colors.white, fontSize=14, leading=16)),
            Paragraph(
                f"<b>SESSION REPORT</b><br/><font size=8 color='#FCD34D'>{session.get('session_code', '-')}</font><br/>"
                f"<font size=7 color='#CBD5E1'>Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}</font>",
                ParagraphStyle("HR", textColor=colors.white, alignment=2, fontSize=9, leading=12),
            ),
        ]],
        colWidths=[11 * cm, 7 * cm],
    )
    header_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), DARK),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LINEBELOW", (0, 0), (-1, -1), 3, AMBER),
    ]))
    story.append(header_tbl)
    story.append(Spacer(1, 0.35 * cm))

    # Session Overview
    story.append(Paragraph("Session & Route Overview", section_style))
    distance_km = f"{session.get('distance_m', 0) / 1000:.2f} km" if (session.get("distance_m") or 0) > 10 else "Unavailable"
    meta_rows = [
        ["Session Name", session.get("name", "-"), "Mode", str(session.get("mode", "standard")).title()],
        ["Vehicle Profile", str(session.get("vehicle_profile", "-")).replace("_", " ").title(), "Source", str(session.get("detection_source", "-"))],
        ["Started At", str(session.get("started_at", "-"))[:19], "Ended At", str(session.get("ended_at") or "In Progress")[:19]],
        ["Region", session.get("region_label") or "Not specified", "Distance Monitored", distance_km],
    ]
    meta_tbl = Table(meta_rows, colWidths=[3.3 * cm, 5.7 * cm, 3.3 * cm, 5.7 * cm])
    meta_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
        ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("TEXTCOLOR", (0, 0), (-1, -1), DARK),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(meta_tbl)

    # Terrain & Risk Summary
    vis_scores = [float(h["visibility_score"]) for h in hazards if h.get("visibility_score") is not None]
    avg_vis = sum(vis_scores) / len(vis_scores) if vis_scores else None
    terrain = evaluate_terrain_summary(
        hazards,
        distance_m=float(session.get("distance_m") or 0),
        mode=session.get("mode") or "standard",
        avg_visibility_score=avg_vis,
    )

    story.append(Paragraph("Road Condition & Terrain Assessment", section_style))
    kpi_data = [
        ["Unique Hazards", "Potholes", "Critical", "Condition Score", "Route Risk"],
        [
            str(terrain["total_unique_hazards"]),
            str(terrain["pothole_count"]),
            str(terrain["critical_count"]),
            f"{terrain['road_condition_score']:.1f} / 100",
            terrain["route_risk_classification"],
        ],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[3.1 * cm, 2.7 * cm, 2.5 * cm, 3.2 * cm, 6.5 * cm])
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), DARK),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (-1, 1), 10),
        ("BACKGROUND", (0, 1), (-1, 1), LIGHT_BG),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(kpi_tbl)
    for w in terrain.get("warnings", []):
        story.append(Spacer(1, 0.12 * cm))
        story.append(Paragraph(f"<b>Note:</b> {w}", body_style))

    # Hazard Table
    unique_hazards = [h for h in hazards if not h.get("is_duplicate")]
    story.append(Paragraph(f"Recorded Hazards ({len(unique_hazards)} unique)", section_style))
    if not unique_hazards:
        story.append(Paragraph("No verified hazard detections recorded in this session.", body_style))
    else:
        rows = [["ID", "Type", "Severity", "Conf", "Dimensions", "GPS Coordinates", "Time (UTC)"]]
        for h in unique_hazards[:80]:
            if h.get("is_calibrated") and h.get("est_width_cm") and h.get("est_length_cm"):
                dims = f"~{h['est_width_cm']}×{h['est_length_cm']} cm"
            else:
                dims = "Uncalibrated"
            if h.get("latitude") is not None and h.get("longitude") is not None:
                gps = f"{h['latitude']:.5f}, {h['longitude']:.5f}"
            else:
                gps = "Unavailable"
            rows.append([
                h.get("hazard_code", "-"),
                h.get("display_name", h.get("class_name", "-")),
                h.get("severity", "-"),
                f"{int(round(float(h.get('confidence', 0)) * 100))}%",
                dims,
                gps,
                str(h.get("captured_at", "-"))[:16].replace("T", " "),
            ])
        htbl = Table(rows, colWidths=[2.5 * cm, 3.0 * cm, 1.9 * cm, 1.2 * cm, 2.5 * cm, 4.1 * cm, 2.8 * cm], repeatRows=1)
        style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), SLATE),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.2),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("PADDING", (0, 0), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]
        for idx, h in enumerate(unique_hazards[:80], start=1):
            sc = SEV_COLORS.get(h.get("severity", ""), SLATE)
            style_cmds.append(("TEXTCOLOR", (2, idx), (2, idx), sc))
            style_cmds.append(("FONTNAME", (2, idx), (2, idx), "Helvetica-Bold"))
        htbl.setStyle(TableStyle(style_cmds))
        story.append(htbl)

        # Annotated Evidence Thumbnails (up to 6)
        evidence_items = []
        for h in unique_hazards:
            p = resolve_evidence_path(h.get("annotated_image_path"))
            if p:
                evidence_items.append((h, p))
            if len(evidence_items) >= 6:
                break

        if evidence_items:
            story.append(Paragraph("Annotated Evidence Snapshots", section_style))
            grid_rows = []
            for i in range(0, len(evidence_items), 2):
                pair = evidence_items[i:i + 2]
                row_cells = []
                for h, p in pair:
                    risk_note = ""
                    if h.get("vehicle_damage_risk_json"):
                        try:
                            rk = json.loads(h["vehicle_damage_risk_json"])
                            risk_note = f" | Exp. Risk: {rk.get('risk_score')}/100"
                        except Exception:
                            pass
                    img = RLImage(str(p), width=8.2 * cm, height=4.8 * cm, kind="proportional")
                    cap = Paragraph(
                        f"<b>{h.get('hazard_code')}</b> — {h.get('display_name')} ({h.get('severity')}){risk_note}",
                        ParagraphStyle("Cap", fontSize=7, textColor=SLATE, spaceBefore=3),
                    )
                    row_cells.append([img, cap])
                if len(row_cells) == 1:
                    row_cells.append([Spacer(1, 1), Spacer(1, 1)])
                grid_rows.append(row_cells)
            etbl = Table(grid_rows, colWidths=[9 * cm, 9 * cm])
            etbl.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(etbl)

    # Legal & Methodology Footer
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph(
        "<b>Methodology & Attribution:</b> Vehicle damage risk scores are experimental rule-based indicators (0–100), "
        "not validated statistical probabilities. Physical hazard dimensions are shown only when camera calibration is configured. "
        "Base road-hazard taxonomy derived from RDD2022 (Arya et al., 2022, CC BY 4.0) with YOLO11 (Ultralytics). "
        "Starting codebase originally licensed under MIT License (Copyright © 2026 Vivek Vagale). "
        "Rebranded and extended as ROADGUARD AI.",
        ParagraphStyle("Foot", fontSize=6.8, textColor=colors.HexColor("#64748B"), leading=9.5),
    ))

    doc.build(story)
    return buf.getvalue()
