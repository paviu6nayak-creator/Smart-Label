"""Make blank answer sheets for your own product photos.

Put the photos of each product in its own folder, then run the script:

    data/my_photos/maggi/front.jpg, back.jpg, side.jpg
    python src/make_answer_sheet.py

It writes tuning.csv (about two thirds) and holdout.csv (about one third).
Fill each check with 1 (present), 0 (absent) or leave it blank.
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.fetch_off_india import CHECKS  # noqa: E402

PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp"}


def make_sheets(folder: Path, seed: int = 42) -> dict[str, int]:
    """Write the two sheets and return the number of products in each."""
    products = []
    for product in sorted(p for p in folder.iterdir() if p.is_dir()):
        photos = sorted(f for f in product.iterdir() if f.suffix.lower() in PHOTO_TYPES)
        if photos:
            paths = "|".join(f"{product.name}/{f.name}" for f in photos)
            products.append({"image_path": paths, "product_name": product.name})
    if not products:
        raise SystemExit(f"No product folders with photos in {folder}")
    existing = [n for n in ("tuning.csv", "holdout.csv") if (folder / n).exists()]
    if existing:
        raise SystemExit(f"{', '.join(existing)} already exists; move it first so your answers are not lost")

    random.Random(seed).shuffle(products)
    held = len(products) // 3
    counts = {}
    for name, rows in (("holdout", products[:held]), ("tuning", products[held:])):
        with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["image_path", "product_name", *CHECKS])
            writer.writeheader()
            writer.writerows({**row, **{c: "" for c in CHECKS}} for row in rows)
        counts[name] = len(rows)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", type=Path, default=ROOT / "data" / "my_photos")
    print(make_sheets(parser.parse_args().folder))
