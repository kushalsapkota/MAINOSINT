"""
Server-side number-plate digit OCR (testable + tunable, unlike browser Tesseract).
OpenCV preprocessing + Tesseract with a digit whitelist. Reads English AND
Devanagari numerals. Returns parsed lot + licence.
"""
import re
import numpy as np
import cv2

try:
    import pytesseract
    _HAVE = True
except Exception:
    _HAVE = False

DEV = {'०': '0', '१': '1', '२': '2', '३': '3', '४': '4',
       '५': '5', '६': '6', '७': '7', '८': '8', '९': '9'}


def available():
    if not _HAVE:
        return False
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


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


def _variants(img):
    """Several cleaned versions of the plate so we can OCR each and vote."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    if w < 1100:                                   # upscale small captures
        f = max(2, int(round(1100 / max(1, w))))
        gray = cv2.resize(gray, (w * f, h * f), interpolation=cv2.INTER_CUBIC)
    gray = cv2.bilateralFilter(gray, 7, 55, 55)
    out = [gray]                                   # 1) plain grayscale (Tesseract thresholds itself)
    _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if otsu.mean() < 127:
        otsu = cv2.bitwise_not(otsu)
    out.append(otsu)                               # 2) Otsu binary
    adp = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                cv2.THRESH_BINARY, 35, 11)
    if adp.mean() < 127:
        adp = cv2.bitwise_not(adp)
    out.append(adp)                                # 3) adaptive (handles glare/uneven light)
    return out


def _ocr(img_bin, lang, whitelist, psm):
    cfg = f"--oem 1 --psm {psm} -c tessedit_char_whitelist={whitelist}"
    try:
        return pytesseract.image_to_string(img_bin, lang=lang, config=cfg)
    except Exception:
        return ""


def read_plate(image_bytes):
    if not available():
        return {"ok": False, "error": "tesseract not available"}
    img = _decode(image_bytes)
    if img is None:
        return {"ok": False, "error": "could not read image"}

    texts = []
    for v in _variants(img):
        for psm in (6, 7):
            texts.append(_ocr(v, "eng", "0123456789", psm))
            texts.append(_ocr(v, "nep", "०१२३४५६७८९", psm))

    from collections import Counter
    text = " ".join(texts)
    text = "".join(DEV.get(c, c) for c in text)              # devanagari -> ascii
    groups = [n for n in re.findall(r"\d+", text) if 1 <= len(n) <= 6]

    licence, lot = "", ""
    fours = [g for g in groups if len(g) >= 4]
    if fours:
        best = Counter(fours).most_common(1)[0][0]           # vote across OCR passes
        licence = best[-4:]
        if len(best) > 4:
            lot = best[:-4]
    if not lot:
        shorts = [g for g in groups if len(g) < 4]
        if shorts:
            cand, freq = Counter(shorts).most_common(1)[0]
            # only a strongly-consistent, distinct short group counts as the lot
            if freq >= 4 and len(cand) <= 2 and cand != licence:
                lot = cand
    return {"ok": True, "lot": lot, "licence": licence, "code": "", "symbol": "",
            "nums": sorted(set(groups), key=len, reverse=True)[:6], "raw": text.strip()}


if __name__ == "__main__":
    import sys
    print("available:", available())
    if len(sys.argv) > 1:
        print(read_plate(open(sys.argv[1], "rb").read()))
