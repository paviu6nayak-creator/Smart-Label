"""Label verification endpoint (POST /verify)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
<<<<<<< HEAD
from fastapi.responses import Response

from backend.app.routers.report import download_verification_report
from backend.app.services.compliance import check_compliance_panels, combine_panels
from backend.app.services.ocr import ImageReadError, run_ocr
from backend.app.services.extractor import extract_fields
=======

from backend.app.services.ocr import ImageReadError, run_ocr
>>>>>>> tejas-smart-label
from backend.app.services.router import route_and_extract
from backend.app.services.validator import build_reference_from_barcode, validate_extracted

router = APIRouter(tags=["verify"])

<<<<<<< HEAD
MAX_PHOTOS = 8


@router.post("/verify")
def verify_label(
    file: list[UploadFile] = File(..., description="One or more photos of the same product"),
    barcode: str | None = Form(None),
) -> dict[str, Any]:
    """Run OCR -> Extraction -> Allergen Engine -> Reference Lookup -> Validator on photos of one product."""
    if len(file) > MAX_PHOTOS:
        raise HTTPException(status_code=400, detail=f"Upload at most {MAX_PHOTOS} photos")
    tmp_paths: list[str] = []
    try:
        for upload in file:
            content = upload.file.read()
            if not content:
                raise HTTPException(status_code=400, detail="Uploaded file is empty")
            suffix = Path(upload.filename or "label.jpg").suffix or ".jpg"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(content)
                tmp_paths.append(tmp.name)

        panels = []
        for path in tmp_paths:
            try:
                panels.append(run_ocr(path))
            except ImageReadError as exc:
                raise HTTPException(status_code=400, detail="Uploaded file is not a readable image") from exc

        # Leave out unclear photos so they do not pull down the clear ones.
        readable = [i for i, lines in enumerate(panels) if extract_fields(lines)["ocr_quality"] == "ok"]
        unreadable = [i + 1 for i in range(len(panels)) if i not in readable] if readable else list(range(1, len(panels) + 1))
        used = readable or list(range(len(panels)))
        ocr_lines = panels[used[0]] if len(used) == 1 else combine_panels([panels[i] for i in used])
        used_paths = [tmp_paths[i] for i in used]

        # With several photos the model cache is keyed on the combined text, not on one image.
        routed = route_and_extract(ocr_lines, image_path=used_paths[0] if len(used_paths) == 1 else None)
=======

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
>>>>>>> tejas-smart-label
        extracted = routed["extracted"]
        resolved_barcode = barcode or extracted.get("barcode")
        reference = build_reference_from_barcode(resolved_barcode)
        validation = validate_extracted(extracted, reference)
<<<<<<< HEAD
        compliance = check_compliance_panels(ocr_lines, extracted, reference, used_paths)

        return {
            "barcode": resolved_barcode,
            "photo_count": len(panels),
            "unreadable_photos": unreadable,
=======

        return {
            "barcode": resolved_barcode,
>>>>>>> tejas-smart-label
            "ocr_line_count": len(ocr_lines),
            "route": routed["route"],
            "field_sources": routed["field_sources"],
            "extracted": extracted,
            "reference": reference,
            "validation": validation,
<<<<<<< HEAD
            "compliance": compliance,
        }
    finally:
        for path in tmp_paths:
            if os.path.exists(path):
                os.remove(path)


@router.post("/verify/report.pdf", response_class=Response)
def verify_label_as_pdf(
    file: list[UploadFile] = File(..., description="One or more photos of the same product"),
    barcode: str | None = Form(None),
) -> Response:
    """Verify photos of one product and return the result as a downloadable PDF."""
    return download_verification_report(verify_label(file, barcode))
=======
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)
>>>>>>> tejas-smart-label
