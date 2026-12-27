"""Product lookup router."""

from fastapi import APIRouter, HTTPException

from backend.app.services.off_client import fetch_product_by_barcode
from backend.app.services.validator import lookup_packsense, normalize_barcode, packsense_product

router = APIRouter(prefix="/product", tags=["product"])


@router.get("/{barcode}")
def get_product(barcode: str) -> dict:
    """Look up a product in PackSense first, filling any gaps from Open Food Facts."""
    code = normalize_barcode(barcode)
    if not code.isdigit() or not 6 <= len(code) <= 14:
        raise HTTPException(status_code=400, detail="A barcode is 6 to 14 digits")

    row = lookup_packsense(code)
    local = packsense_product(row) if row else None
    online = fetch_product_by_barcode(code)

    # A PackSense row without a product name has nothing useful to show.
    if not local or not local["product_name"]:
        return {**online, "source": "Open Food Facts"}
    if online.get("status") != "found":
        return {**local, "status": "found", "code": code, "source": "PackSense"}

    merged = {**online, "code": code, "source": "PackSense + Open Food Facts"}
    for key in ("product_name", "brands", "quantity"):
        merged[key] = local[key] or online.get(key)
    merged["allergens"] = sorted(set(online.get("allergens") or []) | set(local["allergens"]))
    merged["nutrition_per_100g"] = {
        key: value if value is not None else local["nutrition_per_100g"].get(key)
        for key, value in online["nutrition_per_100g"].items()
    }
    return merged
