"""Several photos of one product, and answer sheets for them."""

import csv

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.routers import verify
from src.make_answer_sheet import make_sheets


def _lines(*texts, confidence=0.95):
    return [
        {"text": t, "confidence": confidence, "box": [[0, i * 40], [300, i * 40], [300, i * 40 + 20], [0, i * 40 + 20]]}
        for i, t in enumerate(texts)
    ]


def _post(monkeypatch, *panels):
    results = iter(panels)
    monkeypatch.setattr(verify, "run_ocr", lambda path: next(results))
    monkeypatch.setattr(verify, "build_reference_from_barcode", lambda barcode: {})
    files = [("file", (f"{i}.jpg", b"image")) for i in range(len(panels))]
    return TestClient(app).post("/verify", files=files)


FRONT = _lines("Crunchy Oat Biscuits", "Net Quantity: 100 g", "MRP Rs. 30 incl. of all taxes")
BACK = _lines("Ingredients: wheat flour, sugar", "Batch No: A123", "Store in a cool dry place")


def test_declarations_from_all_photos_are_combined(monkeypatch):
    body = _post(monkeypatch, FRONT, BACK).json()
    assert body["photo_count"] == 2
    assert body["unreadable_photos"] == []
    assert body["compliance"]["legal_metrology"]["net_quantity"]["present"]
    assert body["compliance"]["fssai"]["ingredient_list"]["present"]


def test_unclear_photo_is_reported_and_left_out(monkeypatch):
    body = _post(monkeypatch, FRONT, _lines("Ingredients: rice", confidence=0.1)).json()
    assert body["unreadable_photos"] == [2]
    assert body["compliance"]["assessed"]
    assert not body["compliance"]["fssai"]["ingredient_list"]["present"]


def test_all_photos_unclear_asks_for_retake(monkeypatch):
    blurred = _lines("x", confidence=0.1)
    body = _post(monkeypatch, blurred, blurred).json()
    assert body["unreadable_photos"] == [1, 2]
    assert body["compliance"]["assessed"] is False


def test_too_many_photos_are_refused():
    files = [("file", (f"{i}.jpg", b"image")) for i in range(9)]
    assert TestClient(app).post("/verify", files=files).status_code == 400


def test_answer_sheets_split_products(tmp_path):
    for name in ("a", "b", "c"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "front.jpg").write_bytes(b"x")
        (tmp_path / name / "back.jpg").write_bytes(b"x")
    assert make_sheets(tmp_path) == {"holdout": 1, "tuning": 2}
    with (tmp_path / "tuning.csv").open(encoding="utf-8") as f:
        assert next(csv.DictReader(f))["image_path"].count("|") == 1
