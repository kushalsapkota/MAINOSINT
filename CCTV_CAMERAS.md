# CCTV — Bringing all 4 cameras live

The dashboard at **`/camera/dashboard`** shows a 2×2 grid of all four cameras. Tiles are
built dynamically from `GET /api/cameras`, so you never wire cameras into the page by hand —
add/remove a camera and the grid updates itself.

A tile shows **NO SIGNAL** until something feeds it video. Nothing is "unbuilt" — the tile is
just idle. This guide uses **phone/browser cameras** as the source.

## The four channels

From `cameras.json`:

| ID   | Label    | Location            |
|------|----------|---------------------|
| cam1 | Camera 1 | Main Gate           |
| cam2 | Camera 2 | Lobby / Reception   |
| cam3 | Camera 3 | Parking / Perimeter |
| cam4 | Camera 4 | Exit Checkpoint     |

## Bring a camera live from a phone

The server runs over **HTTPS** (`main.py` → uvicorn with `cert.pem` / `key.pem`). HTTPS is
**required**: browsers only expose `getUserMedia` (the camera API) on `https://` or `localhost`.
Over a plain `http://` LAN address the source page can't access the camera.

1. Find the server's LAN IP on the host: `hostname -I`. Call it `<SERVER-IP>`.
2. On each phone (same Wi‑Fi/LAN), open:
   `https://<SERVER-IP>:8000/camera/source/camN`  (N = 1, 2, 3, or 4)
3. Accept the self‑signed certificate warning, then **grant camera permission**.
4. Tap **Start Streaming**. The page captures frames and POSTs them to
   `/api/upload_frame/camN`.
5. Open `https://<SERVER-IP>:8000/camera/dashboard`. The matching tile flips from
   **NO SIGNAL** to **LIVE·WS** (or **LIVE·HTTP** if the WebSocket can't upgrade and it falls
   back to polling), with advancing frame and face counts.

Use **one phone per channel** to fill all four tiles (phone 1 → cam1, phone 2 → cam2, …), or
reuse fewer phones across channels one at a time. The source page also has quick links and a
cam1–4 picker.

**QR codes:** the source page shows a scannable QR code for each channel (cam1–4) and for the
dashboard. From a phone already on the page, point another phone's camera at a code to open
that channel and start streaming — no typing the IP. The codes encode the exact `origin`
(host:port + https) the page was reached on, so the scanning phone must be on the same network.

## How a frame travels (for reference)

```
phone camera ──getUserMedia──▶ /camera/source/camN  ──POST /api/upload_frame/camN──▶
  streaming.process_frame ─▶ process_frame_image (face / watchlist overlay)
     ├─▶ broadcast_frame  ─▶ WebSocket /ws/stream/camN  ─▶ dashboard tile (primary)
     └─▶ latest_frame     ─▶ GET /api/stream_frame/camN  ─▶ dashboard tile (HTTP fallback)
```

## Quick verification without a phone

You can prove the pipeline end-to-end by posting a single JPEG to an idle camera:

```bash
cd /root/hackathon
venv/bin/python -c "import cv2,numpy as np; cv2.imwrite('/tmp/t.jpg', np.full((360,480,3),60,np.uint8))"
curl -sk -X POST -F "file=@/tmp/t.jpg" https://localhost:8000/api/upload_frame/cam2
# camN.frame_count increments and live_source flips "idle" -> "browser":
curl -sk https://localhost:8000/api/cameras
# the stored frame is served back with X-Frame-Count > 0:
curl -sk -D - -o /dev/null https://localhost:8000/api/stream_frame/cam2 | grep -i x-frame-count
```

## Troubleshooting

- **Tile stays NO SIGNAL** — no source is streaming to that camera; start a phone source for it.
- **"Camera API unavailable / getUserMedia"** on the phone — you're on `http://`, not `https://`.
  Use the `https://` URL and accept the cert.
- **Tile shows LIVE·HTTP instead of LIVE·WS** — the WebSocket couldn't upgrade (proxy/cert);
  the dashboard automatically falls back to HTTP polling, so the feed still works.
- **`websockets` not installed** — `main.py` warns loudly on startup; `pip install websockets`
  for the lower-latency WebSocket path (HTTP polling works regardless).
