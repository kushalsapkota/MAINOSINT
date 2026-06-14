"""
Manage the bundled MediaMTX RTMP server as a subprocess.
RTMP ingest on :1935  ->  RTSP on :8554  +  HLS on :8888  (API on 127.0.0.1:9997).
"""
import atexit
import json
import os
import subprocess
import urllib.request

_DIR = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(_DIR, "mediamtx", "mediamtx")
CFG = os.path.join(_DIR, "mediamtx_config.yml")
LOG = "/tmp/mediamtx.log"

RTMP_PORT = 1935
RTSP_PORT = 8554
HLS_PORT = 8888
API = "http://127.0.0.1:9997"

_proc = None


def available():
    return os.path.exists(BIN)


def running():
    return _proc is not None and _proc.poll() is None


def start():
    global _proc
    if running():
        return True
    if not available():
        print("[RTMP] MediaMTX binary not found")
        return False
    try:
        subprocess.run(["pkill","-f","mediamtx/mediamtx"], capture_output=True)
    except Exception:
        pass
    try:
        logf = open(LOG, "a")
        _proc = subprocess.Popen([BIN, CFG], stdout=logf, stderr=subprocess.STDOUT,
                                 cwd=os.path.join(_DIR, "mediamtx"))
        atexit.register(stop)
        print(f"[RTMP] MediaMTX started (pid {_proc.pid}) — rtmp://*:{RTMP_PORT}/<name>")
        return True
    except Exception as e:
        print(f"[RTMP] start error: {e}")
        return False


def stop():
    global _proc
    if running():
        try:
            _proc.terminate()
        except Exception:
            pass
    _proc = None


def active_streams():
    """Names of currently-publishing streams (e.g. ['cam1'])."""
    try:
        with urllib.request.urlopen(f"{API}/v3/paths/list", timeout=2) as r:
            data = json.load(r)
        out = []
        for p in data.get("items", []):
            if p.get("source"):           # something is publishing this path
                out.append({"name": p.get("name"),
                            "ready": bool(p.get("ready")),
                            "readers": len(p.get("readers", []))})
        return out
    except Exception:
        return []
