"""Unit tests for the auto-router and LLM fallback (mocked model; no real API calls)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from backend.app import config
from backend.app.services import llm_fallback
from backend.app.services.router import route_and_extract


def test_router_retake_skips_model(monkeypatch):
    called = False

    def fake_post(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("Model should not be called on low_confidence_retake")

    monkeypatch.setattr(llm_fallback.requests, "post", fake_post)
    low_conf_ocr = [
        {"text": "NUTAITIOKAL", "box": [], "confidence": 0.40},
        {"text": "121491", "box": [], "confidence": 0.45},
    ]
    res = route_and_extract(low_conf_ocr, provider="gemini", api_key="fake-key")
    assert res["route"] == "retake"
    assert all(v == "retake" for v in res["field_sources"].values())
    assert called is False


def test_router_rules_only_when_all_fields_present(monkeypatch):
    called = False

    def fake_post(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("Model should not be called when all required fields are extracted by rules")

    monkeypatch.setattr(llm_fallback.requests, "post", fake_post)
    complete_ocr = [
        {"text": "M.R.P. Rs. 20.00", "box": [], "confidence": 0.96},
        {"text": "EXP: 15/10/2027", "box": [], "confidence": 0.95},
        {"text": "Net Wt: 100 g", "box": [], "confidence": 0.96},
        {"text": "Total Sugars 12.5g", "box": [], "confidence": 0.95},
    ]
    res = route_and_extract(complete_ocr, provider="gemini", api_key="fake-key")
    assert res["route"] == "rules"
    assert all(v == "rules" for v in res["field_sources"].values())
    assert called is False


def test_router_calls_mocked_gemini_and_caches(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path)

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "mrp": "45",
                                    "expiry_date": "2027-08-15",
                                    "net_content": "250 ml",
                                    "sugar_per_100g": "9.8",
                                }
                            )
                        }
                    ]
                }
            }
        ]
    }
    post_calls = 0

    def fake_post(*args, **kwargs):
        nonlocal post_calls
        post_calls += 1
        return fake_resp

    monkeypatch.setattr(llm_fallback.requests, "post", fake_post)

    # Rules extract mrp=45.0, but expiry_date/net_content/sugar_per_100g are missing
    partial_ocr = [
        {"text": "M.R.P. Rs. 45.00", "box": [], "confidence": 0.92},
        {"text": "Best before 12 months", "box": [], "confidence": 0.91},
        {"text": "Ingredients: Water, sugar, flavour", "box": [], "confidence": 0.90},
    ]
    res1 = route_and_extract(partial_ocr, provider="gemini", api_key="fake-key")
    assert res1["route"] == "rules+model"
    assert res1["field_sources"]["mrp"] == "rules"
    assert res1["field_sources"]["expiry_date"] == "model"
    assert res1["field_sources"]["net_content"] == "model"
    assert res1["field_sources"]["sugar_per_100g"] == "model"
    assert res1["extracted"]["legal_metrology"]["expiry_date"] == "2027-08-15"
    assert res1["extracted"]["nutrition_per_100g"]["sugars_g"] == 9.8
    assert post_calls == 1

    # Second call with same OCR must hit cache (post_calls stays 1)
    res2 = route_and_extract(partial_ocr, provider="gemini", api_key="fake-key")
    assert res2["fallback_cached"] is True
    assert post_calls == 1


def test_router_rejects_invalid_model_values(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path)

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "mrp": "not_a_number",
                                    "expiry_date": "15/08/2027",  # wrong format, must be YYYY-MM-DD
                                    "net_content": "unknown",
                                    "sugar_per_100g": "500",  # >100g impossible
                                }
                            )
                        }
                    ]
                }
            }
        ]
    }
    monkeypatch.setattr(llm_fallback.requests, "post", lambda *a, **kw: fake_resp)

    ocr = [
        {"text": "Some unclear label text here", "box": [], "confidence": 0.85},
        {"text": "Nutrition facts panel", "box": [], "confidence": 0.85},
    ]
    res = route_and_extract(ocr, provider="gemini", api_key="fake-key")
    # All invalid model values rejected -> nothing merged
    assert res["route"] == "rules"
    assert res["extracted"]["nutrition_per_100g"]["sugars_g"] is None
    assert res["extracted"]["legal_metrology"]["expiry_date"] == ""


def test_router_offline_provider_none():
    ocr = [
        {"text": "Some label text without sugar", "box": [], "confidence": 0.88},
        {"text": "Product of India", "box": [], "confidence": 0.90},
    ]
    res = route_and_extract(ocr, provider="none")
    assert res["route"] == "rules"
    assert res["fallback_status"] == "disabled"
