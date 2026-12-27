"""Generate downloadable PDF reports from Smart Label verification results."""

from __future__ import annotations

from datetime import UTC, datetime
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle


# The built-in PDF fonts cannot draw these scripts, so the report carries its own.
FONT_DIR = Path(__file__).resolve().parent.parent / "fonts"
SCRIPTS = {"hi": "Devanagari", "kn": "Kannada"}


def _fonts(language: str) -> tuple[str, str]:
    """The regular and bold font names for a report in ``language``."""
    script = SCRIPTS.get(language)
    if not script:
        return "Helvetica", "Helvetica-Bold"
    names = (f"NotoSans{script}-Regular", f"NotoSans{script}-Bold")
    for name in names:
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / f"{name}.ttf")))
    return names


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


# Same names and order as the verification result on the website
PARAMETERS = (
    ("food_name", "Name of the food (brand and product)"),
    ("mrp", "Maximum Retail Price (MRP)"),
    ("unit_sale_price", "Unit Sale Price (USP)"),
    ("fssai", "FSSAI logo and 14-digit licence number"),
    ("allergen_contains_statement", "Mandatory allergen statement"),
    ("manufacture_date", "Date of manufacture / packaging"),
    ("expiry_or_use_by_date", "Expiry or use by date"),
    ("batch_or_lot_number", "Lot / batch / code number"),
    ("veg_nonveg_symbol", "Veg / non-veg symbol"),
    ("net_quantity", "Net quantity"),
    ("ingredient_list", "List of ingredients"),
    ("nutrition_panel", "Nutritional information panel"),
    ("manufacturer_details", "Manufacturer and commercial identity details"),
    ("country_of_origin", "Country of origin"),
    ("quid_percentage", "Quantitative Ingredient Declaration (QUID)"),
    ("storage_or_usage_instructions", "Storage and usage instructions"),
    ("consumer_care_details", "Consumer care details"),
    ("additive_and_flavour_declaration", "Additive and flavour declaration"),
    ("statutory_warning", "Statutory warning"),
)

# The comparison with the reference data that belongs to each parameter
COMPARED_FIELDS = {
    "allergen_contains_statement": "allergens",
    "net_quantity": "net_content",
    "nutrition_panel": "sugar_per_100g",
    "expiry_or_use_by_date": "expiry_date",
}

OVERALL_STATUS = {
    "PASS": "Passed: the label matches the reference data",
    "FAIL_OR_ALERT": "Needs attention",
    "INCOMPLETE": "Incomplete: not enough information to decide",
    "LOW_CONFIDENCE_RETAKE": "Photo too unclear: please retake it",
}


def _parameter_rows(compliance: dict[str, Any], fields: dict[str, Any], t, rupee: str) -> list[tuple[str, str]]:
    """One (parameter, result) row for each box in the verification result."""
    checks = {**(compliance.get("fssai") or {}), **(compliance.get("legal_metrology") or {})}
    rows = []
    for key, name in PARAMETERS:
        check = checks.get("fssai_licence_number" if key == "fssai" else key)
        if not check:
            continue
        detected, value = bool(check.get("present")), check.get("value")
        if key == "fssai" and not (checks.get("fssai_logo") or {}).get("present", True):
            detected = False
        mrp = (fields.get("mrp") or {}).get("ocr_value")
        if key == "mrp" and not detected and mrp is not None:
            detected, value = True, mrp

        lines = [t("Detected" if detected else "Not Detected")]
        if value not in (None, ""):
            lines.append(f"{t('Value' if detected else 'Partly read')} : '{value}'")
        allergens = (fields.get("allergens") or {}).get("ocr_value")
        if key == "allergen_contains_statement" and allergens:
            lines.append(f"{t('Allergens found')}: {_value(allergens).replace('peanuts_tree_nuts', 'peanuts / tree nuts')}")
        status = (fields.get(COMPARED_FIELDS.get(key, "")) or {}).get("status")
        if status == "MISMATCH":
            lines.append(t("Does not match the reference"))
        elif status == "EXPIRED":
            lines.append(t("Expired"))
        rows.append((t(name), "\n".join(lines).replace("\u20b9", rupee)))
    return rows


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
        title="Smart Product Verification System Report",
        author="Smart Product Verification System",
    )
    # The website sends its language and screen text; without them the report is in English.
    language = str(verification.get("language") or "en")
    translations = verification.get("translations") or {}
    regular, bold = _fonts(language)
    shaping = int(language in SCRIPTS)

    def t(text: str) -> str:
        return str(translations.get(text) or text) if language in SCRIPTS else text

    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "ReportTitle", parent=styles["Title"], fontName=bold, fontSize=20,
        leading=24, alignment=TA_CENTER, shaping=shaping, textColor=colors.HexColor("#0F172A"), spaceAfter=5,
    )
    heading = ParagraphStyle(
        "ReportHeading", parent=styles["Heading2"], fontName=bold, fontSize=12,
        leading=15, textColor=colors.HexColor("#0F4C5C"), spaceBefore=12, spaceAfter=6, shaping=shaping,
    )
    body = ParagraphStyle("ReportBody", parent=styles["BodyText"], fontName=regular, fontSize=9,
        leading=12 if regular == "Helvetica" else 15, shaping=shaping)
    label = ParagraphStyle("ReportLabel", parent=body, fontName=bold)

    extracted = verification.get("extracted") or {}
    validation = verification.get("validation") or {}
    status = validation.get("overall_status")

    story: list[Any] = [
        Paragraph(escape(t("Smart Product Verification System Report")), title),
        Paragraph(escape(t("Scan Summary")), heading),
        _section_table(
            [
                (t("Verification status"), t(OVERALL_STATUS.get(status) or _value(status))),
                (t("Product"), (verification.get("reference") or {}).get("product_name") or t("Not available")),
                (t("Barcode"), verification.get("barcode") or t("Not available")),
                (t("Photos uploaded"), verification.get("photo_count", t("Not available"))),
                (t("Unclear photos (retake)"), ", ".join(map(str, verification.get("unreadable_photos") or [])) or t("None")),
                (t("OCR lines detected"), verification.get("ocr_line_count", t("Not available"))),
                (t("OCR confidence"), extracted.get("mean_confidence", t("Not available"))),
            ], body, label,
        ),
    ]

    compliance = verification.get("compliance") or {}
    rows = _parameter_rows(
        compliance, validation.get("fields") or {}, t, "Rs. " if regular == "Helvetica" else "\u20b9"
    )
    if rows:
        story.extend([Paragraph(escape(t("Verification Results")), heading), _section_table(rows, body, label)])
    elif compliance.get("note"):
        story.extend([Paragraph(escape(t("Verification Results")), heading), _paragraph(t(compliance["note"]), body)])

    document.build(story)
    return buffer.getvalue()
