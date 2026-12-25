"""Label verification endpoint (POST /verify)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from backend.app.routers.report import download_verification_report
from backend.app.services.compliance import check_compliance
from backend.app.services.ocr import ImageReadError, run_ocr
from backend.app.services.router import route_and_extract
from backend.app.services.validator import build_reference_from_barcode, validate_extracted

router = APIRouter(tags=["verify"])


@router.post("/verify")
def verify_label(
    file: UploadFile = File(...),
    barcode: str | None = Form(None),
) -> dict[str, Any]:
    """Run OCR -> Extraction -> Allergen Engine -> Reference Lookup -> Validator on an uploaded label image."""
    suffix = Path(file.filename or "label.jpg").suffix or ".jpg"
    tmp_path = ""
    try:
        content = file.file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        try:
            ocr_lines = run_ocr(tmp_path)
        except ImageReadError as exc:
            raise HTTPException(status_code=400, detail="Uploaded file is not a readable image") from exc
        routed = route_and_extract(ocr_lines, image_path=tmp_path)
        extracted = routed["extracted"]
        resolved_barcode = barcode or extracted.get("barcode")
        reference = build_reference_from_barcode(resolved_barcode)
        validation = validate_extracted(extracted, reference)
        compliance = check_compliance(ocr_lines, extracted, reference, image_path=tmp_path)

        return {
            "barcode": resolved_barcode,
            "ocr_line_count": len(ocr_lines),
            "route": routed["route"],
            "field_sources": routed["field_sources"],
            "extracted": extracted,
            "reference": reference,
            "validation": validation,
            "compliance": compliance,
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@router.post("/verify/report.pdf", response_class=Response)
def verify_label_as_pdf(
    file: UploadFile = File(...),
    barcode: str | None = Form(None),
) -> Response:
    """Verify an uploaded label image and return the result as a downloadable PDF."""
    return download_verification_report(verify_label(file, barcode))
