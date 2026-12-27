
"""Evaluate extraction on all manually labelled Indian food products.

Uses existing OCR cache files. Supports multiple photos per product,
separated by "|" in image_path.

Does not modify the dataset, answer key, tuning split,
or independent test split.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.extractor import extract_fields
from backend.app.services.allergen_engine import map_tags_to_fssai
from backend.app.services.compliance import combine_panels


ANSWER_KEY = ROOT / "data" / "answer_key.csv"
CACHE_DIR = ROOT / "data" / "ocr_cache"
REPORT = ROOT / "reports" / "indian_label_evaluation.md"

FIELDS = (
    "net_content",
    "sugar_per_100g",
    "allergens",
    "allergen_traces",
)

NUMERIC_TOLERANCE = 0.1


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    with path.open("r", encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def is_labelled(value: Any) -> bool:
    return value is not None and str(value).strip() != ""


def cache_path_for(image_path: str) -> Path:
    digest = hashlib.md5(
        image_path.encode("utf-8")
    ).hexdigest()[:12]

    stem = Path(image_path).stem

    return CACHE_DIR / f"{stem}_{digest}.json"


def numeric_value(value: Any) -> float | None:
    if value is None:
        return None

    match = re.search(
        r"-?\d+(?:\.\d+)?",
        str(value).replace(",", ""),
    )

    if not match:
        return None

    return float(match.group())


def normalize_quantity(value: Any) -> tuple[float, str] | None:
    if not is_labelled(value):
        return None

    text = str(value).lower().strip().replace(",", "")

    match = re.search(
        r"(\d+(?:\.\d+)?)\s*"
        r"(kg|kgs|g|gm|gms|grams?|mg|ml|milliliters?|"
        r"millilitres?|l|ltr|liters?|litres?)\b",
        text,
    )

    # Values without units are not safely comparable.
    if not match:
        return None

    amount = float(match.group(1))
    unit = match.group(2)

    if unit in {"kg", "kgs"}:
        return amount * 1000, "g"

    if unit in {"g", "gm", "gms", "gram", "grams"}:
        return amount, "g"

    if unit == "mg":
        return amount / 1000, "g"

    if unit in {
        "l", "ltr", "liter", "litre", "liters", "litres"
    }:
        return amount * 1000, "ml"

    return amount, "ml"


def normalize_allergens(value: Any) -> set[str]:
    if not is_labelled(value):
        return set()

    mapped = map_tags_to_fssai(str(value))

    if isinstance(mapped, dict):
        mapped = mapped.keys()

    if isinstance(mapped, str):
        mapped = [mapped]

    return {
        str(item).strip().lower()
        for item in (mapped or [])
        if str(item).strip()
    }


def get_detected_allergens(extracted: dict) -> set[str]:
    data = extracted.get("allergens", {})

    detected = []

    for key in (
        "declared_allergens",
        "inferred_from_ingredients",
    ):
        values = data.get(key, []) or []

        if isinstance(values, str):
            values = [values]

        detected.extend(values)

    return {
        str(item).strip().lower()
        for item in detected
        if str(item).strip()
    }


def get_detected_traces(extracted: dict) -> set[str]:
    data = extracted.get("allergens", {})
    values = data.get("trace_allergens", []) or []

    if isinstance(values, str):
        values = [values]

    return {
        str(item).strip().lower()
        for item in values
        if str(item).strip()
    }


def compare_field(
    field: str,
    expected: Any,
    extracted: dict,
) -> tuple[bool | None, Any]:
    """Return correctness and prediction. None means not comparable."""

    if field == "net_content":
        predicted = (
            extracted.get("legal_metrology", {}).get("net_content")
        )

        expected_value = normalize_quantity(expected)
        predicted_value = normalize_quantity(predicted)

        if expected_value is None:
            return None, predicted

        if predicted_value is None:
            return False, predicted

        same_unit = expected_value[1] == predicted_value[1]

        close_amount = (
            abs(expected_value[0] - predicted_value[0])
            <= NUMERIC_TOLERANCE
        )

        return same_unit and close_amount, predicted

    if field == "sugar_per_100g":
        predicted = (
            extracted.get("nutrition_per_100g", {}).get("sugars_g")
        )

        expected_number = numeric_value(expected)
        predicted_number = numeric_value(predicted)

        if expected_number is None:
            return None, predicted

        if predicted_number is None:
            return False, predicted

        return (
            abs(expected_number - predicted_number)
            <= NUMERIC_TOLERANCE,
            predicted,
        )

    if field == "allergens":
        expected_set = normalize_allergens(expected)
        predicted_set = get_detected_allergens(extracted)

        if not expected_set:
            return None, sorted(predicted_set)

        return expected_set == predicted_set, sorted(predicted_set)

    if field == "allergen_traces":
        expected_set = normalize_allergens(expected)
        predicted_set = get_detected_traces(extracted)

        if not expected_set:
            return None, sorted(predicted_set)

        return expected_set == predicted_set, sorted(predicted_set)

    return None, None


def load_product_panels(
    image_path: str,
) -> tuple[list[list[dict[str, Any]]] | None, list[str]]:
    """Load every photo cache for one product.

    A product is evaluated only when every required photo has a
    readable JSON cache containing a list of OCR line dictionaries.
    """

    image_paths = [
        path.strip()
        for path in image_path.split("|")
        if path.strip()
    ]

    if not image_paths:
        return None, [image_path]

    panels: list[list[dict[str, Any]]] = []
    missing: list[str] = []

    for photo_path in image_paths:
        cache_path = cache_path_for(photo_path)

        if not cache_path.is_file():
            missing.append(photo_path)
            continue

        try:
            cache_data = json.loads(
                cache_path.read_text(encoding="utf-8")
            )
        except (json.JSONDecodeError, OSError):
            missing.append(photo_path)
            continue

        if not isinstance(cache_data, dict):
            missing.append(photo_path)
            continue

        lines = cache_data.get("lines")

        if (
            not isinstance(lines, list)
            or any(not isinstance(line, dict) for line in lines)
        ):
            missing.append(photo_path)
            continue

        panels.append(lines)

    if missing:
        return None, missing

    return panels, []


def main() -> None:
    answer_rows = read_csv(ANSWER_KEY)

    # Use only Indian records with at least one evaluated annotation.
    rows = [
        row
        for row in answer_rows
        if row.get("source", "").strip() == "indian_off"
        and any(is_labelled(row.get(field, "")) for field in FIELDS)
    ]

    stats = {
        field: Counter()
        for field in FIELDS
    }

    quality_counts: Counter[str] = Counter()
    missing_cache: list[str] = []
    mismatches: list[dict[str, Any]] = []
    unscorable: list[dict[str, Any]] = []

    processed_products = 0
    processed_photos = 0

    for row in rows:
        image_path = row["image_path"]

        panels, missing = load_product_panels(image_path)

        if panels is None:
            missing_cache.extend(missing)
            continue

        # Combine OCR lines from all photos of this product.
        combined_lines = combine_panels(panels)

        # Extract the product once using all available photo evidence.
        extracted = extract_fields(combined_lines)

        processed_products += 1
        processed_photos += len(panels)

        quality = extracted.get("ocr_quality", "unknown")
        quality_counts[str(quality)] += 1

        for field in FIELDS:
            expected = row.get(field, "")

            if not is_labelled(expected):
                continue

            correct, predicted = compare_field(
                field,
                expected,
                extracted,
            )

            if correct is None:
                stats[field]["unscorable"] += 1

                unscorable.append({
                    "image": image_path,
                    "field": field,
                    "expected": expected,
                    "predicted": predicted,
                })
                continue

            stats[field]["labelled"] += 1

            if predicted is None or predicted == "" or predicted == []:
                stats[field]["missed"] += 1

            if correct:
                stats[field]["correct"] += 1
            else:
                stats[field]["incorrect"] += 1

                mismatches.append({
                    "image": image_path,
                    "field": field,
                    "expected": expected,
                    "predicted": predicted,
                })

    # Build report.
    report = [
        "# Smart Label Indian Label Evaluation",
        "",
        f"- Indian labelled records found: {len(rows)}",
        f"- Products successfully evaluated: {processed_products}",
        f"- Photos included in evaluation: {processed_photos}",
        f"- Products skipped due to missing or unreadable OCR caches: "
        f"{len(set(missing_cache))}",
        f"- Missing or unreadable photo paths: {len(missing_cache)}",
        f"- OCR quality counts: {dict(quality_counts)}",
        "",
        "This is a development evaluation on manually labelled Indian "
        "records. It is not an independent test-set accuracy score.",
        "",
        "Each product is evaluated once using the combined OCR lines "
        "from all its photos. Products with incomplete photo caches "
        "are skipped.",
        "",
        "## Field results",
        "",
        "| Field | Comparable labels | Correct | Incorrect | Missed | "
        "Unscorable | Accuracy | Coverage |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for field in FIELDS:
        item = stats[field]

        labelled = item["labelled"]
        correct = item["correct"]
        incorrect = item["incorrect"]
        missed = item["missed"]
        unscorable_count = item["unscorable"]

        if labelled:
            accuracy = f"{correct / labelled * 100:.1f}%"
            coverage = (
                f"{(labelled - missed) / labelled * 100:.1f}%"
            )
        else:
            accuracy = "N/A"
            coverage = "N/A"

        report.append(
            f"| {field} | {labelled} | {correct} | {incorrect} | "
            f"{missed} | {unscorable_count} | {accuracy} | "
            f"{coverage} |"
        )

    report.extend([
        "",
        "Accuracy = correct / comparable labelled examples.",
        "",
        "Coverage = non-empty predictions / comparable labelled examples.",
        "",
        "Unscorable values are excluded from accuracy and coverage.",
        "",
        "## Incorrect or missed predictions",
        "",
    ])

    if mismatches:
        for item in mismatches:
            report.extend([
                f"- Image: `{item['image']}`",
                f"  - Field: `{item['field']}`",
                f"  - Expected: `{item['expected']}`",
                f"  - Predicted: `{item['predicted']}`",
            ])
    else:
        report.append("No comparable incorrect predictions.")

    report.extend([
        "",
        "## Unscorable annotations",
        "",
    ])

    if unscorable:
        for item in unscorable:
            report.extend([
                f"- Image: `{item['image']}`",
                f"  - Field: `{item['field']}`",
                f"  - Annotation: `{item['expected']}`",
                f"  - Prediction: `{item['predicted']}`",
            ])
    else:
        report.append("None.")

    report.extend([
        "",
        "## Missing OCR caches",
        "",
    ])

    if missing_cache:
        report.extend(f"- `{path}`" for path in missing_cache)
    else:
        report.append("None.")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(report) + "\n", encoding="utf-8")

    print("\n".join(report))
    print(f"\nReport saved to: {REPORT}")


if __name__ == "__main__":
    main()
