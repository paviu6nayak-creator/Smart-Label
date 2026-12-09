"""Dataset preparation script for Smart Label (Prompt 3).

Builds:
1. data/answer_key.csv (combined manifest from flipkart/legal_metrology and vifoodlabel)
2. data/splits/tuning.csv and data/splits/test.csv (20% / 80% per source, seed=42)
3. data/packsense_india_usable.csv (cleaned & deduplicated PackSense India CSV)

Does NOT modify anything inside datasets/.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import re
from pathlib import Path

import pandas as pd
from PIL import Image
import yaml

ROOT = Path(__file__).resolve().parent.parent
DATASETS_DIR = ROOT / "datasets"
DATA_DIR = ROOT / "data"
SPLITS_DIR = DATA_DIR / "splits"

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


def is_na_like(val: object) -> bool:
    if val is None:
        return True
    s = str(val).strip()
    return s == "" or s.upper() in {"NA", "N/A", "NULL", "NONE"}


def normalize_text(val: object) -> str:
    if is_na_like(val):
        return ""
    return re.sub(r"\s+", " ", str(val).strip())


def normalize_date(val: object) -> str:
    """Normalize calendar dates (DD/MM/YYYY, DD.MM.YYYY, DD-MM-YYYY, DD.MM.YY) to YYYY-MM-DD when possible."""
    s = normalize_text(val)
    if not s:
        return ""
    m = re.fullmatch(r"(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{2,4})", s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m_iso = re.fullmatch(r"(\d{4})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{1,2})", s)
    if m_iso:
        y, mo, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    return s


def _split_allergen_items(phrase: str) -> list[str]:
    """Split an allergen clause into normalized lowercase items."""
    phrase = phrase.strip().rstrip(".")
    phrase = re.sub(r"\s+(?:và|and|hoặc|or)\s+", ", ", phrase, flags=re.IGNORECASE)
    items: list[str] = []
    for part in re.split(r"[,;]+", phrase):
        item = re.sub(r"\s+", " ", part).strip(" .:-")
        item = item.lower()
        if item and not is_na_like(item):
            items.append(item)
    return items


def extract_vifoodlabel_allergens(warnings: list[str] | None) -> tuple[str, str]:
    """Extract lowercase comma-separated allergens and allergen_traces from ViFoodLabel warnings."""
    if not warnings:
        return "", ""

    allergens: list[str] = []
    traces: list[str] = []

    for w in warnings:
        text = normalize_text(w)
        if not text:
            continue
        clauses = re.split(
            r"(?=(?:có thể chứa(?:\s+vết)?|may contain(?:\s+traces\s+of)?|dây chuyền[^.]*chứa))",
            text,
            flags=re.IGNORECASE,
        )
        for clause in clauses:
            c = clause.strip(" ,.")
            if not c:
                continue
            m_trace = re.search(
                r"(?:có thể chứa(?:\s+vết)?|may contain(?:\s+traces\s+of)?|dây chuyền[^.]*?chứa)\s*:?\s*(.+)",
                c,
                flags=re.IGNORECASE,
            )
            if m_trace:
                for it in _split_allergen_items(m_trace.group(1)):
                    if it not in traces:
                        traces.append(it)
                continue
            m_cont = re.search(
                r"(?:sản phẩm\s+)?(?:có\s+)?(?:chứa|contains?)\s*:?\s*(.+)",
                c,
                flags=re.IGNORECASE,
            )
            if m_cont:
                for it in _split_allergen_items(m_cont.group(1)):
                    if it not in allergens:
                        allergens.append(it)

    return ", ".join(allergens), ", ".join(traces)


def image_sha256_if_valid(path: Path) -> str | None:
    """Verify image is readable via PIL and return SHA-256 hex digest, or None if corrupt."""
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return None
        with Image.open(path) as im:
            im.verify()
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def collect_flipkart_rows() -> list[dict[str, str]]:
    base = DATASETS_DIR / "flipkart" / "legal_metrology"
    with (base / "data.yaml").open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    names: list[str] = cfg["names"]

    rows: list[dict[str, str]] = []
    for split_dir in ("train", "valid"):
        img_dir = base / split_dir / "images"
        lbl_dir = base / split_dir / "labels"
        if not img_dir.exists():
            continue
        for img_path in sorted(img_dir.iterdir()):
            if img_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
                continue
            lbl_path = lbl_dir / f"{img_path.stem}.txt"
            cls_ids: set[int] = set()
            if lbl_path.exists():
                for line in lbl_path.read_text(encoding="utf-8").splitlines():
                    parts = line.strip().split()
                    if parts:
                        cls_ids.add(int(parts[0]))
            cls_names = sorted({names[i] for i in cls_ids if 0 <= i < len(names)})
            rows.append(
                {
                    "image_path": img_path.relative_to(ROOT).as_posix(),
                    "source": "flipkart_legal_metrology",
                    "annotated_classes": "|".join(cls_names),
                    "mrp": "",
                    "expiry_date": "",
                    "mfg_date": "",
                    "net_content": "",
                    "sugar_per_100g": "",
                    "allergens": "",
                    "allergen_traces": "",
                    "notes": f"orig_split={split_dir}; bbox_only",
                }
            )
    return rows


def collect_vifoodlabel_rows() -> list[dict[str, str]]:
    base = (
        DATASETS_DIR
        / "vifoodlabel"
        / "ViFoodLabel A Vietnamese Food Product Label Datase"
        / "ViFoodLabel A Vietnamese Food Product Label Datase"
    )
    img_dir = base / "images"
    lbl_dir = base / "labels"

    rows: list[dict[str, str]] = []
    for img_path in sorted(img_dir.iterdir()):
        if img_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            continue
        lbl_path = lbl_dir / f"{img_path.stem}.json"
        if not lbl_path.exists():
            continue
        data = json.loads(lbl_path.read_text(encoding="utf-8"))
        present_fields = [
            k
            for k, v in data.items()
            if v is not None and v != "" and v != [] and not is_na_like(v)
        ]
        sugar_raw = []
        for entry in data.get("nutrition") or []:
            nm = str(entry.get("name", "")).lower()
            if "đường" in nm or "sugar" in nm:
                sugar_raw.append(f"{entry.get('name')}: {entry.get('value')}")

        allergens, allergen_traces = extract_vifoodlabel_allergens(data.get("warning"))

        note_parts = ["transcribed_json_vietnamese"]
        if sugar_raw:
            note_parts.append("sugar_basis_unspecified(" + "; ".join(sugar_raw) + ")")

        rows.append(
            {
                "image_path": img_path.relative_to(ROOT).as_posix(),
                "source": "vifoodlabel",
                "annotated_classes": "|".join(present_fields),
                "mrp": "",
                "expiry_date": normalize_date(data.get("expiry_date")),
                "mfg_date": normalize_date(data.get("mfg_date")),
                "net_content": normalize_text(data.get("net_weight")),
                "sugar_per_100g": "",
                "allergens": allergens,
                "allergen_traces": allergen_traces,
                "notes": "; ".join(note_parts),
            }
        )
    return rows


def build_answer_key_and_splits() -> None:
    raw_rows = collect_flipkart_rows() + collect_vifoodlabel_rows()
    seen_hashes: dict[str, str] = {}
    corrupt_removed = 0
    duplicate_removed = 0
    clean_rows: list[dict[str, str]] = []

    for row in raw_rows:
        abs_img = ROOT / row["image_path"]
        digest = image_sha256_if_valid(abs_img)
        if digest is None:
            corrupt_removed += 1
            continue
        if digest in seen_hashes:
            duplicate_removed += 1
            continue
        seen_hashes[digest] = row["image_path"]
        clean_rows.append(row)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SPLITS_DIR.mkdir(parents=True, exist_ok=True)

    answer_key_path = DATA_DIR / "answer_key.csv"
    with answer_key_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ANSWER_KEY_COLS)
        writer.writeheader()
        writer.writerows(clean_rows)

    rng = random.Random(42)
    by_source: dict[str, list[dict[str, str]]] = {}
    for row in clean_rows:
        by_source.setdefault(row["source"], []).append(row)

    tuning_rows: list[dict[str, str]] = []
    test_rows: list[dict[str, str]] = []
    for src_name, items in sorted(by_source.items()):
        shuffled = list(items)
        rng.shuffle(shuffled)
        n_tune = round(len(shuffled) * 0.2)
        tuning_rows.extend(shuffled[:n_tune])
        test_rows.extend(shuffled[n_tune:])

    for split_path, split_rows in (
        (SPLITS_DIR / "tuning.csv", tuning_rows),
        (SPLITS_DIR / "test.csv", test_rows),
    ):
        with split_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=ANSWER_KEY_COLS)
            writer.writeheader()
            writer.writerows(split_rows)

    print("=== IMAGE MANIFEST & SPLITS ===")
    print(f"Total raw images: {len(raw_rows)}")
    print(f"Corrupted/unreadable removed: {corrupt_removed}")
    print(f"Exact duplicates removed: {duplicate_removed}")
    print(f"Clean answer_key.csv rows: {len(clean_rows)}")
    for src_name, items in sorted(by_source.items()):
        t_cnt = sum(1 for r in tuning_rows if r["source"] == src_name)
        e_cnt = sum(1 for r in test_rows if r["source"] == src_name)
        a_cnt = sum(1 for r in items if r["allergens"])
        tr_cnt = sum(1 for r in items if r["allergen_traces"])
        print(f"  {src_name}: total={len(items)}, tuning={t_cnt}, test={e_cnt}, with_allergens={a_cnt}, with_traces={tr_cnt}")


def prepare_packsense() -> None:
    src_csv = DATASETS_DIR / "packsense" / "india_products.csv"
    out_csv = DATA_DIR / "packsense_india_usable.csv"

    df = pd.read_csv(src_csv, dtype={"code": str}, keep_default_na=True, low_memory=False)
    raw_count = len(df)
    print("\n=== PACKSENSE COLUMNS ===")
    print(f"Total columns ({len(df.columns)}): {list(df.columns)}")

    df["code"] = df["code"].fillna("").astype(str).str.strip()
    placeholder_mask = (
        (df["code"] == "")
        | df["code"].str.fullmatch(r"0+")
        | df["code"].str.upper().isin(["NA", "N/A", "NONE", "NULL", "UNKNOWN"])
    )
    df = df[~placeholder_mask].copy()
    after_placeholder = len(df)

    df["_completeness"] = df.notna().sum(axis=1)
    df = df.sort_values("_completeness", ascending=False, kind="mergesort")
    df = df.drop_duplicates(subset=["code"], keep="first").drop(columns=["_completeness"])
    df = df.sort_values("code", kind="mergesort").reset_index(drop=True)

    df.to_csv(out_csv, index=False)

    ind_mask = df["code"].str.startswith("890")
    print("\n=== PACKSENSE USABLE ===")
    print(f"Raw rows: {raw_count}")
    print(f"After dropping empty/placeholder barcodes: {after_placeholder} (dropped {raw_count - after_placeholder})")
    print(f"After deduplication by code: {len(df)}")
    print(f"Usable Indian 890... barcodes: {int(ind_mask.sum())}")

    def missing_rate(col: str) -> str:
        if col not in df.columns:
            return "100.00% (column not present in CSV)"
        s = df[col]
        miss = (
            s.isna()
            | (s.astype(str).str.strip() == "")
            | (s.astype(str).str.strip().str.lower().isin(["unknown", "none", "na", "n/a"]))
        )
        return f"{miss.mean() * 100:.2f}% ({int(miss.sum())}/{len(df)})"

    print("Missing rates (all usable rows):")
    for label, col in [
        ("product_name", "product_name"),
        ("brands", "brands"),
        ("ingredients_text", "ingredients_text"),
        ("allergens_tags", "allergens_tags"),
        ("traces_tags", "traces_tags"),
        ("added_sugars", "added_sugars"),
        ("energy_kcal", "energy_kcal"),
        ("energy_kj", "energy_kj"),
        ("fat", "fat"),
        ("saturated_fat", "saturated_fat"),
        ("carbohydrates", "carbohydrates"),
        ("sugars", "sugars"),
        ("fiber", "fiber"),
        ("proteins", "proteins"),
        ("salt", "salt"),
        ("sodium", "sodium"),
    ]:
        print(f"  {label}: {missing_rate(col)}")


if __name__ == "__main__":
    build_answer_key_and_splits()
    prepare_packsense()
