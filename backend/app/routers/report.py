"""PDF report download endpoint."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Body
from fastapi.responses import Response

from backend.app.services.report_generator import build_verification_pdf

router = APIRouter(tags=["reports"])


@router.post("/report.pdf", response_class=Response)
def download_verification_report(
    verification: dict[str, Any] = Body(...),
) -> Response:
    """Create a downloadable PDF from the JSON returned by `POST /verify`."""
    pdf = build_verification_pdf(verification)
    timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="smart-product-verification-report-{timestamp}.pdf"'},
    )
