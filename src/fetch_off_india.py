"""Download multi-panel photos of Indian products from Open Food Facts for labelling.

Products whose barcode appears in data/splits/test.csv are skipped, so test data is never reused.
Photos are CC BY-SA (credit "Open Food Facts contributors"); product data is ODbL.

    python src/fetch_off_india.py --count 100
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "off_india"
SEARCH_URL = "https://world.openfoodfacts.org/api/v2/search"
HEADERS = {"User-Agent": "SmartLabel-student-project/1.0 (https://github.com/paviu6nayak-creator/Smart-Label)"}
PANELS = ("front", "ingredients", "nutrition", "packaging")
CHECKS = (
    "food_name", "ingredient_list", "quid_percentage", "nutrition_panel", "veg_nonveg_symbol", "fssai_logo",
    "fssai_licence_number", "manufacturer_details", "manufacture_date", "expiry_or_use_by_date",
    "allergen_contains_statement", "batch_or_lot_number", "country_of_origin", "storage_or_usage_instructions",
    "additive_and_flavour_declaration", "statutory_warning", "mrp", "inclusive_of_all_taxes", "unit_sale_price",
    "month_year_of_manufacture", "net_quantity", "consumer_care_details",
)


def test_barcodes(path: Path = ROOT / "data" / "splits" / "test.csv") -> set[str]:
    """Barcodes that already belong to the blind test split."""
    with path.open(encoding="utf-8", newline="") as f:
        return set(re.findall(r"(?<!\d)\d{8,14}(?=_)", " ".join(r["image_path"] for r in csv.DictReader(f))))


def panel_urls(product: dict) -> dict[str, str]:
    """Image URL for each panel the product has."""
    return {p: product[f"image_{p}_url"] for p in PANELS if product.get(f"image_{p}_url")}


def usable(product: dict, excluded: set[str]) -> bool:
    """New product with a barcode, an ingredients photo and at least one other panel."""
    code = str(product.get("code") or "")
    urls = panel_urls(product)
    return code.isdigit() and code not in excluded and "ingredients" in urls and len(urls) >= 2


def _get(url: str, **kwargs) -> requests.Response:
    """GET with retries, because the server is sometimes busy (429 / 502 / 503 / 504)."""
    for wait in (10, 30, 60, 120, None):
        try:
            response = requests.get(url, headers=HEADERS, timeout=60, **kwargs)
            if response.status_code not in (429, 502, 503, 504) or wait is None:
                response.raise_for_status()
                return response
        except (requests.ConnectionError, requests.Timeout):
            if wait is None:
                raise
        print(f"Open Food Facts is busy; retrying in {wait} seconds...")
        time.sleep(wait)


def fetch(count: int, out_dir: Path = OUT_DIR, seed: int = 42) -> Path:
    """Save panel photos and a blank answer sheet, split 70% tuning / 30% holdout."""
    excluded = test_barcodes()
    fields = "code,product_name," + ",".join(f"image_{p}_url" for p in PANELS)
    products: dict[str, dict] = {}
    page = 1
    while len(products) < count:
        params = {"countries_tags_en": "india", "fields": fields, "page_size": 100, "page": page}
        batch = _get(SEARCH_URL, params=params).json().get("products") or []
        if not batch:
            break
        products.update({p["code"]: p for p in batch if usable(p, excluded)})
        page += 1
        time.sleep(7)  # stay within the search rate limit

    chosen = list(products.values())[:count]
    random.Random(seed).shuffle(chosen)
    (out_dir / "images").mkdir(parents=True, exist_ok=True)
    sheets: dict[str, list[dict[str, str]]] = {"tuning": [], "holdout": []}
    for i, product in enumerate(chosen):
        paths = []
        for panel, url in panel_urls(product).items():
            path = out_dir / "images" / f"{product['code']}_{panel}.jpg"
            if not path.exists():
                path.write_bytes(_get(url.replace(".400.jpg", ".full.jpg")).content)
                time.sleep(0.7)
            paths.append(f"images/{path.name}")
        row = {"image_path": "|".join(paths), "product_name": product.get("product_name", "")}
        sheets["holdout" if i % 10 < 3 else "tuning"].append({**row, **{c: "" for c in CHECKS}})

    for name, rows in sheets.items():
        sheet = out_dir / f"{name}.csv"
        if sheet.exists():
            print(f"Kept existing {sheet} so your answers are not overwritten")
            continue
        with sheet.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["image_path", "product_name", *CHECKS])
            writer.writeheader()
            writer.writerows(rows)
    print(f"{len(chosen)} products saved in {out_dir}")
    return out_dir


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    fetch(parser.parse_args().count)
