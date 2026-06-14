#!/usr/bin/env python3
"""One-time downloader for the MediaMTX RTMP server binary.

`rtmp_server.py` launches `mediamtx/mediamtx`; when it's absent, RTMP push ingest
self-disables. This fetches the linux_amd64 static binary into ./mediamtx/ so
`rtmp_server.start()` can run it on boot (enabling rtmp://<host>:1935/<camId>).

MediaMTX is a single static Go binary — no runtime deps. Safe to re-run: skips if
the binary already exists. Override the pinned version with OSINT_MEDIAMTX_VERSION.
"""
import os
import sys
import tarfile
import tempfile
import urllib.request

VERSION = os.getenv("OSINT_MEDIAMTX_VERSION", "v1.11.3")
ARCH = os.getenv("OSINT_MEDIAMTX_ARCH", "linux_amd64")
_DIR = os.path.dirname(os.path.abspath(__file__))
DEST_DIR = os.path.join(_DIR, "mediamtx")
BIN = os.path.join(DEST_DIR, "mediamtx")
URL = ("https://github.com/bluenviron/mediamtx/releases/download/"
       f"{VERSION}/mediamtx_{VERSION}_{ARCH}.tar.gz")


def main():
    if os.path.exists(BIN) and os.path.getsize(BIN) > 0:
        print(f"✅ already present: {BIN}")
        return 0
    os.makedirs(DEST_DIR, exist_ok=True)
    print(f"⬇️  downloading MediaMTX {VERSION} ({ARCH}) …\n    {URL}")
    try:
        with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp:
            req = urllib.request.Request(URL, headers={"User-Agent": "mediamtx-dl/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                tmp.write(r.read())
            tarball = tmp.name
        with tarfile.open(tarball, "r:gz") as tf:
            # Extract just the binary (and keep the bundled yml as a reference).
            for member in tf.getmembers():
                if os.path.basename(member.name) == "mediamtx" and member.isfile():
                    member.name = "mediamtx"
                    tf.extract(member, DEST_DIR)
                    break
            else:
                print("❌ 'mediamtx' binary not found in the archive")
                return 1
        os.chmod(BIN, 0o755)
        os.unlink(tarball)
    except Exception as e:
        print(f"❌ download/extract failed: {e}")
        return 1
    print(f"✅ installed: {BIN} ({os.path.getsize(BIN) >> 20} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
