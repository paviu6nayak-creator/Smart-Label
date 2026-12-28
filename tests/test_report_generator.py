"""Tests for the downloadable verification-report PDF."""

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.report_generator import build_verification_pdf


def _verification() -> dict:
    return {
        "barcode": "8901234567890",
        "ocr_line_count": 12,
        "route": "rules",
        "extracted": {
            "mean_confidence": 0.91,
            "legal_metrology": {"mrp": 25.0, "net_content": "100 g", "mfg_date": "2026-01-01", "expiry_date": "2027-01-01"},
            "nutrition_per_100g": {"energy_kcal": 450, "sugars_g": 12.5, "carbohydrates_g": 61.0, "fat_g": 15.0, "protein_g": 6.0, "sodium_mg": 180},
            "allergens": {"declared_allergens": ["gluten"], "trace_allergens": ["milk"], "inferred_from_ingredients": []},
        },
        "validation": {
            "overall_status": "REVIEW",
            "fields": {"sugar_per_100g": {"status": "MATCH", "ocr_value": 12.5, "db_value": 12.5}},
            "allergen_alerts": ["Review milk declaration."],
        },
    }


def test_build_verification_pdf_returns_a_valid_pdf():
    pdf = build_verification_pdf(_verification())

    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000


def test_report_endpoint_returns_downloadable_pdf():
    response = TestClient(app).post("/report.pdf", json=_verification())

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert "attachment; filename=\"smart-product-verification-report-" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")


def test_verify_report_endpoint_turns_a_photo_into_a_pdf(monkeypatch):
    import backend.app.routers.verify as verify

    lines = [{"text": "Ingredients: rice, salt and sugar", "confidence": 0.95, "box": []}]
    monkeypatch.setattr(verify, "run_ocr", lambda path: lines)

    response = TestClient(app).post("/verify/report.pdf", files={"file": ("label.jpg", b"image")})

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    assert "attachment" in response.headers["content-disposition"]


def test_pdf_omits_blank_barcode_row(monkeypatch):
    import backend.app.services.report_generator as report_generator

    original = report_generator._section_table
    tables = []

    def capture(rows, *args):
        tables.append(rows)
        return original(rows, *args)

    monkeypatch.setattr(report_generator, "_section_table", capture)
    report_generator.build_verification_pdf({"barcode": "  ", "extracted": {}})
    assert all(label != "Barcode" for rows in tables for label, _ in rows)

    tables.clear()
    report_generator.build_verification_pdf({"barcode": "", "extracted": {"barcode": "8901234567890"}})
    assert any(label == "Barcode" and value == "8901234567890" for rows in tables for label, value in rows)
