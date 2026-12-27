from datetime import date

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.extractor import extract_fields
from backend.app.services.validator import _is_expired, validate_extracted


def _lines(*texts):
    return [{"text": t, "box": [], "confidence": 0.95} for t in texts]


def test_front_of_pack_photo_raises_no_critical_allergen_alert():
    extracted = extract_fields(_lines("Butter Cashew Cookies", "Net Wt 100 g", "MRP Rs. 40"))
    result = validate_extracted(extracted, {"allergens": ["gluten", "milk"]})
    assert result["critical_allergen_alert"] is False
    assert result["fields"]["allergens"]["status"] == "NOT_ON_THIS_IMAGE"
    assert result["allergen_warnings"]


def test_expired_label_fails():
    extracted = extract_fields(_lines("Ingredients: sugar, salt", "Use by 05/01/2020", "Net Wt 100 g"))
    result = validate_extracted(extracted, {})
    assert result["fields"]["expiry_date"]["status"] == "EXPIRED"
    assert result["overall_status"] == "FAIL_OR_ALERT"


def test_month_only_expiry_lasts_to_the_end_of_the_month():
    extracted = extract_fields(_lines("Ingredients: sugar, salt", "Use by 06/2027", "Net Wt 100 g"))
    assert extracted["legal_metrology"]["expiry_month_only"] is True
    assert _is_expired("2027-06-01", True, date(2027, 6, 30)) is False
    assert _is_expired("2027-06-01", True, date(2027, 7, 1)) is True


def test_bad_barcode_and_large_photo_are_rejected(monkeypatch):
    from backend.app import config

    client = TestClient(app)
    assert client.get("/product/abc").status_code == 400
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 10)
    response = client.post("/verify", files={"file": ("a.jpg", b"x" * 11, "image/jpeg")})
    assert response.status_code == 413
