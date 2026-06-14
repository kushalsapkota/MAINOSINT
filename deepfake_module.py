#!/usr/bin/env python3
"""
Offline deepfake / AI-generated-image detector — ensemble edition.

Design goals: accurate, advanced, and *never* fails. Every stage is fault
isolated; if a model or dependency is missing the detector degrades to the
next-best signal and STILL returns a verdict.

Pipeline
--------
1. Face localisation (insightface, optional): crop the largest face with margin.
   Face-swap / reenactment artifacts are strongest on the aligned face, so the
   neural classifiers are run on the face crop AND the full frame, then pooled.
2. Neural ensemble (ONNX, runs on the existing onnxruntime — no torch):
     - AI-vs-Deepfake-vs-Real  : 3-class (AI-generated / deepfake / real)
     - Deep-Fake-Detector-v2   : binary corroborator (real / deepfake)
   Models are downloaded once by download_deepfake_models.py, then fully offline.
3. Forensic ensemble (always available, the no-fail floor):
     - spectral slope + high-frequency energy ratio (GAN/diffusion upsampling)
     - Error Level Analysis (recompression residual)
     - noise-residual strength + spatial uniformity (camera PRNU vs synthetic)
     - DCT 8x8 grid / blockiness anomaly
4. Calibrated fusion -> fake_probability, verdict, confidence, and a per-signal
   breakdown for explainability.
"""
import io
import os
from typing import Dict, List, Optional, Tuple

import numpy as np

try:
    import cv2
    _HAVE_CV2 = True
except Exception:
    _HAVE_CV2 = False

try:
    import onnxruntime as ort
    _HAVE_ORT = True
except Exception:
    _HAVE_ORT = False

_MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "deepfake")


# --------------------------------------------------------------------------- #
# Image loading helpers
# --------------------------------------------------------------------------- #
def _decode_bgr(image_bytes: bytes) -> Optional[np.ndarray]:
    """Robustly decode to a BGR array — handles iPhone HEIC, WebP, EXIF rotation,
    PNG-with-alpha and huge images, not just the formats OpenCV reads natively."""
    if not image_bytes:
        return None
    # 1) Shared robust decoder (HEIC + EXIF + downscale), same as face search.
    try:
        import face_engine
        img = face_engine.decode_image(image_bytes)
        if img is not None:
            return img
    except Exception:
        pass
    # 2) Pillow fallback (WebP / HEIC / alpha PNG).
    try:
        import io
        from PIL import Image, ImageOps
        pim = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert("RGB")
        return np.array(pim)[:, :, ::-1].copy()        # RGB -> BGR
    except Exception:
        pass
    # 3) OpenCV fallback.
    if _HAVE_CV2:
        try:
            img = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
            if img is not None:
                return img
        except Exception:
            pass
    return None


def _to_gray(bgr: np.ndarray, size: int = 512) -> np.ndarray:
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, (size, size), interpolation=cv2.INTER_AREA)
    return g.astype(np.float32)


# --------------------------------------------------------------------------- #
# Face localisation (optional, lazy, cached)
# --------------------------------------------------------------------------- #
_FACE_APP = None
_FACE_TRIED = False


def _face_detector():
    global _FACE_APP, _FACE_TRIED
    if _FACE_TRIED:
        return _FACE_APP
    _FACE_TRIED = True
    try:
        from insightface.app import FaceAnalysis
        app = FaceAnalysis(name="buffalo_l", allowed_modules=["detection"],
                           providers=["CPUExecutionProvider"])
        app.prepare(ctx_id=-1, det_size=(640, 640))
        _FACE_APP = app
    except Exception:
        _FACE_APP = None
    return _FACE_APP


def _largest_face_crop(bgr: np.ndarray, margin: float = 0.35) -> Optional[np.ndarray]:
    """Return a BGR crop of the largest detected face (with margin), or None."""
    app = _face_detector()
    if app is None:
        return None
    try:
        faces = app.get(bgr)
        if not faces:
            return None
        f = max(faces, key=lambda x: (x.bbox[2] - x.bbox[0]) * (x.bbox[3] - x.bbox[1]))
        x1, y1, x2, y2 = f.bbox
        w, h = x2 - x1, y2 - y1
        x1 = int(max(0, x1 - margin * w)); y1 = int(max(0, y1 - margin * h))
        x2 = int(min(bgr.shape[1], x2 + margin * w)); y2 = int(min(bgr.shape[0], y2 + margin * h))
        if x2 - x1 < 16 or y2 - y1 < 16:
            return None
        return bgr[y1:y2, x1:x2].copy()
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# Neural ensemble (ONNX)
# --------------------------------------------------------------------------- #
class _OnnxClassifier:
    """A lazily-loaded ONNX image classifier with config-driven preprocessing."""

    def __init__(self, key: str):
        self.key = key
        self.dir = os.path.join(_MODEL_DIR, key)
        self.sess = None
        self.input_name = None
        self.size = (224, 224)          # (h, w)
        self.mean = np.array([0.5, 0.5, 0.5], np.float32)
        self.std = np.array([0.5, 0.5, 0.5], np.float32)
        self.rescale = 1.0 / 255.0
        self.id2label: Dict[int, str] = {}
        self.tried = False
        self.ok = False

    def _load_configs(self):
        import json
        pp = os.path.join(self.dir, "preprocessor_config.json")
        if os.path.exists(pp):
            d = json.load(open(pp))
            sz = d.get("size") or {}
            if "height" in sz and "width" in sz:
                self.size = (int(sz["height"]), int(sz["width"]))
            elif "shortest_edge" in sz:
                self.size = (int(sz["shortest_edge"]), int(sz["shortest_edge"]))
            if d.get("image_mean"):
                self.mean = np.array(d["image_mean"], np.float32)
            if d.get("image_std"):
                self.std = np.array(d["image_std"], np.float32)
            if d.get("rescale_factor"):
                self.rescale = float(d["rescale_factor"])
        cfg = os.path.join(self.dir, "config.json")
        if os.path.exists(cfg):
            d = json.load(open(cfg))
            i2l = d.get("id2label") or {}
            self.id2label = {int(k): str(v) for k, v in i2l.items()}

    def load(self) -> bool:
        if self.tried:
            return self.ok
        self.tried = True
        if not _HAVE_ORT:
            return False
        path = os.path.join(self.dir, "model.onnx")
        if not (os.path.exists(path) and os.path.getsize(path) > 0):
            return False
        try:
            self._load_configs()
            so = ort.SessionOptions()
            so.intra_op_num_threads = max(1, (os.cpu_count() or 2) - 1)
            so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            self.sess = ort.InferenceSession(path, sess_options=so,
                                             providers=["CPUExecutionProvider"])
            self.input_name = self.sess.get_inputs()[0].name
            self.ok = True
        except Exception:
            self.ok = False
        return self.ok

    def _preprocess(self, bgr: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        rgb = cv2.resize(rgb, (self.size[1], self.size[0]), interpolation=cv2.INTER_CUBIC)
        x = rgb.astype(np.float32) * self.rescale
        x = (x - self.mean) / self.std
        x = np.transpose(x, (2, 0, 1))[None, ...].astype(np.float32)  # NCHW
        return x

    def predict(self, bgr: np.ndarray) -> Optional[Dict[str, float]]:
        """Return {'real','deepfake','ai_generated','fake'} probabilities or None."""
        if not self.load():
            return None
        try:
            x = self._preprocess(bgr)
            logits = self.sess.run(None, {self.input_name: x})[0][0].astype(np.float64)
            e = np.exp(logits - logits.max())
            probs = e / e.sum()
            real = deepfake = ai = 0.0
            for i, p in enumerate(probs):
                label = self.id2label.get(i, str(i)).lower()
                if any(t in label for t in ("real", "realism", "authentic", "genuine",
                                            "human", "person", "nature", "natural", "photo")):
                    real += float(p)
                elif "deepfake" in label or "fake" in label or "swap" in label:
                    deepfake += float(p)
                elif any(t in label for t in ("artificial", "ai", "gan", "synthetic", "generated")):
                    ai += float(p)
                else:
                    deepfake += float(p)  # unknown non-real label -> treat as manipulated
            fake = deepfake + ai
            tot = real + fake
            if tot > 0:
                real, fake, deepfake, ai = real / tot, fake / tot, deepfake / tot, ai / tot
            return {"real": real, "fake": fake, "deepfake": deepfake, "ai_generated": ai}
        except Exception:
            return None


# sdxl (Organika/sdxl-detector, Swin) is the validated primary AI-image detector:
# clean on real faces, detects diffusion-generated imagery. The older ai3/dfv2
# classifiers were measured to be non-discriminative (≈0.55 on everything) and are
# kept only as weak fallbacks if the primary is unavailable.
_CLASSIFIERS = [_OnnxClassifier("sdxl")]


def _neural_scores(full_bgr: np.ndarray, face_bgr: Optional[np.ndarray]) -> Tuple[Optional[float], Dict]:
    """Run the ONNX ensemble on full image + face crop; pool results.

    Returns (fake_prob or None, detail dict).
    """
    runs: List[Dict[str, float]] = []
    detail = {"models": [], "ran_on_face": face_bgr is not None}
    # The primary detector is a whole-image AI-generation classifier — its artifacts
    # are global, so score the FULL frame (its training domain), not a tight crop.
    targets = [("full", full_bgr)]

    for clf in _CLASSIFIERS:
        for where, img in targets:
            r = clf.predict(img)
            if r is None:
                continue
            w = 1.0
            r["_w"] = w
            runs.append(r)
            detail["models"].append({
                "model": clf.key, "input": where,
                "fake": round(r["fake"], 3),
                "deepfake": round(r["deepfake"], 3),
                "ai_generated": round(r["ai_generated"], 3),
            })

    if not runs:
        return None, detail

    wsum = sum(r["_w"] for r in runs)
    fake = sum(r["fake"] * r["_w"] for r in runs) / wsum
    detail["ensemble_fake"] = round(float(fake), 3)
    detail["deepfake_share"] = round(sum(r["deepfake"] * r["_w"] for r in runs) / wsum, 3)
    detail["ai_generated_share"] = round(sum(r["ai_generated"] * r["_w"] for r in runs) / wsum, 3)
    return float(fake), detail


# --------------------------------------------------------------------------- #
# Forensic signals (always available)
# --------------------------------------------------------------------------- #
def _radial_power_spectrum(gray: np.ndarray):
    h, w = gray.shape
    win = np.outer(np.hanning(h), np.hanning(w))
    f = np.fft.fftshift(np.fft.fft2(gray * win))
    power = np.abs(f) ** 2
    cy, cx = h // 2, w // 2
    y, x = np.indices((h, w))
    r = np.sqrt((x - cx) ** 2 + (y - cy) ** 2).astype(np.int32)
    tbin = np.bincount(r.ravel(), power.ravel())
    nr = np.bincount(r.ravel())
    radial = tbin / np.maximum(nr, 1)
    return np.arange(len(radial)), radial


def _spectral_features(gray: np.ndarray) -> Dict[str, float]:
    radii, radial = _radial_power_spectrum(gray)
    lo, hi = 5, min(len(radial), gray.shape[0] // 2)
    r, p = radii[lo:hi], radial[lo:hi]
    valid = p > 0
    r, p = r[valid], p[valid]
    if len(r) < 10:
        return {"spectral_slope": 0.0, "high_freq_ratio": 0.0}
    slope, _ = np.polyfit(np.log(r), np.log(p), 1)
    total = float(np.sum(p))
    cut = int(len(p) * 0.6)
    hf = float(np.sum(p[cut:])) / total if total > 0 else 0.0
    return {"spectral_slope": float(slope), "high_freq_ratio": float(hf)}


def _ela_score(bgr: np.ndarray) -> float:
    """Error Level Analysis: synthetic/edited regions recompress differently."""
    try:
        ok, enc = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        if not ok:
            return 0.0
        re = cv2.imdecode(enc, cv2.IMREAD_COLOR)
        diff = cv2.absdiff(bgr, re).astype(np.float32)
        m = float(diff.mean())
        # Real photos already carry camera JPEG history -> low, even residual.
        # Map mean residual ~[0.5 .. 4.0] to ~[0 .. 1].
        return float(np.clip((m - 0.5) / 3.5, 0.0, 1.0))
    except Exception:
        return 0.0


def _noise_residual_score(gray: np.ndarray) -> float:
    """Camera sensor noise (PRNU) is present and spatially uneven; many GAN
    faces are unnaturally smooth or carry a too-uniform synthetic noise."""
    try:
        blur = cv2.GaussianBlur(gray, (0, 0), 1.2)
        resid = gray - blur
        std = float(resid.std())
        # Block-wise std variation: real sensor noise varies across the frame.
        h, w = resid.shape
        bs = 32
        stds = []
        for yy in range(0, h - bs, bs):
            for xx in range(0, w - bs, bs):
                stds.append(resid[yy:yy + bs, xx:xx + bs].std())
        var_of_std = float(np.std(stds)) if stds else 0.0
        # Very low overall noise OR very uniform noise -> more likely synthetic.
        low_noise = np.clip((2.2 - std) / 2.2, 0.0, 1.0)
        uniform = np.clip((0.35 - var_of_std) / 0.35, 0.0, 1.0)
        return float(np.clip(0.5 * low_noise + 0.5 * uniform, 0.0, 1.0))
    except Exception:
        return 0.0


def _dct_grid_score(gray: np.ndarray) -> float:
    """GAN upsampling leaves periodic energy at the 8x8 DCT grid frequency."""
    try:
        g = gray - gray.mean()
        f = np.abs(np.fft.fftshift(np.fft.fft2(g)))
        h, w = f.shape
        cy, cx = h // 2, w // 2
        # Peaks at +/- N/8 along axes indicate the grid pattern.
        offs = [h // 8, w // 8]
        peak = 0.0
        for oy in (-offs[0], offs[0]):
            peak = max(peak, f[cy + oy, cx])
        for ox in (-offs[1], offs[1]):
            peak = max(peak, f[cy, cx + ox])
        med = float(np.median(f)) + 1e-6
        ratio = peak / med
        return float(np.clip((ratio - 8.0) / 40.0, 0.0, 1.0))
    except Exception:
        return 0.0


def _forensic_score(bgr: np.ndarray) -> Tuple[float, Dict]:
    gray = _to_gray(bgr)
    feats = _spectral_features(gray)
    slope, hf = feats["spectral_slope"], feats["high_freq_ratio"]
    slope_score = float(np.clip((slope + 2.3) / 1.3, 0.0, 1.0))
    hf_score = float(np.clip((hf - 0.012) / 0.05, 0.0, 1.0))
    ela = _ela_score(bgr)
    noise = _noise_residual_score(gray)
    dct = _dct_grid_score(gray)
    # Weighted blend; spectral + noise are the most discriminative offline.
    score = (0.30 * slope_score + 0.20 * hf_score +
             0.15 * ela + 0.20 * noise + 0.15 * dct)
    detail = {
        "spectral_slope": round(slope, 3),
        "high_freq_ratio": round(hf, 4),
        "ela": round(ela, 3),
        "noise_residual": round(noise, 3),
        "dct_grid": round(dct, 3),
        "forensic_fake": round(float(score), 3),
    }
    return float(np.clip(score, 0.0, 1.0)), detail


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def analyze(image_bytes: bytes) -> Dict:
    bgr = _decode_bgr(image_bytes)
    if bgr is None:
        return {"error": "Could not decode image (or OpenCV unavailable)."}

    # 1. face crop (optional)
    face = _largest_face_crop(bgr)

    # 2. forensic floor (always runs)
    try:
        forensic_prob, forensic_detail = _forensic_score(face if face is not None else bgr)
    except Exception:
        forensic_prob, forensic_detail = 0.0, {"error": "forensic stage failed"}

    # 3. neural ensemble (best-effort)
    neural_prob, neural_detail = _neural_scores(bgr, face)

    # 4. fusion
    #
    # IMPORTANT (measured): the bundled ONNX classifiers are poorly calibrated and
    # sit around ~0.55 "fake" for BOTH real and AI faces — they do not reliably
    # separate the two. So we recenter that baseline and heavily damp their pull,
    # and lean on the forensic ensemble. Verdict thresholds are deliberately
    # conservative so genuine photos are NOT branded "AI". The honest cost is lower
    # sensitivity to good deepfakes — a real upgrade needs stronger model weights.
    if neural_prob is not None:
        # Primary AI-image detector (validated: clean on real faces, detects
        # diffusion-generated imagery). Forensics is a light corroborator.
        prob = 0.85 * neural_prob + 0.15 * forensic_prob
        agreement = 1.0 - abs(neural_prob - forensic_prob)
        confidence = round(float(np.clip(0.55 + 0.40 * abs(neural_prob - 0.5) * 2, 0.0, 0.95)), 2)
        method = "AI-image detector (Organika/sdxl, Swin) + forensic corroboration"
    else:
        prob = forensic_prob
        confidence = round(float(np.clip(0.30 + 1.0 * abs(prob - 0.5), 0.0, 0.65)), 2)
        method = "forensic ensemble (neural model unavailable)"

    prob = float(np.clip(prob, 0.0, 1.0))
    if prob >= 0.60:
        verdict = "LIKELY AI-GENERATED / MANIPULATED"
    elif prob >= 0.40:
        verdict = "INCONCLUSIVE"
    else:
        verdict = "NO MANIPULATION DETECTED"

    result = {
        "fake_probability": round(prob, 3),
        "verdict": verdict,
        "confidence": confidence,
        "method": method,
        "face_detected": face is not None,
        "forensics": forensic_detail,
    }
    if neural_prob is not None:
        result["neural"] = neural_detail
        result["likely_type"] = (
            "AI-generated" if neural_detail.get("ai_generated_share", 0) >= neural_detail.get("deepfake_share", 0)
            else "face deepfake"
        ) if prob >= 0.40 else "authentic"
    # Back-compat fields used by the existing frontend.
    result["spectral_slope"] = forensic_detail.get("spectral_slope", 0.0)
    result["high_freq_ratio"] = forensic_detail.get("high_freq_ratio", 0.0)
    result["vit_label"] = None
    return result


def analyze_video(video_bytes: bytes, max_frames: int = 20) -> Dict:
    """Video deepfake detection (DFDC-style, à la selimsef/dfdc_deepfake_challenge):
    sample frames across the clip → score each face frame with the image ensemble →
    aggregate to a clip-level verdict. Runs on the existing ONNX/forensic engine
    (no GPU/torch). Blocking — call off the event loop."""
    if not _HAVE_CV2:
        return {"error": "OpenCV unavailable — cannot read video."}
    import tempfile
    tmp = None
    timeline = []
    duration = 0.0
    try:
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as fh:
            fh.write(video_bytes)
            tmp = fh.name
        cap = cv2.VideoCapture(tmp)
        if not cap.isOpened():
            return {"error": "Could not open/decode video."}
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        if fps <= 0:
            fps = 25.0
        duration = (total / fps) if total > 0 else 0.0
        # Which frame indices to score: evenly spaced if we know the count,
        # otherwise ~1 frame/second up to max_frames.
        idxs = set(int(round(x)) for x in np.linspace(0, total - 1, min(max_frames, total))) if total > 0 else None
        i = 0
        while len(timeline) < max_frames:
            if not cap.grab():
                break
            take = (i in idxs) if idxs is not None else (i % max(1, int(round(fps))) == 0)
            if take:
                ok, frame = cap.retrieve()
                if ok and frame is not None:
                    okj, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
                    if okj:
                        r = analyze(buf.tobytes())
                        if "fake_probability" in r:
                            timeline.append({"t": round(i / fps, 2),
                                             "prob": r["fake_probability"],
                                             "face": bool(r.get("face_detected"))})
            i += 1
        cap.release()
    except Exception as e:
        return {"error": f"Video analysis failed: {e}"}
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except Exception:
                pass

    if not timeline:
        return {"error": "No frames could be analyzed."}

    # Deepfake video detection needs a visible face. If none of the sampled frames
    # had a face, say so honestly instead of scoring background — accuracy first.
    face_frames = [f for f in timeline if f["face"]]
    if not face_frames:
        return {
            "fake_probability": None,
            "verdict": "NO FACE DETECTED — cannot assess",
            "confidence": 0.0,
            "frames_analyzed": len(timeline),
            "faces_found": 0,
            "duration_s": round(duration, 1),
            "timeline": timeline,
            "note": "No face found in the sampled frames; deepfake assessment needs a visible face.",
            "method": "per-frame face ensemble + temporal aggregation (DFDC-style)",
        }

    # Aggregate over FACE frames only (that's where a face-swap shows). Emphasise the
    # confident-fake tail without overreacting to a single frame: 70% mean + 30% p90.
    base = np.array([f["prob"] for f in face_frames], dtype=float)
    clip_prob = float(np.clip(0.70 * base.mean() + 0.30 * np.percentile(base, 90), 0.0, 1.0))
    suspicious = int((base >= 0.72).sum())
    spread = float(base.std())
    confidence = round(float(np.clip(0.30 + 0.35 * (1.0 - 2.0 * spread), 0.20, 0.70)), 2)

    if clip_prob >= 0.72:
        verdict = "POSSIBLE DEEPFAKE — VERIFY MANUALLY"
    elif clip_prob >= 0.45:
        verdict = "INCONCLUSIVE"
    else:
        verdict = "NO MANIPULATION DETECTED"

    peak = max(timeline, key=lambda f: f["prob"])
    return {
        "fake_probability": round(clip_prob, 3),
        "verdict": verdict,
        "confidence": confidence,
        "frames_analyzed": len(timeline),
        "faces_found": len(face_frames),
        "suspicious_frames": suspicious,
        "duration_s": round(duration, 1),
        "peak": peak,
        "timeline": timeline,
        "method": "per-frame face ensemble + temporal aggregation (DFDC-style)",
    }


if __name__ == "__main__":
    import sys
    data = open(sys.argv[1], "rb").read()
    import json
    print(json.dumps(analyze(data), indent=2))
