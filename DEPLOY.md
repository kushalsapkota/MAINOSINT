# One-Click Deploy

Take a bare Linux box to a running Nepal Police OSINT Platform with a single command.

```bash
./deploy.sh
```

That's it. On a fresh machine this installs everything; on an already-set-up
machine it verifies each piece and (re)launches. It is **idempotent** — safe to
run as many times as you like, nothing is downloaded or reinstalled twice.

When it finishes you'll see:

```
  Search UI   : https://localhost:8000/
  Dashboard   : https://localhost:8000/camera/dashboard
  Field PWA   : https://localhost:8000/m
```

Accept the self-signed certificate warning in the browser.

## What it provisions

| Step | What | Skips when… |
|------|------|-------------|
| 1 | System libs (opencv/ffmpeg/audio/build) via apt | already installed |
| 2 | Python venv + **CPU** PyTorch | venv has a `+cpu` torch build |
| 3 | `requirements.txt`, then removes Triton | deps marker matches `requirements.txt` |
| 4 | ML models (face / deepfake / mediamtx) | files already on disk |
| 5 | Ollama install → serve → pull chat model | model already pulled |
| 6 | Launch `main.py` (it self-generates the cert + builds the DuckDB) | a server already holds the port |

## Flags

| Flag | Effect |
|------|--------|
| `--gpu` | Install the CUDA PyTorch build. **Default is CPU-only** — the GPU build segfaults (`libtriton.so`) on a CPU box. |
| `--restart` | Stop the server already on the port and relaunch it. |
| `--no-ollama` | Skip Ollama entirely (AI agent stays offline). |
| `--no-launch` | Provision everything but don't start the server. |
| `--help` | Show usage. |

Env overrides: `OSINT_PORT` (default 8000), `OSINT_VENV` (default `./venv`),
`OSINT_PYTHON` (default `python3`). The chat model is read from `.env`
(`OSINT_AI_MODEL=`), defaulting to `qwen2.5:3b`.

## Stop

```bash
./stop.sh
```

Stops by the listening PID on the port. **Never** `pkill -f "python main.py"` —
the killer shell's own argv contains that string, so it kills itself first.

## Notes for operators

- **CPU-only is the supported default.** Reinstalling torch (or any lib that drags
  in the GPU wheel) brings back the startup segfault. Re-running `./deploy.sh`
  detects a non-CPU torch build and aborts with the exact fix command.
- The server logs to `server.log`; Ollama logs to `ollama.log`.
- First boot takes a few extra seconds while InsightFace/torch CPU models load
  and the DuckDB registry is built from `doit_complete.jsonl` + `data/*.jsonl`.
