#!/usr/bin/env python3
"""
Nepal vehicle / number-plate lookup (integrated from lai.py).

Plates use the embossed format: <code> <lot> <symbol> <licence>, e.g. बा १ च ०१२३
  - code     : province/zone Devanagari code (बा, को, ग, लु ...)
  - lotno    : numeric lot, 1-4 digits
  - symbol   : Devanagari vehicle symbol (च, प, ख ...)
  - licenceno: exactly 4 digits

This module exposes pure functions so the main FastAPI platform can offer vehicle
lookup as a tab instead of running lai.py as a separate Flask app.
"""
import os
import re
import time
from typing import Dict, List, Tuple

import requests

# Real key/endpoint live in the gitignored secrets_local.py (env vars override).
try:
    from secrets_local import VEHICLE_API_KEY as _DEF_KEY, VEHICLE_API_URL as _DEF_URL
except Exception:
    _DEF_KEY, _DEF_URL = "", "http://127.0.0.1/api.php"
API_KEY = os.getenv("VEHICLE_API_KEY", _DEF_KEY).strip()
API_URL = os.getenv("VEHICLE_API_URL", _DEF_URL).strip()
TIMEOUT = int(os.getenv("VEHICLE_API_TIMEOUT", "45"))

DEVANAGARI_CODE_RE = re.compile(r"^[ऀ-ॿ0-9]{1,10}$")
DEVANAGARI_SYMBOL_RE = re.compile(r"^[ऀ-ॿ]{1,8}$")
LOT_RE = re.compile(r"^[0-9]{1,4}$")
LICENSE_RE = re.compile(r"^[0-9]{4}$")

DIGIT_TRANS = str.maketrans({
    "०": "0", "१": "1", "२": "2", "३": "3", "४": "4",
    "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
})


def clean_text(value: str) -> str:
    value = str(value or "").translate(DIGIT_TRANS)
    value = re.sub(r"[\s\-_/]+", "", value)
    return value.strip()


def clean_num(value: str) -> str:
    value = str(value or "").translate(DIGIT_TRANS)
    return re.sub(r"[^0-9]", "", value)


def validate_fields(form: Dict[str, str]) -> Tuple[Dict[str, str], List[str]]:
    fields = {
        "code": clean_text(form.get("code", "")),
        "lotno": clean_num(form.get("lotno", "")),
        "symbol": clean_text(form.get("symbol", "")),
        "licenceno": clean_num(form.get("licenceno", "")),
    }
    errors = []
    if not fields["code"] or not DEVANAGARI_CODE_RE.fullmatch(fields["code"]):
        errors.append("Code must be Devanagari text like बा, को, ग, लु.")
    if not fields["lotno"] or not LOT_RE.fullmatch(fields["lotno"]):
        errors.append("Lot number must be numeric, 1 to 4 digits.")
    if not fields["symbol"] or not DEVANAGARI_SYMBOL_RE.fullmatch(fields["symbol"]):
        errors.append("Symbol must be Devanagari text like च, प, ख.")
    if not fields["licenceno"] or not LICENSE_RE.fullmatch(fields["licenceno"]):
        errors.append("License number must be exactly 4 digits.")
    return fields, errors


def lookup(code: str, lotno: str, symbol: str, licenceno: str, api_key: str = "") -> Dict:
    """Validate the plate fields and query the Nepal vehicle API. Returns a dict."""
    fields, errors = validate_fields(
        {"code": code, "lotno": lotno, "symbol": symbol, "licenceno": licenceno}
    )
    if errors:
        return {"ok": False, "error": "Validation failed", "details": errors, "fields": fields}

    key = (api_key or "").strip() or API_KEY
    if not key:
        return {"ok": False, "error": "API key missing."}

    payload = {"api_key": key, **fields}
    _host = API_URL.split("//", 1)[-1].split("/", 1)[0]
    headers = {
        "Host": _host,
        "User-Agent": "okhttp/4.9.2",
        "Connection": "Keep-Alive",
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
    }

    last_error = None
    response = None
    for _ in range(2):
        try:
            response = requests.post(API_URL, data=payload, headers=headers, timeout=TIMEOUT)
            break
        except requests.RequestException as exc:
            last_error = str(exc)
            time.sleep(0.6)

    if response is None:
        return {
            "ok": False,
            "error": "Vehicle API request failed",
            "details": last_error,
            "hint": "Outbound access to the vehicle API endpoint may be blocked on this network.",
        }

    try:
        parsed = response.json()
    except ValueError:
        parsed = None

    out = {
        "ok": bool(response.ok),
        "status_code": response.status_code,
        "api_url": API_URL,
        "sent_payload": fields,
        "api_response_text": response.text,
    }
    if parsed is not None:
        out["api_response_json"] = parsed
    return out


if __name__ == "__main__":
    print("validate बा/1/च/0123 ->", validate_fields(
        {"code": "बा", "lotno": "1", "symbol": "च", "licenceno": "0123"}))
