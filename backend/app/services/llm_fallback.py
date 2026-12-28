"""Optional LLM fallback service (Gemini / Groq / 'none') with strict JSON validation, 429 retry & caching."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from datetime import date
from pathlib import Path
from typing import Any

import requests
from pydantic import BaseModel, ValidationError

from backend.app import config

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"
GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"

LLM_TIMEOUT_SEC = 25
TARGET_FIELDS = ("mrp", "expiry_date", "net_content", "sugar_per_100g")


class FallbackFieldsSchema(BaseModel):
    mrp: str = ""
    expiry_date: str = ""
    net_content: str = ""
    sugar_per_100g: str = ""


def compute_image_hash(image_path: str | None, ocr_lines: list[dict[str, Any]]) -> str:
    """Compute SHA-256 of image file if available, else deterministic hash of OCR text."""
    if image_path and Path(image_path).is_file():
        h = hashlib.sha256()
        with Path(image_path).open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    payload = json.dumps([str(x.get("text") or "") for x in ocr_lines], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def validate_and_sanitize_model_output(raw_dict: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    """Validate strict JSON schema; return (accepted_fields, rejected_fields_with_reason)."""
    if not isinstance(raw_dict, dict):
        return {}, {"_schema": "expected a JSON object"}
    if set(raw_dict) - set(TARGET_FIELDS):
        return {}, {"_schema": "unexpected fields in model output"}
    try:
        coerced = {k: ("" if raw_dict.get(k) is None else str(raw_dict.get(k)).strip()) for k in TARGET_FIELDS}
        parsed = FallbackFieldsSchema(**coerced)
    except ValidationError as exc:
        return {}, {"_schema": str(exc)}

    clean: dict[str, str] = {}
    rejected: dict[str, str] = {}

    if parsed.mrp:
        # The prompt requests a plain number. Do not salvage a number embedded
        # in arbitrary text (for example, "MRP 45 and sugar 12").
        m = re.fullmatch(r"([0-9]+(?:\.[0-9]{1,2})?)", parsed.mrp)
        if m and 1.0 <= float(m.group(1)) <= 50000.0:
            clean["mrp"] = str(float(m.group(1)))
        else:
            rejected["mrp"] = f"invalid/out_of_range({parsed.mrp!r})"

    if parsed.expiry_date:
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", parsed.expiry_date):
                raise ValueError("expected YYYY-MM-DD")
            date.fromisoformat(parsed.expiry_date)
            clean["expiry_date"] = parsed.expiry_date
        except ValueError:
            rejected["expiry_date"] = f"invalid_date({parsed.expiry_date!r})"

    if parsed.net_content:
        m_net = re.fullmatch(
            r"([0-9]+(?:\.[0-9]+)?)\s*(kg|gm|g|ml|ltr|l)",
            parsed.net_content.lower(),
        )
        if m_net and 0.0 < float(m_net.group(1)) <= 100000.0:
            unit = {"gm": "g", "ltr": "l"}.get(m_net.group(2), m_net.group(2))
            clean["net_content"] = f"{m_net.group(1)} {unit}"
        else:
            rejected["net_content"] = f"invalid_unit({parsed.net_content!r})"

    if parsed.sugar_per_100g:
        m_sug = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(?:g|gm)?", parsed.sugar_per_100g.lower())
        if m_sug and 0.0 <= float(m_sug.group(1)) <= 100.0:
            clean["sugar_per_100g"] = str(float(m_sug.group(1)))
        else:
            rejected["sugar_per_100g"] = f"invalid/out_of_range({parsed.sugar_per_100g!r})"

    return clean, rejected


def _parse_json_from_text(text: str) -> dict[str, Any] | None:
    s = text.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except ValueError:
        return None


def list_available_models(provider: str, api_key: str) -> list[str]:
    """Query provider's models endpoint when a model returns 404/not-found."""
    try:
        if provider == "gemini":
            r = requests.get(GEMINI_MODELS_URL, params={"key": api_key}, timeout=15)
            if r.status_code == 200:
                return [m.get("name", "").replace("models/", "") for m in r.json().get("models", [])[:20]]
        elif provider == "groq":
            r = requests.get(
                GROQ_MODELS_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=15,
            )
            if r.status_code == 200:
                return [m.get("id", "") for m in r.json().get("data", [])[:20]]
    except Exception:
        pass
    return []


def _build_prompt(ocr_lines: list[dict[str, Any]], missing_fields: list[str]) -> str:
    ocr_text = "\n".join(str(x.get("text") or "") for x in ocr_lines if str(x.get("text") or "").strip())
    return (
        "Extract ONLY the requested food-label fields from the OCR text below. "
        "Return STRICT JSON with exactly these 4 string keys and no other text: "
        '{"mrp":"","expiry_date":"","net_content":"","sugar_per_100g":""}. '
        "Use empty string if a field is not clearly present. "
        "Format expiry_date as YYYY-MM-DD, mrp as plain number, net_content as '<num> <g|kg|ml|l>', "
        "and sugar_per_100g as plain number (grams per 100g/100ml). "
        f"Requested fields: {', '.join(missing_fields)}.\n\nOCR TEXT:\n{ocr_text}"
    )


def _encode_upscaled_image_b64(image_path: str | None) -> str | None:
    """Upscale and encode image as JPEG base64 for vision fallback if readable."""
    if not image_path or not Path(image_path).is_file():
        return None
    try:
        import cv2
        from backend.app.services.ocr import _load_and_resize_image

        img = _load_and_resize_image(image_path)
        ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        if not ok:
            return None
        return base64.b64encode(buf.tobytes()).decode("ascii")
    except Exception:
        return None


def _call_single_provider(
    provider: str,
    prompt: str,
    api_key: str | None = None,
    max_retries: int = 3,
    image_b64: str | None = None,
) -> dict[str, Any]:
    """Call Gemini or Groq once (with 429 retry) and return raw result dict."""
    key = api_key if api_key is not None else (
        config.GEMINI_API_KEY if provider == "gemini" else config.GROQ_API_KEY
    )
    if not key:
        return {"status": "error", "error": f"{provider.upper()}_API_KEY not configured", "latency_sec": 0.0}

    t0 = time.perf_counter()
    for attempt in range(max_retries + 1):
        try:
            if provider == "gemini":
                url = GEMINI_ENDPOINT.format(model=config.GEMINI_MODEL)
                parts: list[dict[str, Any]] = [{"text": prompt}]
                if image_b64:
                    parts.append({"inline_data": {"mime_type": "image/jpeg", "data": image_b64}})
                resp = requests.post(
                    url,
                    params={"key": key},
                    json={
                        "contents": [{"parts": parts}],
                        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
                    },
                    timeout=LLM_TIMEOUT_SEC,
                )
            elif provider == "groq":
                resp = requests.post(
                    GROQ_ENDPOINT,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json={
                        "model": config.GROQ_MODEL,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.0,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=LLM_TIMEOUT_SEC,
                )
            else:
                return {"status": "error", "error": f"Unsupported provider: {provider}", "latency_sec": 0.0}

            if resp.status_code == 429 and attempt < max_retries:
                wait_s = float(resp.headers.get("Retry-After", 2 ** (attempt + 1)))
                time.sleep(min(wait_s, 15.0))
                continue

            latency = round(time.perf_counter() - t0, 3)
            if resp.status_code == 404:
                avail = list_available_models(provider, key)
                return {
                    "status": "error",
                    "error": f"HTTP 404 model not found",
                    "available_models": avail,
                    "latency_sec": latency,
                }
            if resp.status_code >= 400:
                return {"status": "error", "error": f"HTTP {resp.status_code}: {resp.text[:200]}", "latency_sec": latency}

            payload = resp.json()
            if provider == "gemini":
                cand_text = (
                    payload.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
            else:
                cand_text = payload.get("choices", [{}])[0].get("message", {}).get("content", "")

            raw_obj = _parse_json_from_text(cand_text)
            if raw_obj is None:
                return {"status": "invalid_json", "raw_text": cand_text[:200], "latency_sec": latency}

            return {"status": "ok", "raw_fields": raw_obj, "latency_sec": latency}
        except requests.Timeout:
            if attempt < max_retries:
                time.sleep(2.0)
                continue
            return {"status": "error", "error": "Request timed out", "latency_sec": round(time.perf_counter() - t0, 3)}
        except requests.RequestException as exc:
            return {"status": "error", "error": f"Request failed: {exc}", "latency_sec": round(time.perf_counter() - t0, 3)}
        except ValueError as exc:
            return {"status": "error", "error": f"Invalid JSON response: {exc}", "latency_sec": round(time.perf_counter() - t0, 3)}

    return {"status": "error", "error": "Max retries exceeded", "latency_sec": round(time.perf_counter() - t0, 3)}


def call_llm_fallback(
    ocr_lines: list[dict[str, Any]],
    missing_fields: list[str],
    image_path: str | None = None,
    provider: str | None = None,
    api_key: str | None = None,
    fallback_provider: str | None = None,
) -> dict[str, Any]:
    """Call configured LLM fallback (with optional secondary fallback) and disk caching."""
    active_provider = (provider or config.LLM_PROVIDER).strip().lower()
    if active_provider == "none":
        return {"status": "disabled", "cached": False, "provider_used": "none", "fields": {}, "rejected": {}, "latency_sec": 0.0}

    img_hash = compute_image_hash(image_path, ocr_lines)
    cache_dir = config.LLM_CACHE_DIR
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{active_provider}_{img_hash}.json"

    if cache_path.exists():
        try:
            cached_data = json.loads(cache_path.read_text(encoding="utf-8"))
            clean, rejected = validate_and_sanitize_model_output(cached_data.get("raw_fields", {}))
            return {
                "status": "ok",
                "cached": True,
                "provider_used": cached_data.get("provider_used", active_provider),
                "fields": clean,
                "rejected": rejected,
                "raw_fields": cached_data.get("raw_fields", {}),
                "latency_sec": cached_data.get("latency_sec", 0.0),
            }
        except Exception:
            pass

    prompt = _build_prompt(ocr_lines, missing_fields)
    image_b64 = _encode_upscaled_image_b64(image_path) if (image_path and active_provider == "gemini") else None
    if image_b64:
        prompt = (
            "Transcribe ONLY clearly visible text from the attached food label image. "
            "Return '' for anything illegible or not visible; never guess.\n\n" + prompt
        )
    res = _call_single_provider(active_provider, prompt, api_key=api_key, image_b64=image_b64)
    provider_used = active_provider

    # Automatic fallback if primary provider fails and fallback_provider is specified
    if res["status"] != "ok" and fallback_provider and fallback_provider != active_provider:
        res2 = _call_single_provider(fallback_provider, prompt)
        if res2["status"] == "ok":
            res = res2
            provider_used = fallback_provider
        else:
            res["fallback_error"] = res2.get("error", res2.get("status"))

    if res["status"] != "ok":
        return {
            "status": res["status"],
            "cached": False,
            "provider_used": provider_used,
            "error": res.get("error", ""),
            "available_models": res.get("available_models", []),
            "fields": {},
            "rejected": {},
            "latency_sec": res.get("latency_sec", 0.0),
        }

    raw_obj = res["raw_fields"]
    cache_path.write_text(
        json.dumps(
            {
                "image_hash": img_hash,
                "provider_used": provider_used,
                "latency_sec": res["latency_sec"],
                "raw_fields": raw_obj,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    clean, rejected = validate_and_sanitize_model_output(raw_obj)
    return {
        "status": "ok",
        "cached": False,
        "provider_used": provider_used,
        "fields": clean,
        "rejected": rejected,
        "raw_fields": raw_obj,
        "latency_sec": res["latency_sec"],
    }


COMPLIANCE_FALLBACK_FIELDS = (
    "manufacturer_details",
    "country_of_origin",
    "consumer_care_details",
    "statutory_warning",
)


def call_compliance_llm_fallback(
    ocr_lines: list[dict[str, Any]],
    missing_fields: list[str] | None = None,
    image_path: str | None = None,
    provider: str | None = None,
    api_key: str | None = None,
    fallback_provider: str | None = "gemini",
) -> dict[str, Any]:
    """Extract missing text compliance declarations from OCR/image using the configured LLM provider."""
    active_provider = (provider if provider is not None else config.LLM_PROVIDER).strip().lower()
    if active_provider == "none":
        return {"status": "disabled", "fields": {}}

    wanted = [f for f in (missing_fields or list(COMPLIANCE_FALLBACK_FIELDS)) if f in COMPLIANCE_FALLBACK_FIELDS]
    if not wanted:
        return {"status": "not_needed", "fields": {}}

    img_hash = compute_image_hash(image_path, ocr_lines)
    cache_dir = Path(config.LLM_CACHE_DIR)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{img_hash}_compliance.json"

    if cache_path.is_file():
        try:
            cached_obj = json.loads(cache_path.read_text(encoding="utf-8"))
            raw = cached_obj.get("raw_fields") or {}
            clean = {k: str(raw.get(k) or "").strip() for k in COMPLIANCE_FALLBACK_FIELDS if str(raw.get(k) or "").strip()}
            return {"status": "ok", "cached": True, "fields": clean}
        except ValueError:
            pass

    ocr_text = "\n".join(str(x.get("text") or "") for x in ocr_lines if str(x.get("text") or "").strip())
    prompt = (
        "Extract ONLY the requested food-label compliance declarations from the OCR text/image. "
        "Return STRICT JSON with exactly these 4 string keys and no other text: "
        '{"manufacturer_details":"","country_of_origin":"","consumer_care_details":"","statutory_warning":""}. '
        "Use empty string if a field is not clearly present. Never guess. "
        f"Requested fields: {', '.join(wanted)}.\n\nOCR TEXT:\n{ocr_text}"
    )
    image_b64 = _encode_upscaled_image_b64(image_path) if active_provider == "gemini" else None
    res = _call_single_provider(active_provider, prompt, api_key=api_key, image_b64=image_b64)
    if res["status"] != "ok" and fallback_provider and fallback_provider != active_provider:
        fb_b64 = _encode_upscaled_image_b64(image_path) if fallback_provider == "gemini" else None
        res2 = _call_single_provider(fallback_provider, prompt, image_b64=fb_b64)
        if res2["status"] == "ok":
            res = res2

    if res["status"] != "ok":
        return {"status": res["status"], "fields": {}}

    raw_obj = res.get("raw_fields") or {}
    if not isinstance(raw_obj, dict):
        return {"status": "invalid_json", "fields": {}}

    clean = {k: str(raw_obj.get(k) or "").strip() for k in COMPLIANCE_FALLBACK_FIELDS if str(raw_obj.get(k) or "").strip()}
    try:
        cache_path.write_text(json.dumps({"raw_fields": raw_obj}, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return {"status": "ok", "cached": False, "fields": clean}


def classify_veg_symbol_vision(image_path: str | None) -> str | None:
    """Use Gemini Vision as a fallback to classify FSSAI veg/non-veg symbol when OpenCV misses it."""
    if config.LLM_PROVIDER == "none" or not config.GEMINI_API_KEY or not image_path:
        return None
    image_b64 = _encode_upscaled_image_b64(image_path)
    if not image_b64:
        return None
    prompt = (
        "Look at this food product label image for the Indian FSSAI vegetarian (green dot inside green square) "
        "or non-vegetarian (brown/red triangle or dot inside brown/red square) symbol. "
        'Return STRICT JSON: {"symbol": "veg" | "non_veg" | "not_visible"}.'
    )
    res = _call_single_provider("gemini", prompt, api_key=config.GEMINI_API_KEY, image_b64=image_b64)
    if res.get("status") != "ok":
        return None
    sym = str((res.get("raw_fields") or {}).get("symbol") or "").strip().lower()
    if sym == "veg":
        return "vegetarian"
    if sym in {"non_veg", "non-veg", "nonveg"}:
        return "non_vegetarian"
    return None
