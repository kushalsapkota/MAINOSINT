#!/usr/bin/env python3
"""One-time downloader for the DeepFace (YOLO-mode) face engine weights.

DeepFace auto-fetches its weights on first use into ~/.deepface/weights
(or $DEEPFACE_HOME/.deepface/weights). For the offline / air-gapped deployment
we pre-seed them here so the very first admin switch to the DeepFace engine
doesn't stall on a download.

Running it triggers DeepFace's own download logic (robust across versions):
  - the recognition model weights  (e.g. arcface_weights.h5 ~130 MB)
  - the YOLO face detector weights  (yolov8n-face)

Set OSINT_FACE_MODELS to a comma list to fetch several recognition models, e.g.
  OSINT_FACE_MODELS=ArcFace,Facenet512 python download_face_models.py
Safe to re-run: DeepFace skips weights it already has.
"""
import os
import sys

import numpy as np

MODELS = os.getenv("OSINT_FACE_MODELS", os.getenv("OSINT_FACE_MODEL", "ArcFace"))
DETECTOR = os.getenv("OSINT_FACE_DETECTOR", "yolov8n")


def main():
    try:
        from deepface import DeepFace
    except Exception as e:
        print(f"❌ deepface not installed ({e}). Run: pip install deepface ultralytics tf-keras")
        return 1

    dummy = np.zeros((160, 160, 3), dtype=np.uint8)
    ok = True
    for model in [m.strip() for m in MODELS.split(",") if m.strip()]:
        print(f"⬇️  Fetching weights for model={model}, detector={DETECTOR} …")
        try:
            DeepFace.build_model(model)                       # recognition weights
            DeepFace.represent(dummy, model_name=model,        # + detector weights
                               detector_backend=DETECTOR,
                               enforce_detection=False, align=True)
            print(f"✅ {model} ready.")
        except Exception as e:
            ok = False
            print(f"⚠️  {model}: {e}")

    home = os.getenv("DEEPFACE_HOME", os.path.expanduser("~"))
    print("Weights cached under:", os.path.join(home, ".deepface", "weights"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
