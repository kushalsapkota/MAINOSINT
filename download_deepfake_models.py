#!/usr/bin/env python3
"""One-time downloader for the deepfake-detector ONNX models.

Fetches the two ensemble classifiers + their preprocessing configs into
models/deepfake/. Safe to re-run: existing, non-empty files are skipped.
After this completes once, detection runs fully offline.
"""
import json
import os
import sys
import urllib.request

BASE = "https://huggingface.co/{repo}/resolve/main/{path}"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "deepfake")

# fp32 ONNX for best accuracy. label maps are read from each config.json.
MODELS = {
    # Primary AI-image detector (Swin) — validated to keep real photos clean while
    # detecting diffusion-generated imagery.
    "sdxl": {
        "repo": "Organika/sdxl-detector",
        "onnx": "onnx/model.onnx",
    },
    "ai3": {
        "repo": "prithivMLmods/AI-vs-Deepfake-vs-Real-ONNX",
        "onnx": "onnx/model.onnx",
    },
    "dfv2": {
        "repo": "onnx-community/Deep-Fake-Detector-v2-Model-ONNX",
        "onnx": "onnx/model.onnx",
    },
}
CONFIGS = ["config.json", "preprocessor_config.json"]


def _download(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print(f"  skip (exists): {dest}")
        return
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "deepfake-dl/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length", 0))
        done = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                pct = 100 * done / total
                sys.stdout.write(f"\r  {os.path.basename(dest)}: {done>>20}/{total>>20} MB ({pct:4.1f}%)")
                sys.stdout.flush()
    os.replace(tmp, dest)
    print(f"\r  done: {dest} ({os.path.getsize(dest)>>20} MB)            ")


def main():
    for key, spec in MODELS.items():
        d = os.path.join(ROOT, key)
        os.makedirs(d, exist_ok=True)
        print(f"[{key}] {spec['repo']}")
        _download(BASE.format(repo=spec["repo"], path=spec["onnx"]), os.path.join(d, "model.onnx"))
        for c in CONFIGS:
            try:
                _download(BASE.format(repo=spec["repo"], path=c), os.path.join(d, c))
            except Exception as e:
                print(f"  warn: {c} -> {e}")
    print("All deepfake models ready in", ROOT)


if __name__ == "__main__":
    main()
