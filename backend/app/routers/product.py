
"""Product lookup router."""

from fastapi import APIRouter

from backend.app.services.off_client import fetch_product_by_barcode
from backend.app.services.validator import lookup_packsense

router = APIRouter(prefix="/product", tags=["product"])


@router.get("/{barcode}")
def get_product(barcode: str) -> dict:
    """Lookup product from PackSense first, then Open Food Facts."""

    packsense_product = lookup_packsense(barcode)

    if packsense_product:
        return {
            "status": "found",
            "source": "packsense",
            "code": barcode,
            **packsense_product,
        }

    result = fetch_product_by_barcode(barcode)
    result["source"] = "open_food_facts"
    return result
