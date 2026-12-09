"""Product lookup router."""

from fastapi import APIRouter

from backend.app.services.off_client import fetch_product_by_barcode

router = APIRouter(prefix="/product", tags=["product"])


@router.get("/{barcode}")
def get_product(barcode: str) -> dict:
    """Lookup product details from Open Food Facts by barcode."""
    return fetch_product_by_barcode(barcode)
