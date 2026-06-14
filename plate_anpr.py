"""
Nepali number-plate ANPR using EasyOCR (CRAFT text detector + CRNN recogniser).

Unlike whole-image Tesseract, EasyOCR *locates* the plate text in the photo and reads
it, so it fixes both "can't capture the plate" and "can't read it precisely". We then
parse the Nepali embossed layout — code | lot | symbol | licence(4 digits) — by sorting
the detected boxes left-to-right on the plate row.

English reader (digits/Latin) is always loaded — the 4-digit licence is the lookup key.
A Devanagari reader (code/symbol letters) is loaded lazily and degrades gracefully.

Models download once (~100MB) then run fully offline from ~/.EasyOCR.
"""
import os
import re
import threading

import numpy as np
import cv2

_lock = threading.Lock()
_reader_en = None
_reader_dev = None
_dev_failed = False

DEV2ASCII = {'०': '0', '१': '1', '२': '2', '३': '3', '४': '4',
             '५': '5', '६': '6', '७': '7', '८': '8', '९': '9'}
_DEV_RANGE = (0x0900, 0x097F)   # Devanagari unicode block


def available():
    """EasyOCR importable? (models download on first recognize)."""
    try:
        import easyocr  # noqa: F401
        return True
    except Exception:
        return False


def _get_en():
    global _reader_en
    if _reader_en is None:
        with _lock:
            if _reader_en is None:
                # CRITICAL: cap torch threads. On a many-core box the default
                # oversubscribes and tanks CPU inference (~40s -> ~2s with 4 threads).
                try:
                    import torch
                    torch.set_num_threads(int(os.getenv("OSINT_ANPR_THREADS", "4")))
                except Exception:
                    pass
                import easyocr
                _reader_en = easyocr.Reader(['en'], gpu=False, verbose=False)
    return _reader_en


def _get_dev():
    """Devanagari reader for the code/symbol letters — optional, best-effort."""
    global _reader_dev, _dev_failed
    # Off by default: the 'ne' model is slow on CPU and unreliable on embossed plates,
    # and code/symbol are pickable from the UI chips. Digits (the lookup key) come from
    # the English reader. Enable with OSINT_ANPR_DEVANAGARI=1.
    if _dev_failed or os.getenv("OSINT_ANPR_DEVANAGARI", "0") != "1":
        return None
    if _reader_dev is None:
        with _lock:
            if _reader_dev is None and not _dev_failed:
                try:
                    import easyocr
                    _reader_dev = easyocr.Reader(['ne'], gpu=False, verbose=False)
                except Exception as e:
                    print(f"[ANPR] Devanagari reader unavailable ({e}); digits only")
                    _dev_failed = True
                    return None
    return _reader_dev


def _decode(image_bytes):
    try:
        import face_engine
        img = face_engine.decode_image(image_bytes)   # robust: HEIC + EXIF
        if img is not None:
            return img
    except Exception:
        pass
    arr = np.frombuffer(image_bytes, np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def _prep(img):
    """Upscale small captures so the CRNN sees enough pixels per character."""
    h, w = img.shape[:2]
    if w < 900:
        f = min(4.0, 900.0 / max(1, w))
        img = cv2.resize(img, (int(w * f), int(h * f)), interpolation=cv2.INTER_CUBIC)
    return img


def _is_dev(s):
    return any(_DEV_RANGE[0] <= ord(c) <= _DEV_RANGE[1] for c in s)


def _box_xy(box):
    xs = [p[0] for p in box]; ys = [p[1] for p in box]
    return (sum(xs) / len(xs), sum(ys) / len(ys), min(ys), max(ys))


def recognize(image_bytes):
    if not available():
        return {"ok": False, "error": "easyocr not installed"}
    img = _decode(image_bytes)
    if img is None:
        return {"ok": False, "error": "could not read image"}
    img = _prep(img)

    # 1) read Latin/digits (always)
    tokens = []   # {text, conf, cx, cy, ymin, ymax, dev}
    try:
        for box, text, conf in _get_en().readtext(img, detail=1, paragraph=False, canvas_size=1280, mag_ratio=1.0):
            t = "".join(DEV2ASCII.get(c, c) for c in text).strip()
            if t:
                cx, cy, y0, y1 = _box_xy(box)
                tokens.append({"text": t, "conf": float(conf), "cx": cx, "cy": cy,
                               "ymin": y0, "ymax": y1, "dev": False})
    except Exception as e:
        return {"ok": False, "error": f"ocr failed: {e}"}

    # 2) read Devanagari code/symbol (best-effort)
    dev = _get_dev()
    if dev is not None:
        try:
            for box, text, conf in dev.readtext(img, detail=1, paragraph=False, canvas_size=1280, mag_ratio=1.0):
                # keep only Devanagari CONSONANTS/matras (the code/symbol letters);
                # drop anything with ascii/devanagari digits or punctuation noise.
                letters = "".join(c for c in text if 0x0915 <= ord(c) <= 0x094D)
                if letters and len(letters) <= 3 and not any(ch.isdigit() for ch in text):
                    cx, cy, y0, y1 = _box_xy(box)
                    tokens.append({"text": letters, "conf": float(conf), "cx": cx, "cy": cy,
                                   "ymin": y0, "ymax": y1, "dev": True})
        except Exception:
            pass

    if not tokens:
        return {"ok": True, "lot": "", "licence": "", "code": "", "symbol": "",
                "raw": "", "confidence": 0.0, "nums": [], "plates": []}

    parsed = _parse_plate(tokens)
    parsed["ok"] = True
    parsed["raw"] = " ".join(t["text"] for t in sorted(tokens, key=lambda x: x["cx"]))
    parsed["plates"] = [parsed["raw"]]
    return parsed


def _parse_plate(tokens):
    """Pick the plate row (the one holding the 4-digit licence), order it L->R, and
    map to code | lot | symbol | licence."""
    # licence anchor = token with >=4 consecutive digits, highest confidence
    digit_tokens = [t for t in tokens if re.search(r"\d{4,}", t["text"])]
    if not digit_tokens:
        # no 4-digit group — fall back to any digits
        nums = re.findall(r"\d+", " ".join(t["text"] for t in tokens))
        return {"lot": "", "licence": (nums[0][-4:] if nums else ""), "code": "",
                "symbol": "", "confidence": round(max((t["conf"] for t in tokens), default=0), 2),
                "nums": sorted(set(nums), key=len, reverse=True)[:6]}

    anchor = max(digit_tokens, key=lambda t: (t["conf"], len(t["text"])))
    digits = re.sub(r"\D", "", anchor["text"])
    licence = digits[-4:]

    # tokens on the same horizontal band as the licence = the plate
    band = (anchor["ymin"], anchor["ymax"])
    tol = (band[1] - band[0]) * 0.8 + 6
    row = [t for t in tokens if abs(t["cy"] - anchor["cy"]) <= tol]
    row.sort(key=lambda t: t["cx"])

    code = symbol = lot = ""
    dev_tokens = [t for t in row if t["dev"]]
    if dev_tokens:
        code = dev_tokens[0]["text"]
        if len(dev_tokens) > 1:
            symbol = dev_tokens[-1]["text"]
    # lot = a short numeric token left of the licence (not the licence itself)
    for t in row:
        if t is anchor:
            break
        d = re.sub(r"\D", "", t["text"])
        if d and len(d) <= 3 and d != licence:
            lot = d
    if not lot and len(digits) > 4:
        lot = digits[:-4]

    nums = re.findall(r"\d+", " ".join(t["text"] for t in row))
    return {"lot": lot, "licence": licence, "code": code, "symbol": symbol,
            "confidence": round(anchor["conf"], 2),
            "nums": sorted(set(nums), key=len, reverse=True)[:6]}


if __name__ == "__main__":
    import sys
    print("available:", available())
    if len(sys.argv) > 1:
        import json
        print(json.dumps(recognize(open(sys.argv[1], "rb").read()), ensure_ascii=False, indent=2))
