# ---------------------------------------------------------------------------
# Nepal Police OSINT Platform — application container
# Backend + frontend (FastAPI/uvicorn) + embedded DuckDB, all in one image.
# Ollama (the LLM) runs as a separate service — see docker-compose.yml.
# ---------------------------------------------------------------------------
FROM python:3.12-slim

# System libraries the Python deps need at runtime:
#   libgl1 / libglib2.0-0  -> opencv-python
#   libsndfile1            -> soundfile
#   libportaudio2          -> sounddevice
#   libespeak-ng1          -> pyttsx3 (offline TTS)
#   ffmpeg                 -> video decode / edge-tts / streaming helpers
#   build-essential, cmake -> building insightface & friends
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 \
        libglib2.0-0 \
        libsndfile1 \
        libportaudio2 \
        libespeak-ng1 \
        ffmpeg \
        build-essential \
        cmake \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Upgrade pip tooling first for faster, more reliable resolves
RUN pip install --no-cache-dir --upgrade pip setuptools wheel

# Install the CUDA PyTorch build BEFORE the rest, so the requirements resolve
# against it. These wheels bundle the CUDA runtime, so the slim base works as
# long as the container is given a GPU (see docker-compose.yml + NVIDIA toolkit).
# Switch cu124 -> cu121 if your driver is older, or -> cpu for a CPU-only image.
RUN pip install --no-cache-dir \
        torch torchvision \
        --index-url https://download.pytorch.org/whl/cu124

# Now the application dependencies (torch/torchvision already satisfied above)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# DeepFace/ultralytics pull a torch build that bundles Triton (a GPU-kernel JIT for
# torch.compile). We do CPU/ONNX inference and never compile kernels, and Triton's
# native module SEGFAULTS on import when it coexists with onnxruntime + TensorFlow
# in one process. Removing it is safe and stops the crash on engine switch.
RUN pip uninstall -y triton || true

# Application source (data/models come in via volumes — see compose file)
COPY . .

# Optional: pre-bake the DeepFace (YOLO-mode) face-engine weights into the image
# for fully-offline operation. OFF by default (keeps the image lean and the build
# fast — InsightFace is the default engine). Enable with:
#   docker build --build-arg PREFETCH_FACE_WEIGHTS=1 .
# Otherwise the weights auto-download to ~/.deepface the first time an admin
# switches to the DeepFace engine (needs network on that first switch).
ARG PREFETCH_FACE_WEIGHTS=0
RUN if [ "$PREFETCH_FACE_WEIGHTS" = "1" ]; then python download_face_models.py || true; fi

# Web UI / API (HTTPS).  RTMP / RTSP / HLS for the optional streaming server.
EXPOSE 8000 1935 8554 8888

# The LLM client (ollama-python) reads this; compose points it at the service.
ENV OLLAMA_HOST=http://ollama:11434 \
    OSINT_AI_MODEL=qwen2.5:3b \
    PYTHONUNBUFFERED=1

# main.py generates the self-signed cert, loads DuckDB, and starts uvicorn.
CMD ["python", "main.py"]
