"""Fetch up to 20 real Indian food-label images with nutrition & allergen ground truth from Open Food Facts,
remove vifoodlabel from data/answer_key.csv, append indian_off rows, and regenerate India-only 20/80 splits.

Does NOT modify or delete anything inside datasets/vifoodlabel/, datasets/packsense/, or datasets/flipkart/.
"""

from __future__ import annotations

import csv
import hashlib
import io
import random
import re
import sys
import time
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.off_client import (
    OFF_FIELDS,
    OFF_HEADERS,
    fetch_product_by_barcode,
    parse_off_product,
)

SEARCH_URL = "https://world.openfoodfacts.org/api/v2/search"
DATA_DIR = ROOT / "data"
SPLITS_DIR = DATA_DIR / "splits"
ANSWER_KEY_PATH = DATA_DIR / "answer_key.csv"
IMG_OUT_DIR = ROOT / "datasets" / "indian_nutrition" / "images"

ANSWER_KEY_COLS = [
    "image_path",
    "source",
    "annotated_classes",
    "mrp",
    "expiry_date",
    "mfg_date",
    "net_content",
    "sugar_per_100g",
    "allergens",
    "allergen_traces",
    "notes",
]


def is_english_like(text: str) -> bool:
    """Return True if text is empty or predominantly ASCII/Latin characters."""
    if not text:
        return True
    latin_or_ascii = sum(1 for ch in text if ord(ch) < 256)
    return latin_or_ascii / max(len(text), 1) >= 0.85


def main() -> None:
    # 1. Load existing answer_key.csv and drop vifoodlabel (and any previous indian_off to stay idempotent)
    kept_rows: list[dict[str, str]] = []
    if ANSWER_KEY_PATH.exists():
        with ANSWER_KEY_PATH.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("source") not in {"vifoodlabel", "indian_off"}:
                    kept_rows.append(row)

    print(f"Kept existing India-only rows (flipkart_legal_metrology): {len(kept_rows)}")

    # 2. Make ONE search request to Open Food Facts v2 search
    time.sleep(6.5)  # respect 10 req/min search rate limit
    resp = requests.get(
        SEARCH_URL,
        params={
            "countries_tags_en": "india",
            "page_size": 50,
            "fields": OFF_FIELDS,
        },
        headers=OFF_HEADERS,
        timeout=30,
    )
    resp.raise_for_status()
    products = resp.json().get("products") or []
    print(f"OFF search returned {len(products)} products for countries_tags_en=india")

    IMG_OUT_DIR.mkdir(parents=True, exist_ok=True)
    seen_hashes: set[str] = set()
    indian_rows: list[dict[str, str]] = []

    for prod in products:
        if len(indian_rows) >= 20:
            break
        code = str(prod.get("code") or "").strip()
        if not code:
            continue

        parsed = parse_off_product(prod, code)
        sugars = parsed["nutrition_per_100g"]["sugars_g"]
        allergens_list = parsed["allergens"]
        ingredients = parsed["ingredients_text"]

        has_values = (sugars is not None) or bool(allergens_list) or bool(ingredients)
        if not has_values:
            continue
        if not is_english_like(ingredients) or not is_english_like(parsed["product_name"]):
            continue

        # Search API often omits image_nutrition_url/image_ingredients_url; fetch product detail politely if needed
        img_url = parsed["image_urls"]["nutrition"] or parsed["image_urls"]["ingredients"]
        if not img_url:
            time.sleep(4.2)  # stay under 15 req/min product read limit
            detail = fetch_product_by_barcode(code)
            if detail.get("status") != "found":
                continue
            parsed = detail
            img_url = parsed["image_urls"]["nutrition"] or parsed["image_urls"]["ingredients"]

        if not img_url:
            continue

        img_kind = "nutrition" if parsed["image_urls"]["nutrition"] else "ingredients"
        sugars = parsed["nutrition_per_100g"]["sugars_g"]
        allergens_list = parsed["allergens"]
        traces_list = parsed["allergen_traces"]
        ingredients = parsed["ingredients_text"]

        try:
            img_resp = requests.get(img_url, headers=OFF_HEADERS, timeout=20)
            img_resp.raise_for_status()
            raw_bytes = img_resp.content
            with Image.open(io.BytesIO(raw_bytes)) as im:
                im.verify()
            digest = hashlib.sha256(raw_bytes).hexdigest()
            if digest in seen_hashes:
                continue
            seen_hashes.add(digest)
        except Exception as exc:
            print(f"  Skipping {code} (image download/verify failed: {exc})")
            continue

        safe_code = re.sub(r"[^A-Za-z0-9_-]", "_", code)
        img_path = IMG_OUT_DIR / f"{safe_code}_{img_kind}.jpg"
        img_path.write_bytes(raw_bytes)

        classes = [img_kind]
        if sugars is not None:
            classes.append("nutrition")
        if allergens_list:
            classes.append("allergens")
        if traces_list:
            classes.append("allergen_traces")
        if ingredients:
            classes.append("ingredients")

        indian_rows.append(
            {
                "image_path": img_path.relative_to(ROOT).as_posix(),
                "source": "indian_off",
                "annotated_classes": "|".join(classes),
                "mrp": "",
                "expiry_date": "",
                "mfg_date": "",
                "net_content": parsed["quantity"],
                "sugar_per_100g": "" if sugars is None else str(sugars),
                "allergens": ", ".join(allergens_list),
                "allergen_traces": ", ".join(traces_list),
                "notes": f"code={code}; product={parsed['product_name']}; img_type={img_kind}",
            }
        )
        print(f"  [{len(indian_rows)}/20] Saved {img_path.name} ({parsed['product_name']})")

    print(f"Downloaded & verified {len(indian_rows)} real Indian OFF label images.")

    all_rows = kept_rows + indian_rows
    with ANSWER_KEY_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ANSWER_KEY_COLS)
        writer.writeheader()
        writer.writerows(all_rows)

    # 3. Regenerate India-only 20% tuning / 80% test splits (seed=42)
    rng = random.Random(42)
    by_source: dict[str, list[dict[str, str]]] = {}
    for r in all_rows:
        by_source.setdefault(r["source"], []).append(r)

    tuning_rows: list[dict[str, str]] = []
    test_rows: list[dict[str, str]] = []
    for src_name, items in sorted(by_source.items()):
        shuffled = list(items)
        rng.shuffle(shuffled)
        n_tune = round(len(shuffled) * 0.2)
        tuning_rows.extend(shuffled[:n_tune])
        test_rows.extend(shuffled[n_tune:])

    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    for sp_path, sp_rows in (
        (SPLITS_DIR / "tuning.csv", tuning_rows),
        (SPLITS_DIR / "test.csv", test_rows),
    ):
        with sp_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=ANSWER_KEY_COLS)
            writer.writeheader()
            writer.writerows(sp_rows)

    print("\n=== UPDATED INDIA-ONLY SPLITS ===")
    print(f"Total answer_key.csv rows: {len(all_rows)}")
    for src_name, items in sorted(by_source.items()):
        t_cnt = sum(1 for r in tuning_rows if r["source"] == src_name)
        e_cnt = sum(1 for r in test_rows if r["source"] == src_name)
        print(f"  {src_name}: total={len(items)}, tuning={t_cnt}, test={e_cnt}")
    print(f"Total tuning: {len(tuning_rows)}, Total test: {len(test_rows)}")


if __name__ == "__main__":
    main()
