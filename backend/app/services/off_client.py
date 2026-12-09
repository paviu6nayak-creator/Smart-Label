"""Open Food Facts API v2 client for Smart Label."""

from __future__ import annotations

import re
from typing import Any

import requests

OFF_PRODUCT_URL = "https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
OFF_FIELDS = (
    "code,product_name,brands,quantity,ingredients_text,"
    "allergens,allergens_tags,traces,traces_tags,nutriments,"
    "image_front_url,image_ingredients_url,image_nutrition_url"
)
OFF_HEADERS = {
    "User-Agent": "SmartLabel/1.0 (smartlabel-student-project@example.com)",
    "Accept": "application/json",
}
DEFAULT_TIMEOUT = 15


def _clean_tag_list(tags: Any, fallback_text: Any = None) -> list[str]:
    """Strip language prefixes (e.g. 'en:') and normalize tag list."""
    cleaned: list[str] = []
    if isinstance(tags, list) and tags:
        for t in tags:
            s = re.sub(r"^[a-z]{2,3}:", "", str(t).strip().lower())
            s = s.replace("-", " ").strip()
            if s and s not in cleaned:
                cleaned.append(s)
        return cleaned
    if isinstance(fallback_text, str) and fallback_text.strip():
        for part in re.split(r"[,;]+", fallback_text):
            s = re.sub(r"^[a-z]{2,3}:", "", part.strip().lower()).strip()
            if s and s not in cleaned:
                cleaned.append(s)
    return cleaned


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def parse_off_product(product: dict[str, Any], barcode: str) -> dict[str, Any]:
    """Normalize a raw Open Food Facts product payload into Smart Label schema."""
    nutriments = product.get("nutriments") or {}
    if not isinstance(nutriments, dict):
        nutriments = {}

    energy_kcal = _to_float(nutriments.get("energy-kcal_100g"))
    if energy_kcal is None:
        energy_kj = _to_float(nutriments.get("energy_100g"))
        if energy_kj is not None:
            energy_kcal = round(energy_kj / 4.184, 2)

    nutrition_per_100g = {
        "sugars_g": _to_float(nutriments.get("sugars_100g")),
        "carbohydrates_g": _to_float(nutriments.get("carbohydrates_100g")),
        "fat_g": _to_float(nutriments.get("fat_100g")),
        "protein_g": _to_float(nutriments.get("proteins_100g")),
        "sodium_g": _to_float(nutriments.get("sodium_100g")),
        "energy_kcal": energy_kcal,
    }

    product_name = (product.get("product_name") or "").strip()
    brands = (product.get("brands") or "").strip()
    quantity = (product.get("quantity") or "").strip()
    ingredients_text = (product.get("ingredients_text") or "").strip()

    allergens = _clean_tag_list(product.get("allergens_tags"), product.get("allergens"))
    allergen_traces = _clean_tag_list(product.get("traces_tags"), product.get("traces"))

    image_urls = {
        "front": (product.get("image_front_url") or "").strip(),
        "ingredients": (product.get("image_ingredients_url") or "").strip(),
        "nutrition": (product.get("image_nutrition_url") or "").strip(),
    }

    missing_fields: list[str] = []
    if not product_name:
        missing_fields.append("product_name")
    if not brands:
        missing_fields.append("brands")
    if not quantity:
        missing_fields.append("quantity")
    if not ingredients_text:
        missing_fields.append("ingredients_text")
    if not allergens:
        missing_fields.append("allergens")
    for k, v in nutrition_per_100g.items():
        if v is None:
            missing_fields.append(f"nutrition_per_100g.{k}")

    return {
        "status": "found",
        "code": str(product.get("code") or barcode).strip(),
        "product_name": product_name,
        "brands": brands,
        "quantity": quantity,
        "ingredients_text": ingredients_text,
        "allergens": allergens,
        "allergen_traces": allergen_traces,
        "nutrition_per_100g": nutrition_per_100g,
        "image_urls": image_urls,
        "missing_fields": missing_fields,
    }


def _empty_response(status: str, barcode: str, error: str | None = None) -> dict[str, Any]:
    resp: dict[str, Any] = {
        "status": status,
        "code": barcode,
        "product_name": "",
        "brands": "",
        "quantity": "",
        "ingredients_text": "",
        "allergens": [],
        "allergen_traces": [],
        "nutrition_per_100g": {
            "sugars_g": None,
            "carbohydrates_g": None,
            "fat_g": None,
            "protein_g": None,
            "sodium_g": None,
            "energy_kcal": None,
        },
        "image_urls": {"front": "", "ingredients": "", "nutrition": ""},
        "missing_fields": [],
    }
    if error:
        resp["error"] = error
    return resp


def fetch_product_by_barcode(barcode: str, timeout: int = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """Fetch and normalize product details from Open Food Facts by barcode."""
    clean_code = str(barcode or "").strip()
    if not clean_code:
        return _empty_response("not_found", clean_code, "Empty barcode")

    url = OFF_PRODUCT_URL.format(barcode=clean_code)
    try:
        resp = requests.get(
            url,
            params={"fields": OFF_FIELDS},
            headers=OFF_HEADERS,
            timeout=timeout,
        )
        if resp.status_code == 404:
            return _empty_response("not_found", clean_code)
        if resp.status_code in (429, 503):
            return _empty_response("error", clean_code, f"HTTP {resp.status_code} rate limit/service unavailable")
        if resp.status_code >= 400:
            return _empty_response("error", clean_code, f"HTTP {resp.status_code}")

        payload = resp.json()
        if not isinstance(payload, dict) or payload.get("status") != 1 or not payload.get("product"):
            return _empty_response("not_found", clean_code)

        return parse_off_product(payload["product"], clean_code)
    except requests.Timeout:
        return _empty_response("error", clean_code, "Request timed out")
    except requests.RequestException as exc:
        return _empty_response("error", clean_code, f"Request failed: {exc}")
    except ValueError as exc:
        return _empty_response("error", clean_code, f"Invalid JSON response: {exc}")
