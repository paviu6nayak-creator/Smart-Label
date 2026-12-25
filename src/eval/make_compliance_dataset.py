"""Generate a SYNTHETIC labelled dataset for the FSSAI / Legal Metrology declaration checks.

Every label is computer drawn and all brands, numbers and addresses are made up, so the
true answer for each check is known. It does not stand in for real package photos.

    python src/eval/make_compliance_dataset.py
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent.parent
OUT_DIR = ROOT / "data" / "compliance"

NAMES = ["Choco Cream Biscuits", "Masala Oat Crackers", "Butter Cashew Cookies", "Honey Wheat Rusk", "Classic Salted Namkeen"]
CITIES = [("Peenya, Bengaluru", "560058"), ("Andheri East, Mumbai", "400069"), ("Okhla, New Delhi", "110020")]
NUTRIENTS = [
    "Energy 480 kcal", "Protein 7 g", "Carbohydrates 68 g", "Total Sugars 22 g", "Added Sugars 18 g",
    "Total Fat 20 g", "Saturated Fat 9 g", "Trans Fat 0 g", "Sodium 310 mg",
]


def build_label(rng: random.Random) -> dict:
    """Return the text lines, symbol, product name and true answers for one label."""
    name = rng.choice(NAMES)
    place, pin = rng.choice(CITIES)
    lines: list[str] = []
    truth: dict[str, bool] = {}

    def add(check: str, good: str, bad: str | None = None, chance: float = 0.6) -> None:
        """Add the correct declaration, or else leave it out or print an incomplete one."""
        present = rng.random() < chance
        truth[check] = present
        if present:
            lines.append(good)
        elif bad and rng.random() < 0.5:
            lines.append(bad)

    truth["food_name"] = rng.random() < 0.8
    lines.append(name if truth["food_name"] else "Tasty Treats")

    truth["ingredient_list"] = rng.random() < 0.8
    truth["quid_percentage"] = truth["ingredient_list"] and rng.random() < 0.6
    sweetener = rng.random() < 0.3
    imported = rng.random() < 0.3
    # The class name must accompany the INS number
    additive_ok = rng.random() < 0.6
    truth["additive_and_flavour_declaration"] = additive_ok
    additive = "emulsifier (INS 322)" if additive_ok else "INS 322"
    extra = ", sucralose sweetener (INS 955)" if sweetener else ""
    if truth["ingredient_list"]:
        share = " (60%)" if truth["quid_percentage"] else ""
        lines.append(f"Ingredients: Wheat flour{share}, sugar, milk solids")
        lines.append(f"{additive}{extra}")
    else:
        lines.append(f"Made with {additive}{extra}")

    truth["nutrition_panel"] = rng.random() < 0.6
    rows = list(NUTRIENTS)
    if not truth["nutrition_panel"]:
        rows.pop(rng.randrange(len(rows)))
    lines += ["Nutrition per 100 g", *rows]

    add("fssai_logo", "fssai", chance=0.6)
    add("fssai_licence_number", "Lic. No. 10012345000123", "Lic. No. 100123")
    add("manufacturer_details", f"Manufactured by: ABC Foods, {place} {pin}", f"Manufactured by: ABC Foods, {place}")
    add("manufacture_date", "Mfg Date: 12/2026", "Mfg Date: see bottom")
    add("expiry_or_use_by_date", "Use By: 06/2027", "Best before 6 months")
    add("allergen_contains_statement", "Contains: Wheat, Milk" + (", Cashew" if "Cashew" in name else ""), "May contain Soy")
    add("batch_or_lot_number", "Batch No: B1234")
    add("country_of_origin", "Country of Origin: Malaysia" if imported else "Country of Origin: India", chance=0.5)
    if imported:
        lines.append(f"Imported by: XYZ Traders, {place} {pin}")
        truth["manufacturer_details"] = True
    add("storage_or_usage_instructions", "Store in a cool dry place")
    truth["statutory_warning"] = False
    if sweetener:
        add("statutory_warning", "Contains artificial sweetener. Not recommended for children")
    add("mrp", "MRP Rs. 40.00", "MRP: see crimp")
    add("inclusive_of_all_taxes", "(inclusive of all taxes)")
    add("unit_sale_price", "Unit Sale Price Rs. 0.40 per g")
    add("net_quantity", "Net Weight: 100 g", "Family Pack")
    add("consumer_care_details", f"Consumer care: ABC Foods, {place} {pin}\n1800 123 4567 care@abcfoods.in", "Consumer care: 1800 123 4567 care@abcfoods.in")
    truth["month_year_of_manufacture"] = truth["manufacture_date"]

    lines = [part for line in lines for part in line.split("\n")]
    symbol = rng.choice(["vegetarian", "non_vegetarian", ""])
    truth["veg_nonveg_symbol"] = bool(symbol)
    return {"name": name, "lines": lines, "symbol": symbol, "truth": truth}


def render(label: dict, rng: random.Random, path: Path) -> None:
    """Draw the label with mild size, rotation and blur variation."""
    font = ImageFont.load_default(size=rng.choice([26, 30, 34]))
    image = Image.new("RGB", (1100, 90 + 46 * len(label["lines"])), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(label["lines"]):
        draw.text((30, 40 + 46 * i), line, font=font, fill=(20, 20, 20))
    if label["symbol"]:
        color = (0, 140, 0) if label["symbol"] == "vegetarian" else (130, 60, 30)
        draw.rectangle((980, 30, 1060, 110), outline=color, width=7)
        if label["symbol"] == "vegetarian":
            draw.ellipse((998, 48, 1042, 92), fill=color)
        else:
            draw.polygon([(1020, 47), (1044, 90), (996, 90)], fill=color)
    image = image.rotate(rng.uniform(-1.0, 1.0), expand=True, fillcolor=(255, 255, 255))
    image = image.filter(ImageFilter.GaussianBlur(rng.uniform(0.0, 0.8)))
    cv2.imwrite(str(path), cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85])


def generate(out_dir: Path = OUT_DIR, count: int = 100, seed: int = 7) -> Path:
    """Write images/ and labels.csv; the same seed gives the same labels."""
    rng = random.Random(seed)
    (out_dir / "images").mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(count):
        label = build_label(rng)
        file_name = f"images/label_{i:03d}.jpg"
        render(label, rng, out_dir / file_name)
        rows.append(
            {
                "image_path": file_name,
                "product_name": label["name"],
                "text_lines": json.dumps(label["lines"]),
                **{k: int(v) for k, v in sorted(label["truth"].items())},
            }
        )
    manifest = out_dir / "labels.csv"
    with manifest.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    print(generate(count=args.count, seed=args.seed))
