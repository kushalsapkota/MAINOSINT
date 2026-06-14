import os
import io
import pickle
import threading
from pathlib import Path
import numpy as np
import insightface
import cv2
import config

# Enable iPhone HEIC/HEIF decoding via Pillow, if available.
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:
    pass

# ---------------------------------------------------------------------------
# Pluggable face engine.
#
# Two backends produce the SAME thing — a list of FaceResult (bbox +
# L2-normed embedding) — so every caller (search, enrollment, live CCTV) is
# engine-agnostic and matching stays plain cosine similarity:
#
#   insightface : the original ONNX detector + recognition (default, untouched)
#   deepface    : serengil/deepface in YOLO mode
#                 DeepFace.represent(detector_backend='yolov8', model_name=...)
#
# The admin can switch engines at runtime via set_engine(). Embeddings are NOT
# cross-compatible between engines (or DeepFace models), so each engine keeps
# its own encodings file and its own cached dict.
# ---------------------------------------------------------------------------

AVAILABLE_ENGINES = ["insightface", "deepface"]
AVAILABLE_MODELS = ["ArcFace", "Facenet512", "Facenet", "VGG-Face", "SFace"]

DEFAULT_ENGINE = os.getenv("OSINT_FACE_ENGINE", "insightface").lower()
DEFAULT_MODEL = os.getenv("OSINT_FACE_MODEL", "ArcFace")
# DeepFace's YOLO face detector. Size-suffixed in deepface >= 0.0.93
# (yolov8n/m/l, yolov11n/s/m/l, ...). 'n' (nano) is fastest — best for live CCTV.
DEEPFACE_DETECTOR = os.getenv("OSINT_FACE_DETECTOR", "yolov8n")

ACTIVE_ENGINE = "insightface"
ACTIVE_MODEL = DEFAULT_MODEL

face_app = None            # InsightFace FaceAnalysis instance (None until ready)
face_encodings = {}        # encodings dict for the ACTIVE engine (id -> vector)
_enc_cache = {}            # engine_key -> encodings dict (so switching back is instant)
_deepface = None           # lazily imported deepface.DeepFace module
_switch_lock = threading.RLock()


class FaceResult:
    """Engine-agnostic detection result. Mirrors the attributes streaming.py and
    embed_image() read off an InsightFace Face: a bbox and a normed embedding."""
    __slots__ = ("bbox", "normed_embedding")

    def __init__(self, bbox, normed_embedding):
        # bbox: np.ndarray [x1, y1, x2, y2] (float, so .astype(int) works downstream)
        self.bbox = bbox
        self.normed_embedding = normed_embedding


# ---------------------------------------------------------------------------
# Engine identity / file paths
# ---------------------------------------------------------------------------
def _engine_key(engine=None, model=None):
    engine = engine or ACTIVE_ENGINE
    if engine == "deepface":
        return f"deepface_{model or ACTIVE_MODEL}"
    return "insightface"


def _engine_encodings_path(engine=None, model=None):
    """Each engine/model gets its own pickle — embeddings live in different vector
    spaces and must never be mixed. InsightFace keeps the original filename."""
    key = _engine_key(engine, model)
    if key == "insightface":
        return config.FACE_ENCODINGS_FILE
    return f"face_encodings_{key}.pkl"


def engine_ready():
    """True if the ACTIVE engine can actually produce embeddings right now."""
    if ACTIVE_ENGINE == "deepface":
        return _deepface is not None
    return face_app is not None


# ---------------------------------------------------------------------------
# Image decoding (unchanged — also used by plate_ocr / nepali_anpr / deepfake)
# ---------------------------------------------------------------------------
def decode_image(image_bytes):
    """
    Robustly decode an uploaded image to a BGR numpy array.
    Handles iPhone HEIC, EXIF rotation (phone photos come sideways), and very large
    images — all common reasons a 'face not detected' error appears.
    """
    if not image_bytes:
        return None
    # Preferred path: Pillow (respects EXIF orientation, supports HEIC/PNG/JPEG).
    try:
        from PIL import Image, ImageOps
        pim = Image.open(io.BytesIO(image_bytes))
        pim = ImageOps.exif_transpose(pim)          # fix phone rotation
        pim = pim.convert("RGB")
        if max(pim.size) > 2200:                    # downscale huge photos
            pim.thumbnail((2200, 2200))
        return np.array(pim)[:, :, ::-1].copy()     # RGB -> BGR
    except Exception:
        pass
    # Fallback: OpenCV.
    try:
        nparr = np.frombuffer(image_bytes, np.uint8)
        return cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Backend initialisation
# ---------------------------------------------------------------------------
def _cap_onnx_threads():
    """CRITICAL for smooth CCTV: cap how many CPU cores InsightFace/onnxruntime
    grabs per inference. By default it pegs ALL cores for ~600ms, freezing the
    video-delivery loop in bursts. We leave half the cores free for serving frames."""
    try:
        import onnxruntime as _ort
        n_cores = os.cpu_count() or 8
        det_threads = int(os.getenv("OSINT_DET_THREADS", str(max(2, n_cores // 2))))
        if not getattr(_ort, "_osint_thread_patched", False):
            _orig_session = _ort.InferenceSession

            def _limited_session(*a, **kw):
                if not kw.get("sess_options"):
                    so = _ort.SessionOptions()
                    so.intra_op_num_threads = det_threads
                    so.inter_op_num_threads = 1
                    kw["sess_options"] = so
                return _orig_session(*a, **kw)

            _ort.InferenceSession = _limited_session
            _ort._osint_thread_patched = True
            print(f"🧵 onnxruntime capped to {det_threads}/{n_cores} cores (smooth video)")
    except Exception as _e:
        print(f"(thread cap skipped: {_e})")


def _init_insightface():
    """Initialise InsightFace (detection + recognition only, smaller det size).
    Raises on failure so the caller can report it; never silently half-loads."""
    global face_app
    if face_app is not None:
        return
    _cap_onnx_threads()
    det = int(os.getenv("OSINT_DET_SIZE", "384"))
    try:
        app = insightface.app.FaceAnalysis(allowed_modules=["detection", "recognition"])
    except Exception:
        app = insightface.app.FaceAnalysis()
    app.prepare(ctx_id=-1, det_size=(det, det))
    face_app = app
    print(f"✅ InsightFace model ready (detection+recognition, det_size={det})")


def _init_deepface(model):
    """Lazily import DeepFace (pulls in TensorFlow — heavy), build the recognition
    model, and warm up the YOLO detector so the first real request isn't slow.
    Weights auto-download to ~/.deepface/weights on first use (pre-seed for offline)."""
    global _deepface
    if _deepface is None:
        from deepface import DeepFace as _df   # lazy: only when deepface is selected
        _deepface = _df
    _deepface.build_model(model)
    try:
        dummy = np.zeros((160, 160, 3), dtype=np.uint8)
        _deepface.represent(dummy, model_name=model, detector_backend=DEEPFACE_DETECTOR,
                            enforce_detection=False, align=True)
    except Exception as e:
        print(f"(deepface warmup skipped: {e})")
    print(f"✅ DeepFace ready (detector={DEEPFACE_DETECTOR}, model={model})")


def set_engine(engine, model=None):
    """Switch the active face engine/model at runtime. Returns a status dict
    (with an 'error' key if the backend failed to load). Loading is best-effort:
    even if model init fails, the engine's stored encodings are still loaded so
    dict-based search keeps working in a degraded mode."""
    global ACTIVE_ENGINE, ACTIVE_MODEL, face_encodings
    engine = (engine or "insightface").lower()
    if engine not in AVAILABLE_ENGINES:
        raise ValueError(f"Unknown engine '{engine}' (choose from {AVAILABLE_ENGINES})")
    model = model or ACTIVE_MODEL or DEFAULT_MODEL
    if engine == "deepface" and model not in AVAILABLE_MODELS:
        raise ValueError(f"Unknown model '{model}' (choose from {AVAILABLE_MODELS})")

    err = None
    with _switch_lock:
        try:
            if engine == "insightface":
                _init_insightface()
            else:
                _init_deepface(model)
        except Exception as e:
            err = str(e)
            print(f"⚠️  {engine} init failed ({e}). Recognition disabled for this engine "
                  f"until weights are available; everything else works.")

        ACTIVE_ENGINE = engine
        ACTIVE_MODEL = model

        key = _engine_key(engine, model)
        if key in _enc_cache:
            face_encodings = _enc_cache[key]
        else:
            load_face_encodings()   # uses the now-active engine's path; caches result

    st = status()
    st["error"] = err
    return st


def init_face_model():
    """Boot the default engine (from env). Never crash boot — fall back to
    insightface and leave recognition disabled if a backend won't load."""
    try:
        set_engine(DEFAULT_ENGINE, DEFAULT_MODEL)
    except Exception as e:
        print(f"⚠️  face engine '{DEFAULT_ENGINE}' unavailable ({e}); using insightface")
        try:
            set_engine("insightface")
        except Exception as e2:
            print(f"⚠️  insightface also unavailable ({e2}); face features disabled.")


def status():
    return {
        "active_engine": ACTIVE_ENGINE,
        "active_model": ACTIVE_MODEL if ACTIVE_ENGINE == "deepface" else None,
        "available_engines": AVAILABLE_ENGINES,
        "available_models": AVAILABLE_MODELS,
        "encoding_count": len(face_encodings),
        "ready": engine_ready(),
    }


# ---------------------------------------------------------------------------
# Detection / embedding (engine-agnostic)
# ---------------------------------------------------------------------------
def _detect_insightface(frame_bgr):
    if face_app is None:
        return []
    return [FaceResult(np.asarray(f.bbox, dtype=float), f.normed_embedding)
            for f in face_app.get(frame_bgr)]


def _detect_deepface(frame_bgr):
    if _deepface is None:
        return []
    try:
        reps = _deepface.represent(frame_bgr, model_name=ACTIVE_MODEL,
                                   detector_backend=DEEPFACE_DETECTOR,
                                   enforce_detection=False, align=True)
    except Exception as e:
        print(f"[deepface detect] {e}")
        return []
    out = []
    for d in reps or []:
        # With enforce_detection=False, DeepFace returns the whole frame as a single
        # "face" (face_confidence == 0) when YOLO finds nothing — skip those.
        if not d.get("face_confidence"):
            continue
        fa = d.get("facial_area") or {}
        x, y = int(fa.get("x", 0)), int(fa.get("y", 0))
        w, h = int(fa.get("w", 0)), int(fa.get("h", 0))
        if w <= 0 or h <= 0:
            continue
        emb = np.asarray(d.get("embedding"), dtype=np.float32)
        n = np.linalg.norm(emb)
        if n > 0:
            emb = emb / n           # DeepFace embeddings are NOT pre-normalized
        out.append(FaceResult(np.array([x, y, x + w, y + h], dtype=float), emb))
    return out


def detect_faces(frame_bgr):
    """Return a list of FaceResult for every face in a decoded BGR frame, using
    whichever engine is active. This is the single hot-path the CCTV loop calls."""
    if frame_bgr is None:
        return []
    if ACTIVE_ENGINE == "deepface":
        return _detect_deepface(frame_bgr)
    return _detect_insightface(frame_bgr)


def embed_image(img):
    """Return the normed embedding of the largest face in a decoded BGR image."""
    if img is None or not engine_ready():
        return None
    faces = detect_faces(img)
    if not faces:
        return None
    faces.sort(key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]), reverse=True)
    return faces[0].normed_embedding


def get_face_embedding(image_bytes):
    if not engine_ready():
        return None
    return embed_image(decode_image(image_bytes))


# ---------------------------------------------------------------------------
# Encodings persistence (per-engine file via _engine_encodings_path)
# ---------------------------------------------------------------------------
def compute_face_encodings():
    global face_encodings
    if not engine_ready():
        print("⚠️  Skipping encoding computation — face model not ready.")
        return
    encodings = {}
    image_paths = list(config.IMAGE_FOLDER.glob("*"))
    total = len(image_paths)
    for i, img_path in enumerate(image_paths):
        if img_path.suffix.lower() not in ['.jpg', '.jpeg', '.png']:
            continue
        try:
            image = cv2.imread(str(img_path))
            if image is None:
                continue
            enc = embed_image(image)
            if enc is not None:
                encodings[img_path.stem] = enc
            if (i + 1) % 100 == 0:
                print(f"📸 Encoded {i+1}/{total} images")
        except Exception as e:
            print(f"❌ Error on {img_path}: {e}")
    face_encodings = encodings
    save_face_encodings()


def load_face_encodings():
    global face_encodings
    path = _engine_encodings_path()
    if Path(path).exists():
        with open(path, "rb") as f:
            face_encodings = pickle.load(f)
        _enc_cache[_engine_key()] = face_encodings
        print(f"📀 Loaded {len(face_encodings)} face encodings from {path}.")
        return True
    # No file yet for this engine — start empty (admin can Rebuild from photos).
    face_encodings = {}
    _enc_cache[_engine_key()] = face_encodings
    return False


def save_face_encodings():
    path = _engine_encodings_path()
    with open(path, "wb") as f:
        pickle.dump(face_encodings, f)
    _enc_cache[_engine_key()] = face_encodings
    print(f"💾 Saved {len(face_encodings)} face encodings to {path}")


def find_best_match(query_enc, threshold):
    best_id = None
    best_sim = -1.0
    for pid, stored_enc in face_encodings.items():
        sim = np.dot(query_enc, stored_enc) / (
            np.linalg.norm(query_enc) * np.linalg.norm(stored_enc)
        )
        if sim > best_sim:
            best_sim = sim
            best_id = pid
    if best_sim >= threshold:
        return best_id, best_sim
    return None, best_sim
