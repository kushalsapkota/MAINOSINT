# Running the platform in containers

The whole stack — **backend + frontend + embedded database + LLM** — runs with
one command. No Python, no venv, no manual model setup needed on the host.

## What's inside

| Service       | What it is                                            | Port(s) |
|---------------|-------------------------------------------------------|---------|
| `app`         | FastAPI web UI/API **+ embedded DuckDB** (the "database" — it reads the `.jsonl` files in-process, so there's no separate DB server) | 8000 (HTTPS), 1935/8554/8888 (streaming) |
| `ollama`      | Local LLM server used by the AI agent & report tools  | 11434   |
| `ollama-init` | One-shot helper that pulls the model, then exits      | —       |

## Prerequisites

Docker Engine + Compose plugin. Check with:

```bash
docker --version && docker compose version
```

(Neither is installed on this box yet — install Docker Desktop, or on Linux:
`curl -fsSL https://get.docker.com | sh`.)

**GPU is enabled by default.** Both `app` (PyTorch) and `ollama` request all
NVIDIA GPUs, so the host needs an NVIDIA driver + the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).
Verify with `docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi`.

No GPU? Remove the two `deploy:` blocks from `docker-compose.yml` and change
`cu124` to `cpu` in the `Dockerfile`'s torch install line.

## Run it

```bash
cd hackathon
cp .env.example .env          # optional: change the LLM model
docker compose up --build     # first build is slow (PyTorch + insightface)
```

Then open: **https://localhost:8000/** (accept the self-signed certificate).

Other entry points: `/camera/dashboard`, `/telegram`, `/agent`.

Stop with `Ctrl-C`, or run detached with `docker compose up --build -d` and stop
with `docker compose down`.

## Where the data lives

To keep the image small, the big/mutable data is mounted from the host, not
baked in:

- `./models/` (≈2.1 GB ML models), `./logs_data/`, `./recordings/`
- `./face_encodings.pkl`, `./watchlist.pkl` — written back during face enrollment
- Pulled Ollama models persist in the `ollama-data` named volume

The citizen/leaks `.jsonl` datasets *are* baked into the image so the platform
works out of the box; replace them and rebuild to update.

## Common tweaks

- **Different LLM:** set `OSINT_AI_MODEL` in `.env` (e.g. `llama3.2:3b`).
- **GPU for Ollama:** add a `deploy.resources.reservations.devices` GPU block to
  the `ollama` service (needs the NVIDIA Container Toolkit).
- **Streaming (RTMP/RTSP/HLS):** drop a Linux `mediamtx` binary into a
  `mediamtx/` dir and rebuild; it self-disables when absent.
- **Face engine (InsightFace vs DeepFace-YOLO):** InsightFace is the default.
  The admin can switch to DeepFace (YOLO detector) at runtime on the **/admin**
  page — or set `OSINT_FACE_ENGINE=deepface` / `OSINT_FACE_MODEL=ArcFace` to make
  it the boot default. DeepFace pulls in TensorFlow (larger image) and downloads
  its weights to `~/.deepface` on first use. For offline images, bake them in:
  `docker build --build-arg PREFETCH_FACE_WEIGHTS=1 .` (or run
  `python download_face_models.py` and mount `~/.deepface`). Each engine keeps its
  own `face_encodings_*.pkl` / `watchlist_*.pkl`; switching engines reloads them.
