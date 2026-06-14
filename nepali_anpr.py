"""
Nepali ANPR — wraps the JuJu2181/annpr pipeline (YOLOv4 plate detection +
YOLOv4 character segmentation + Keras LeNet character recognition) as a single
recognize(image_bytes) call for the server. Models load once and are cached.
"""
import os
# Force the legacy Keras 2 API (the model weights are from 2021 / keras 2) and CPU.
os.environ.setdefault("TF_USE_LEGACY_KERAS", "1")
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import sys
import threading

import numpy as np
import cv2

_DIR = os.path.dirname(os.path.abspath(__file__))
_ANNPR = os.path.join(_DIR, "annpr_src")
if _ANNPR not in sys.path:
    sys.path.insert(0, _ANNPR)

_M = {"m1": None, "m2": None, "m3": None, "loaded": False, "error": None}
_lock = threading.Lock()

CLASS_EN = {0: '0', 1: '1', 2: '2', 3: '3', 4: '4', 5: '5', 6: '6', 7: '7',
            8: '8', 9: '9', 10: 'ba', 11: 'pa', 12: 'cha'}
NP = {'ba': 'बा', 'pa': 'प', 'cha': 'च'}


def _paths():
    base = os.path.join(_ANNPR, "pytorch_YOLOv4")
    own = os.path.join(base, "Own_cfg_and_weights")
    cnn = os.path.join(base, "cnn_weights")
    return {
        "det_cfg": os.path.join(own, "ANNPR.cfg"),
        "det_w":   os.path.join(own, "ANNPR.weights"),
        "seg_cfg": os.path.join(own, "Character_saperation.cfg"),
        "seg_w":   os.path.join(own, "Character_saperation.weights"),
        "cnn_json": os.path.join(cnn, "model_lenet_200_25.json"),
        "cnn_h5":   os.path.join(cnn, "model_lenet_200_25.h5"),
    }


def available():
    p = _paths()
    return all(os.path.exists(p[k]) for k in p)


def _load():
    if _M["loaded"]:
        return _M["error"] is None
    with _lock:
        if _M["loaded"]:
            return _M["error"] is None
        try:
            from pytorch_YOLOv4.tool.darknet2pytorch import Darknet
            try:
                from tf_keras.models import model_from_json          # keras 2 (legacy)
            except Exception:
                try:
                    from tensorflow.keras.models import model_from_json
                except Exception:
                    from keras.models import model_from_json
            p = _paths()
            m1 = Darknet(p["det_cfg"]); m1.load_weights(p["det_w"])
            m2 = Darknet(p["seg_cfg"]); m2.load_weights(p["seg_w"])
            with open(p["cnn_json"]) as f:
                m3 = model_from_json(f.read())
            m3.load_weights(p["cnn_h5"])
            _M.update(m1=m1, m2=m2, m3=m3)
            print("✅ Nepali ANPR models loaded")
        except Exception as e:
            import traceback
            traceback.print_exc()
            _M["error"] = str(e)
        _M["loaded"] = True
    return _M["error"] is None


def _decode(image_bytes):
    try:
        import face_engine
        img = face_engine.decode_image(image_bytes)   # HEIC + EXIF safe
        if img is not None:
            return img
    except Exception:
        pass
    arr = np.frombuffer(image_bytes, np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def _parse(raw):
    """Tokenise 'ba1cha0101' -> code/symbol/lot/licence."""
    toks, i = [], 0
    while i < len(raw):
        if raw[i:i+3] == 'cha':
            toks.append('cha'); i += 3
        elif raw[i:i+2] in ('ba', 'pa'):
            toks.append(raw[i:i+2]); i += 2
        elif raw[i].isdigit():
            j = i
            while j < len(raw) and raw[j].isdigit():
                j += 1
            toks.append(raw[i:j]); i = j
        else:
            i += 1
    letters = [t for t in toks if t in NP]
    digits = [t for t in toks if t.isdigit()]
    licence = next((d[-4:] for d in digits if len(d) >= 4), digits[-1] if digits else '')
    lot = ''
    for d in digits:
        if d != licence and len(d) <= 2:
            lot = d; break
    return {
        "code": NP.get(letters[0], '') if letters else '',
        "symbol": NP.get(letters[1], '') if len(letters) > 1 else '',
        "lot": lot,
        "licence": licence,
        "raw": raw,
    }


def recognize(image_bytes):
    if not available():
        return {"ok": False, "error": "ANPR weights not installed"}
    if not _load():
        return {"ok": False, "error": "ANPR model load failed: " + str(_M["error"])}

    from pytorch_YOLOv4.main2 import (detect_cv2_frame, detect_characters,
                                      validate_chars_position)
    from pytorch_YOLOv4.sort_tuple_list import sort_tuple_in_list
    from pytorch_YOLOv4.process_image import processImage

    img = _decode(image_bytes)
    if img is None:
        return {"ok": False, "error": "could not read image"}
    img = cv2.resize(img, (800, 600))

    m1, m2, m3 = _M["m1"], _M["m2"], _M["m3"]
    try:
        boxes = detect_cv2_frame(m1, img)
        chars_bbox = detect_characters(m2, img, boxes)
    except Exception as e:
        return {"ok": False, "error": f"detection error: {e}"}

    try:
        n_plates = len(boxes[0]) if boxes is not None and len(boxes) else 0
    except Exception:
        n_plates = 0
    if not n_plates:
        return {"ok": True, "plates": [], "best": None, "plate_count": 0}

    plates = []
    for i in range(n_plates):
        try:
            segmented, sorted_list = sort_tuple_in_list(chars_bbox[i])
            segmented = validate_chars_position(segmented, sorted_list)
        except Exception:
            segmented = chars_bbox[i]
        raw = ""
        for cb in segmented:
            xx1, yy1, xx2, yy2 = (int(v) for v in cb[:4])
            xx1, xx2 = max(0, min(xx1, xx2)), min(img.shape[1], max(xx1, xx2))
            yy1, yy2 = max(0, min(yy1, yy2)), min(img.shape[0], max(yy1, yy2))
            crop = img[yy1:yy2, xx1:xx2]
            if crop.size == 0:
                continue
            c = cv2.resize(crop, (32, 32))
            c = processImage(c).reshape(1, 32, 32, 1)
            try:
                pred = m3.predict(c, verbose=0)
            except TypeError:
                pred = m3.predict(c)
            raw += CLASS_EN.get(int(np.argmax(pred, axis=1)[0]), '')
        if raw:
            plates.append(_parse(raw))

    return {"ok": True, "plates": plates,
            "best": plates[0] if plates else None,
            "plate_count": n_plates}


if __name__ == "__main__":
    print("available:", available())
    if len(sys.argv) > 1:
        import json
        print(json.dumps(recognize(open(sys.argv[1], "rb").read()), ensure_ascii=False))
