#!/bin/bash
# Launch the Nepal Police OSINT Platform on macOS (Apple Silicon).
# Uses the local-disk venv but runs from the project dir so all data paths resolve.
cd "$(dirname "$0")"

# Pick the first venv that actually exists: local ./venv, then ~/osint-venv.
if [ -x "./venv/bin/python" ]; then
    VENV="./venv"
elif [ -x "$HOME/osint-venv/bin/python" ]; then
    VENV="$HOME/osint-venv"
else
    echo "No venv found (looked in ./venv and $HOME/osint-venv) — run the setup first."
    exit 1
fi

# CPU-only box: hide any GPU so torch/onnxruntime never probe CUDA/Triton
# (this server has the +cpu torch build; this is belt-and-suspenders).
export CUDA_VISIBLE_DEVICES=""

echo "============================================================"
echo " Nepal Police OSINT Platform"
echo " Search UI : https://localhost:8000/"
echo " Dashboard : https://localhost:8000/camera/dashboard"
echo " Accept the self-signed cert warning in your browser."
echo "============================================================"

exec "$VENV/bin/python" main.py
