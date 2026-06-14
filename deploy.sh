#!/usr/bin/env bash
# ===========================================================================
#  Nepal Police OSINT Platform — ONE-CLICK DEPLOY
#
#  Takes a bare Linux box to a running platform with a single command:
#
#      ./deploy.sh
#
#  It is IDEMPOTENT: every step checks for "already done" and skips it, so
#  re-running on an already-provisioned box just verifies and (re)launches.
#  Nothing is downloaded or reinstalled twice.
#
#  What it does, in order:
#    1. System libraries (apt)        — opencv / soundfile / ffmpeg / build deps
#    2. Python venv + PyTorch (CPU)   — CPU wheel by default; --gpu for CUDA
#    3. App dependencies              — requirements.txt, then drop Triton
#    4. ML models                     — face / deepfake / mediamtx (skips if present)
#    5. Ollama                        — install, serve, pull the chat model
#    6. Launch                        — main.py builds the cert + DuckDB itself,
#                                       then serves https://<host>:8000
#
#  Flags:
#    --gpu         install the CUDA PyTorch build (default: CPU-only — the
#                  CPU box SEGFAULTS on the GPU build, see deploy notes)
#    --restart     stop a server already on the port and relaunch it
#    --no-ollama   skip Ollama install/serve/pull (AI agent stays offline)
#    --no-launch   provision everything but don't start the server
#    -h | --help   show this help
# ===========================================================================
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"

# --------------------------------------------------------------------------
# Config (env-overridable) + flags
# --------------------------------------------------------------------------
VENV="${OSINT_VENV:-./venv}"
PORT="${OSINT_PORT:-8000}"
PY="${OSINT_PYTHON:-python3}"

# Chat model: read from .env if present, else the project default.
MODEL="$(grep -E '^OSINT_AI_MODEL=' .env 2>/dev/null | cut -d= -f2- || true)"
MODEL="${MODEL:-qwen2.5:3b}"

USE_GPU=0; FORCE_RESTART=0; SKIP_OLLAMA=0; DO_LAUNCH=1
for a in "$@"; do
  case "$a" in
    --gpu)        USE_GPU=1 ;;
    --restart)    FORCE_RESTART=1 ;;
    --no-ollama)  SKIP_OLLAMA=1 ;;
    --no-launch)  DO_LAUNCH=0 ;;
    -h|--help)    sed -n '2,40p' "$0"; exit 0 ;;
    *) echo "Unknown flag: $a (try --help)"; exit 2 ;;
  esac
done

# --------------------------------------------------------------------------
# Pretty logging
# --------------------------------------------------------------------------
step() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
ok()   { printf '   \033[1;32m✓\033[0m %s\n' "$*"; }
info() { printf '   • %s\n' "$*"; }
warn() { printf '   \033[1;33m!\033[0m %s\n' "$*"; }
die()  { printf '\n\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

# Run a command as root iff we aren't already root.
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"

printf '\033[1;36m'
echo "============================================================"
echo "  Nepal Police OSINT Platform — one-click deploy"
echo "  target: $ROOT   mode: $([ $USE_GPU -eq 1 ] && echo GPU || echo CPU-only)"
echo "============================================================"
printf '\033[0m'

# --------------------------------------------------------------------------
# 1. System libraries
# --------------------------------------------------------------------------
step "1/6  System libraries"
# These are the native libs the Python wheels load at runtime (see Dockerfile).
NEED_PKGS=(libgl1 libglib2.0-0 libsndfile1 libportaudio2 libespeak-ng1 ffmpeg build-essential cmake curl)
if command -v apt-get >/dev/null 2>&1; then
  MISSING=()
  for p in "${NEED_PKGS[@]}"; do
    dpkg -s "$p" >/dev/null 2>&1 || MISSING+=("$p")
  done
  if [ ${#MISSING[@]} -eq 0 ]; then
    ok "all system libraries already present"
  else
    info "installing: ${MISSING[*]}"
    $SUDO apt-get update -qq
    $SUDO apt-get install -y --no-install-recommends "${MISSING[@]}" >/dev/null
    ok "system libraries installed"
  fi
else
  warn "no apt-get — assuming system libs are managed elsewhere (skipping)"
fi

# --------------------------------------------------------------------------
# 2. Python venv + PyTorch
# --------------------------------------------------------------------------
step "2/6  Python venv + PyTorch"
if [ ! -x "$VENV/bin/python" ]; then
  info "creating venv at $VENV"
  "$PY" -m venv "$VENV"
fi
VPY="$VENV/bin/python"
# Upgrade pip + wheel only — NOT setuptools: the CPU torch wheel pins setuptools<82
# and bumping it just spawns a noisy (harmless) resolver conflict.
"$VPY" -m pip install --quiet --upgrade pip wheel

# Install the right torch build BEFORE requirements so the resolve sticks to it.
TORCH_OK=0
"$VPY" - <<'PY' >/dev/null 2>&1 && TORCH_OK=1 || true
import torch, sys
# CPU box must be on a +cpu build; a CUDA build segfaults (libtriton.so) on import.
sys.exit(0 if "+cpu" in torch.__version__ else 1)
PY
if [ $USE_GPU -eq 1 ]; then
  info "installing CUDA PyTorch (cu124)"
  "$VPY" -m pip install --quiet torch torchvision --index-url https://download.pytorch.org/whl/cu124
  ok "CUDA PyTorch installed"
elif [ $TORCH_OK -eq 1 ]; then
  ok "CPU PyTorch already installed ($("$VPY" -c 'import torch;print(torch.__version__)'))"
else
  info "installing CPU PyTorch (download.pytorch.org/whl/cpu)"
  "$VPY" -m pip install --quiet torch torchvision --index-url https://download.pytorch.org/whl/cpu
  ok "CPU PyTorch installed"
fi

# --------------------------------------------------------------------------
# 3. Application dependencies
# --------------------------------------------------------------------------
step "3/6  Application dependencies"
# Use a marker so a clean re-run is fast. Bump the marker if requirements change.
REQ_HASH="$(sha1sum requirements.txt | cut -c1-12)"
MARKER="$VENV/.osint-deps-$REQ_HASH"
if [ -f "$MARKER" ]; then
  ok "requirements.txt already satisfied (marker $REQ_HASH)"
else
  info "installing requirements.txt (this is the slow step on a fresh box)"
  "$VPY" -m pip install --quiet -r requirements.txt
  # DeepFace/ultralytics drag in a Triton-bundling torch wheel whose native
  # module SEGFAULTS next to onnxruntime + TF. We never compile kernels — drop it.
  "$VPY" -m pip uninstall -y triton >/dev/null 2>&1 || true
  touch "$MARKER"
  ok "application dependencies installed (Triton removed)"
fi
# Hard guard: requirements must not have clobbered torch back to a GPU build on a CPU run.
if [ $USE_GPU -eq 0 ]; then
  "$VPY" -c 'import torch,sys; sys.exit(0 if "+cpu" in torch.__version__ else 1)' \
    || die "torch is a non-CPU build ($("$VPY" -c 'import torch;print(torch.__version__)')) — would segfault. Re-run: $VPY -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu --force-reinstall"
fi

# --------------------------------------------------------------------------
# 4. ML models  (each downloader is itself idempotent — skips existing files)
# --------------------------------------------------------------------------
step "4/6  ML models"
if [ -f mediamtx/mediamtx ]; then
  ok "mediamtx binary present"
else
  info "fetching mediamtx (RTMP ingest)"; "$VPY" download_mediamtx.py || warn "mediamtx fetch failed — RTMP push will self-disable"
fi
# Deepfake ONNX models (downloader skips non-empty files).
info "verifying deepfake models"; "$VPY" download_deepfake_models.py || warn "deepfake model fetch incomplete — detector falls back at runtime"
ok "models verified ($(du -sh models 2>/dev/null | cut -f1) in ./models)"
# InsightFace recognition weights auto-download on first server boot if absent.

# --------------------------------------------------------------------------
# 5. Ollama (local LLM for the intelligence agent)
# --------------------------------------------------------------------------
step "5/6  Ollama (local LLM)"
if [ $SKIP_OLLAMA -eq 1 ]; then
  warn "skipped (--no-ollama) — the AI agent will be unavailable"
else
  if ! command -v ollama >/dev/null 2>&1; then
    info "installing ollama"
    curl -fsSL https://ollama.com/install.sh | $SUDO sh
  fi
  ok "ollama present ($(command -v ollama))"
  # Make sure the daemon is up.
  if ! curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1; then
    info "starting ollama serve (background → ollama.log)"
    setsid ollama serve >"$ROOT/ollama.log" 2>&1 < /dev/null &
    for _ in $(seq 1 30); do
      curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1 && break; sleep 1
    done
  fi
  curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1 \
    && ok "ollama daemon responding" || warn "ollama daemon not responding yet"
  # Pull the chat model if we don't already have it.
  if ollama list 2>/dev/null | awk '{print $1}' | grep -qx "$MODEL"; then
    ok "model '$MODEL' already pulled"
  else
    info "pulling model '$MODEL' (one-time)"; ollama pull "$MODEL" || warn "model pull failed — agent will be degraded"
  fi
fi

# --------------------------------------------------------------------------
# 6. Launch  (main.py self-generates cert.pem/key.pem and builds the DuckDB)
# --------------------------------------------------------------------------
step "6/6  Launch"
if [ $DO_LAUNCH -eq 0 ]; then
  ok "provisioning complete — launch skipped (--no-launch). Start later with: ./deploy.sh"
  exit 0
fi

# Is something already serving the port?
EXISTING_PID="$(ss -ltnp 2>/dev/null | grep ":$PORT " | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2 || true)"
if [ -n "$EXISTING_PID" ]; then
  if [ $FORCE_RESTART -eq 1 ]; then
    info "stopping existing server (pid $EXISTING_PID)"   # kill by listening PID, never pkill -f
    kill "$EXISTING_PID" 2>/dev/null || true
    for _ in $(seq 1 15); do ss -ltn 2>/dev/null | grep -q ":$PORT " || break; sleep 1; done
  else
    ok "server already running on port $PORT (pid $EXISTING_PID) — leaving it. Use --restart to relaunch."
    echo
    echo "    https://localhost:$PORT/"
    exit 0
  fi
fi

# Detached, sandbox-safe launch. CUDA hidden so torch/onnxruntime never probe it.
info "starting platform → server.log"
CUDA_VISIBLE_DEVICES="" setsid "$VPY" main.py >"$ROOT/server.log" 2>&1 < /dev/null &

# Poll the health endpoint until it answers (model load takes a few seconds).
info "waiting for the server to come up"
UP=0
for _ in $(seq 1 60); do
  if curl -fsk "https://localhost:$PORT/api/sensors" >/dev/null 2>&1; then UP=1; break; fi
  sleep 1
done

echo
if [ $UP -eq 1 ]; then
  printf '\033[1;32m'
  echo "============================================================"
  echo "  ✓ Nepal Police OSINT Platform is LIVE"
  echo "============================================================"
  printf '\033[0m'
  echo "  Search UI   : https://localhost:$PORT/"
  echo "  Dashboard   : https://localhost:$PORT/camera/dashboard"
  echo "  Field PWA   : https://localhost:$PORT/m"
  echo "  Logs        : tail -f $ROOT/server.log"
  echo "  Stop        : ./stop.sh"
  echo "  (accept the self-signed certificate warning in the browser)"
else
  warn "server did not answer on https://localhost:$PORT within 60s"
  echo "   last log lines:"; tail -n 15 "$ROOT/server.log" 2>/dev/null | sed 's/^/     /'
  die "startup failed — see $ROOT/server.log"
fi
