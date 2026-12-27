"""Generate downloadable PDF reports from Smart Label verification results."""

from __future__ import annotations

from datetime import UTC, datetime
from html import escape
from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _value(value: Any) -> str:
    """Format values from OCR, reference data, and validation without raising."""
    if value is None or value == "":
        return "Not available"
    if isinstance(value, (list, tuple, set)):
        return ", ".join(str(item) for item in value) or "None"
    if isinstance(value, dict):
        return ", ".join(f"{key}: {_value(item)}" for key, item in value.items()) or "None"
    return str(value)


def _paragraph(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(_value(text)).replace("\n", "<br/>"), style)


def _section_table(
    rows: list[tuple[str, Any]], body_style: ParagraphStyle, label_style: ParagraphStyle
) -> Table:
    data = [[_paragraph(label, label_style), _paragraph(value, body_style)] for label, value in rows]
    table = Table(data, colWidths=(48 * mm, 122 * mm), repeatRows=0)
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


<<<<<<< HEAD
def _check_row(name: str, check: dict[str, Any]) -> tuple[str, str]:
    """Format one compliance check as a True/False table row."""
    result = "True" if check.get("present") else "False"
    if check.get("applicable") is False:
        result += " (not required for this label)"
    elif check.get("applicable") is None:
        result += " (requirement depends on the product)"
    note = check.get("note")
    return name.replace("_", " ").capitalize(), f"{result} - {note}" if note else result


=======
>>>>>>> tejas-smart-label
def build_verification_pdf(verification: dict[str, Any]) -> bytes:
    """Return a PDF that summarizes one `/verify` response.

    The function intentionally accepts a plain mapping so the report endpoint can
    work with stored verification JSON as well as a freshly returned API response.
    """
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Smart Label Verification Report",
        author="Smart Label",
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=20,
        leading=24, alignment=TA_CENTER, textColor=colors.HexColor("#0F172A"), spaceAfter=5,
    )
    subtitle = ParagraphStyle(
        "ReportSubtitle", parent=styles["Normal"], fontSize=9, leading=12,
        alignment=TA_CENTER, textColor=colors.HexColor("#475569"), spaceAfter=14,
    )
    heading = ParagraphStyle(
        "ReportHeading", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12,
        leading=15, textColor=colors.HexColor("#0F4C5C"), spaceBefore=12, spaceAfter=6,
    )
    body = ParagraphStyle("ReportBody", parent=styles["BodyText"], fontSize=9, leading=12)
    label = ParagraphStyle("ReportLabel", parent=body, fontName="Helvetica-Bold")

    extracted = verification.get("extracted") or {}
    legal = extracted.get("legal_metrology") or {}
    nutrition = extracted.get("nutrition_per_100g") or {}
    allergens = extracted.get("allergens") or {}
    validation = verification.get("validation") or {}
    fields = validation.get("fields") or {}
    generated_at = datetime.now(UTC).strftime("%d %b %Y, %H:%M UTC")

    story: list[Any] = [
        Paragraph("Smart Label Verification Report", title),
        Paragraph(f"Generated {generated_at}", subtitle),
        Paragraph("Scan Summary", heading),
        _section_table(
            [
                ("Verification status", validation.get("overall_status", "Not available")),
<<<<<<< HEAD
                ("Product", (verification.get("reference") or {}).get("product_name")),
                ("Barcode", verification.get("barcode")),
                ("Extraction route", verification.get("route")),
                ("Photos uploaded", verification.get("photo_count")),
                ("Unclear photos (retake)", ", ".join(map(str, verification.get("unreadable_photos") or [])) or "None"),
=======
                ("Barcode", verification.get("barcode")),
                ("Extraction route", verification.get("route")),
>>>>>>> tejas-smart-label
                ("OCR lines detected", verification.get("ocr_line_count")),
                ("OCR confidence", extracted.get("mean_confidence")),
            ], body, label,
        ),
        Paragraph("Extracted Product Information", heading),
        _section_table(
            [
                ("MRP", legal.get("mrp")),
                ("Net content", legal.get("net_content")),
                ("Manufacturing date", legal.get("mfg_date")),
                ("Expiry date", legal.get("expiry_date")),
<<<<<<< HEAD
                ("Energy (kcal)", nutrition.get("energy_kcal")),
                ("Sugars (g)", nutrition.get("sugars_g")),
                ("Carbohydrates (g)", nutrition.get("carbohydrates_g")),
                ("Fat (g)", nutrition.get("fat_g")),
                ("Protein (g)", nutrition.get("protein_g")),
                ("Sodium (mg)", nutrition.get("sodium_mg")),
=======
                ("Energy", nutrition.get("energy_kcal")),
                ("Sugars", nutrition.get("sugars_g")),
                ("Carbohydrates", nutrition.get("carbohydrates_g")),
                ("Fat", nutrition.get("fat_g")),
                ("Protein", nutrition.get("protein_g")),
                ("Sodium", nutrition.get("sodium_mg")),
>>>>>>> tejas-smart-label
                ("Declared allergens", allergens.get("declared_allergens")),
                ("May contain / trace allergens", allergens.get("trace_allergens")),
                ("Ingredient-inferred allergens", allergens.get("inferred_from_ingredients")),
            ], body, label,
        ),
    ]

    if fields:
        comparison_rows = []
        for field_name, result in fields.items():
            if isinstance(result, dict):
                comparison_rows.append(
                    (
                        field_name.replace("_", " ").title(),
                        f"{result.get('status', 'Not available')} | "
                        f"Scanned: {_value(result.get('ocr_value'))} | "
                        f"Reference: {_value(result.get('db_value'))}",
                    )
                )
        if comparison_rows:
            story.extend([Paragraph("Verification Results", heading), _section_table(comparison_rows, body, label)])

<<<<<<< HEAD
    compliance = verification.get("compliance") or {}
    if compliance:
        if not compliance.get("assessed", True):
            story.extend(
                [
                    Paragraph("Label Declaration Compliance", heading),
                    _paragraph(f"Not assessed. {compliance.get('note', '')}", body),
                ]
            )
        for key, section_title in (
            ("fssai", "FSSAI Declarations (Labelling and Display Regulations, 2020)"),
            ("legal_metrology", "Legal Metrology Declarations (Packaged Commodities Rules, 2011)"),
        ):
            checks = compliance.get(key) or {}
            if checks:
                story.extend(
                    [Paragraph(section_title, heading), _section_table([_check_row(n, c) for n, c in checks.items()], body, label)]
                )

=======
>>>>>>> tejas-smart-label
    alerts = validation.get("allergen_alerts") or []
    if alerts:
        story.extend(
            [
                Paragraph("Safety Alerts", heading),
                _section_table([("Alert", alert) for alert in alerts], body, label),
            ]
        )

    warnings = validation.get("allergen_warnings") or []
    if warnings:
        story.extend(
            [
                Paragraph("Allergen Warnings", heading),
                _section_table([("Warning", warning) for warning in warnings], body, label),
            ]
        )

    story.extend(
        [
            Spacer(1, 10),
            Paragraph(
                "This report is an automated preliminary verification. Please review the physical "
                "package label and applicable regulations before making compliance decisions.",
                subtitle,
            ),
        ]
    )
    document.build(story)
    return buffer.getvalue()
