import os
import re
import time
import json
import base64
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

import numpy as np
import cv2
from fastapi import WebSocket, WebSocketDisconnect

import config
import face_engine
import watchlist
import blockchain
import database as db

# pid -> {"name","status"} cache so per-frame identity lookups don't hit DuckDB every time.
_person_cache: Dict[str, Dict[str, Any]] = {}

def _person_label(pid: str) -> Dict[str, Any]:
    """Look up a matched person's display name + status from the registry (cached)."""
    pid = str(pid)
    if pid in _person_cache:
        return _person_cache[pid]
    name, status = None, None
    try:
        if db.conn is not None:
            cm = db.COLUMN_MAP or {}
            row = db.conn.execute(
                "SELECT * FROM records WHERE CAST(id AS VARCHAR) = ? LIMIT 1", [pid]
            ).fetchdf()
            if not row.empty:
                r = row.iloc[0]
                parts = [str(r.get(cm.get(k), "") or "").strip()
                         for k in ("first_name", "middle_name", "last_name")]
                name = " ".join(p for p in parts if p and p.lower() != "nan").strip() or None
                if "status" in row.columns:
                    s = str(r.get("status", "") or "").strip().lower()
                    status = s if s and s != "nan" else None
    except Exception:
        pass
    info = {"name": name, "status": status}
    _person_cache[pid] = info
    return info

def clear_person_cache():
    """Call after enrolling/editing a person so the camera picks up new names/status."""
    _person_cache.clear()

# ==================== CCTV / performance settings ====================
# Keep these conservative for CPU laptops. You can raise them later.
CAMERA_IDS = ["cam1", "cam2", "cam3", "cam4"]
PROCESSING_FPS = 8.0                  # RTSP processing target, not camera native FPS
DETECTION_EVERY_N_FRAMES = 6          # heavy InsightFace every N frames (KCF tracks in between)
JPEG_QUALITY = 65                     # dashboard JPEG quality
MAX_PROCESS_WIDTH = 640               # resize large RTSP frames before AI/record/broadcast
RECORDINGS_DIR = Path("recordings")
RECORDINGS_DIR.mkdir(exist_ok=True)
RECORDING_FPS = PROCESSING_FPS
RECORDING_CHUNK_SECONDS = 10 * 60
TRACK_UNKNOWN_FACES = True            # draw/track FACE box even if not watchlist match
MAX_TRACKED_FACES = 12                # cap simultaneous faces tracked per frame (CPU bound)

# ---- Watchlist alert feed (suspect / missing detections) ----
import collections
CAMERA_LOCATIONS = {
    "cam1": "Main Gate",
    "cam2": "Lobby / Reception",
    "cam3": "Parking / Perimeter",
    "cam4": "Exit Checkpoint",
}
ALERT_DEBOUNCE_SEC = 8.0              # don't re-log the same person/camera within this window
AUTO_RECORD_IDLE_SEC = 30.0          # auto-recording (triggered by a watchlist hit) stops this long after the last alert
recent_alerts = collections.deque(maxlen=80)
_alert_last = {}

# Dynamic camera roster: camera_id -> {label, location, source:{type,url?}, enabled}.
# Persisted to config.CAMERAS_FILE; seeded from CAMERA_IDS/CAMERA_LOCATIONS by load_cameras().
CAMERAS: Dict[str, Dict[str, Any]] = {}

# Bound how many feeds run heavy face detection at once so N live feeds stay smooth.
DETECT_CONCURRENCY = int(os.getenv("OSINT_DETECT_CONCURRENCY", "2"))
_detect_sem: Optional[asyncio.Semaphore] = None


def _get_detect_sem() -> asyncio.Semaphore:
    global _detect_sem
    if _detect_sem is None:
        _detect_sem = asyncio.Semaphore(DETECT_CONCURRENCY)
    return _detect_sem


def camera_location(cid: str) -> str:
    meta = CAMERAS.get(cid)
    if meta and meta.get("location"):
        return meta["location"]
    return CAMERA_LOCATIONS.get(cid, (cid or "cam1").upper())


def record_alert(camera_id: str, entry: dict, similarity: float):
    """Log a watchlist (wanted/missing) detection with where + when."""
    cid = normalize_camera_id(camera_id)
    pid = str(entry.get("id") or "")
    key = (cid, pid or entry.get("label", ""))
    now = time.time()
    if now - _alert_last.get(key, 0) < ALERT_DEBOUNCE_SEC:
        return None
    _alert_last[key] = now
    alert = {
        "person_id": pid or None,
        "label": entry.get("label", "MATCH"),
        "status": entry.get("status", "unknown"),
        "camera_id": cid,
        "location": camera_location(cid),
        "area_id": CAMERAS.get(cid, {}).get("area_id"),   # route alert to this area's officers
        "similarity": round(float(similarity), 3),
        "ts": now,
        "time_str": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    recent_alerts.appendleft(alert)
    print(f"[ALERT:{cid}] {alert['status'].upper()} {alert['label']} @ {alert['location']} "
          f"({alert['similarity']*100:.0f}%)")
    return alert


def get_recent_alerts(limit: int = 40):
    return list(recent_alerts)[:limit]


# WiFi-sensor alerts share the same dashboard feed + officer-notification path as CCTV
# hits, so a wanted phone walking past a sensor surfaces exactly like a face match.
_device_alert_last = {}


def record_device_alert(hit: dict):
    """Log a WiFi device-tracking watchlist hit (wanted/missing owner detected by a
    sensor) into the shared alert feed and push officers. `hit` is one entry from
    device_tracking.ingest()'s `alerts`. Debounced per (sensor, mac); never raises."""
    try:
        mac = str(hit.get("mac") or "")
        sid = str(hit.get("sensor_id") or "")
        key = (sid, mac)
        now = time.time()
        if now - _device_alert_last.get(key, 0) < ALERT_DEBOUNCE_SEC:
            return None
        _device_alert_last[key] = now

        status = str(hit.get("status") or "wanted")
        label = hit.get("owner_name") or "WANTED DEVICE"
        location = hit.get("location") or hit.get("sensor_label") or sid
        alert = {
            # CCTV-compatible keys so the existing dashboard feed renders it unchanged…
            "person_id": hit.get("owner_id"),
            "label": label,
            "status": status,
            "camera_id": sid,            # reuse the camera slot for the sensor id
            "location": location,
            "area_id": None,
            "similarity": None,
            "ts": now,
            "time_str": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            # …plus WiFi-specific detail the UI can specialise on `source == "wifi"`.
            "source": "wifi",
            "sensor_id": sid,
            "sensor_label": hit.get("sensor_label"),
            "mac": mac,
            "brand": hit.get("brand"),
            "model": hit.get("model"),
            "rssi": hit.get("rssi"),
            "distance_m": hit.get("distance_m"),
            "lat": hit.get("lat"),
            "lng": hit.get("lng"),
        }
        recent_alerts.appendleft(alert)
        print(f"[ALERT:wifi:{sid}] {status.upper()} {label} ({mac}) @ {location} "
              f"rssi={hit.get('rssi')} ~{hit.get('distance_m')}m")
        _broadcast_device_alert(alert)
        return alert
    except Exception as e:
        print(f"[ALERT:wifi] record failed: {e}")
        return None


def _broadcast_device_alert(alert: dict):
    """Push a station-wide officer notification for a WiFi watchlist hit. Offloaded to a
    thread when a loop is running so the ingest request stays snappy; swallows errors."""
    def _do():
        try:
            import comms
            status = (alert.get("status") or "match").upper()
            label = alert.get("label") or "Unknown device"
            comms.broadcast(
                title=f"{status} device: {label}",
                body=f"{alert.get('location')} · WiFi sensor · ~{alert.get('distance_m')}m",
                ntype="wifi_alert",
                area_id=alert.get("area_id"),
                data={
                    "source": "wifi",
                    "sensor_id": alert.get("sensor_id"),
                    "mac": alert.get("mac"),
                    "person_id": alert.get("person_id"),
                    "label": label,
                    "status": alert.get("status"),
                    "location": alert.get("location"),
                    "rssi": alert.get("rssi"),
                    "distance_m": alert.get("distance_m"),
                    "lat": alert.get("lat"),
                    "lng": alert.get("lng"),
                    "ts": alert.get("ts"),
                },
            )
        except Exception as e:
            print(f"[ALERT:wifi] notify failed: {e}")
    try:
        asyncio.create_task(asyncio.to_thread(_do))
    except RuntimeError:
        _do()  # no running loop — push inline


def _broadcast_alert(alert: dict):
    """Push a station-wide officer notification for a watchlist hit. Runs in a worker
    thread (web push does network I/O) and swallows all errors so a failed/slow push
    never stalls or breaks the surveillance pipeline."""
    try:
        import comms
        status = (alert.get("status") or "match").upper()
        label = alert.get("label") or "Unknown"
        pct = int(round(float(alert.get("similarity") or 0) * 100))
        comms.broadcast(
            title=f"{status} match: {label}",
            body=f"{alert.get('location') or alert.get('camera_id')} · {pct}% match",
            ntype="cctv_alert",
            area_id=alert.get("area_id"),   # target this camera's area (falls back to all)
            data={
                "camera_id": alert.get("camera_id"),
                "person_id": alert.get("person_id"),
                "label": label,
                "status": alert.get("status"),
                "location": alert.get("location"),
                "area_id": alert.get("area_id"),
                "similarity": alert.get("similarity"),
                "ts": alert.get("ts"),
            },
        )
    except Exception as e:
        print(f"[ALERT] notify failed: {e}")


def _dispatch_alert_actions(camera_id: str, alert: dict):
    """Fire the side-effects of a fresh (de-bounced) watchlist alert: auto-record the
    incident and notify officers. Auto-record is instant (just sets flags; the writer
    opens on the next frame). Notification is offloaded to a thread so the detection
    coroutine stays non-blocking. Both are guarded — surveillance must keep running."""
    try:
        arm_auto_recording(camera_id)
    except Exception as e:
        print(f"[ALERT] auto-record failed: {e}")
    try:
        asyncio.create_task(asyncio.to_thread(_broadcast_alert, alert))
    except RuntimeError:
        # No running loop (e.g. called from a sync context) — push inline as a fallback.
        _broadcast_alert(alert)

fallback_jpeg = None


def _new_state(camera_id: str) -> Dict[str, Any]:
    return {
        "camera_id": camera_id,
        "latest_frame": None,
        "latest_match": None,
        "latest_similarity": None,
        "frame_counter": 0,
        "frame_receive_count": 0,
        "last_frame_time": 0.0,
        "active_ws_clients": set(),

        # recording state
        "recording_enabled": False,
        "recording_auto": False,        # True when started by a watchlist alert (idle-stopped)
        "recording_auto_until": 0.0,    # auto-recording stops after this monotonic-ish deadline
        "recording_writer": None,
        "recording_path": None,
        "recording_started_at": 0.0,
        "recording_frame_size": None,

        # RTSP state
        "rtsp_url": None,
        "rtsp_running": False,
        "rtsp_task": None,
        "rtsp_last_error": None,
        "source": "idle",  # idle/browser/rtsp

        # async detection state (decoupled from the frame path for smoothness)
        "detecting": False,
        "pending_detection": None,
        "face_tracks": [],     # one entry per detected face (multi-face tracking)
        "face_count": 0,
        "match_count": 0,

        # lightweight tracking state
        "tracker": None,
        "tracked_bbox": None,  # (x, y, w, h)
        "tracked_label": None,
        "tracked_similarity": None,
        "tracked_is_match": False,
        "tracker_ok": False,
    }


camera_states: Dict[str, Dict[str, Any]] = {cid: _new_state(cid) for cid in CAMERA_IDS}

# Backward-compatible single-camera globals used by old /api/ping or /api/stream_frame code.
latest_frame = None
latest_match = None
latest_similarity = None
frame_counter = 0
frame_receive_count = 0
last_frame_time = 0.0
active_ws_clients = camera_states["cam1"]["active_ws_clients"]


def normalize_camera_id(camera_id: str) -> str:
    cid = (camera_id or "cam1").strip().lower().replace("camera", "cam").replace(" ", "")
    aliases = {"1": "cam1", "2": "cam2", "3": "cam3", "4": "cam4", "default": "cam1", "": "cam1"}
    cid = aliases.get(cid, cid)
    if cid not in camera_states:
        camera_states[cid] = _new_state(cid)
    return cid


def get_state(camera_id: str = "cam1") -> Dict[str, Any]:
    return camera_states[normalize_camera_id(camera_id)]


# ==================== Dynamic camera roster ====================
def _seed_cameras():
    for cid in CAMERA_IDS:
        CAMERAS[cid] = {
            "label": cid.upper().replace("CAM", "Camera "),
            "location": CAMERA_LOCATIONS.get(cid, cid.upper()),
            "source": {"type": "rtmp"},   # default: waits for an RTMP push or browser upload
            "area_id": None,              # which org area's officers get this camera's alerts
            "enabled": True,
        }


def load_cameras():
    """Load the camera roster from cameras.json, seeding the default cam1-4 on first run.
    Materialises per-camera state for every registered camera. Call from startup()."""
    CAMERAS.clear()
    path = Path(config.CAMERAS_FILE)
    if path.exists():
        try:
            data = json.loads(path.read_text())
            if isinstance(data, dict):
                CAMERAS.update(data)
        except Exception as e:
            print(f"⚠️  cameras.json unreadable ({e}); seeding defaults")
    if not CAMERAS:
        _seed_cameras()
        save_cameras()
    for cid in CAMERAS:
        get_state(cid)   # ensure state exists for each roster entry
    print(f"📷 Loaded {len(CAMERAS)} camera(s): {', '.join(CAMERAS)}")


def save_cameras():
    try:
        Path(config.CAMERAS_FILE).write_text(json.dumps(CAMERAS, indent=2))
    except Exception as e:
        print(f"⚠️  could not save cameras.json: {e}")


def next_camera_id() -> str:
    """Next free camN id (one past the highest numeric suffix in the roster)."""
    n = 1
    for cid in CAMERAS:
        m = re.fullmatch(r"cam(\d+)", cid)
        if m:
            n = max(n, int(m.group(1)) + 1)
    return f"cam{n}"


def list_cameras():
    """Roster enriched with live status — drives the dashboard grid."""
    try:
        import org
    except Exception:
        org = None
    out = []
    for cid, meta in CAMERAS.items():
        state = camera_states.get(cid) or {}
        area_id = meta.get("area_id")
        out.append({
            "id": cid,
            "label": meta.get("label", cid),
            "location": meta.get("location", ""),
            "source": meta.get("source", {"type": "rtmp"}),
            "area_id": area_id,
            "area_name": (org.area_name(area_id) if (org and area_id) else None),
            "frame_count": state.get("frame_receive_count", 0),
            "live_source": state.get("source", "idle"),
            "rtsp": get_rtsp_status(cid),
            "recording": get_recording_status(cid),
        })
    return out


async def add_camera(label: str, location: str, source_type: str = "rtmp",
                     url: Optional[str] = None, area_id: Optional[str] = None):
    """Register a new camera and start its source. Returns {success, id, camera}."""
    source_type = (source_type or "rtmp").strip().lower()
    if source_type not in ("rtsp", "rtmp", "browser"):
        source_type = "rtmp"
    source: Dict[str, Any] = {"type": source_type}
    if source_type == "rtsp":
        url = (url or "").strip()
        if not url:
            return {"success": False, "error": "RTSP URL is required"}
        source["url"] = url
    cid = next_camera_id()
    CAMERAS[cid] = {
        "label": (label or cid).strip() or cid,
        "location": (location or "").strip(),
        "source": source,
        "area_id": (area_id or "").strip() or None,
        "enabled": True,
    }
    get_state(cid)          # materialise state so feeds/WS work immediately
    save_cameras()
    if source_type == "rtsp":
        await start_rtsp_camera(cid, source["url"])
    return {"success": True, "id": cid, "camera": CAMERAS[cid]}


async def remove_camera(camera_id: str):
    """Stop a camera's source/recording, drop its state + roster entry, persist."""
    cid = normalize_camera_id(camera_id)
    if cid not in CAMERAS:
        return {"success": False, "error": f"Unknown camera {cid}"}
    await stop_rtsp_camera(cid)
    try:
        stop_recording(cid)
    except Exception:
        pass
    state = camera_states.get(cid)
    if state:
        for ws in list(state.get("active_ws_clients", [])):
            try:
                await ws.close()
            except Exception:
                pass
        camera_states.pop(cid, None)
    CAMERAS.pop(cid, None)
    save_cameras()
    return {"success": True, "id": cid}


def ensure_camera(cid: str, source_type: str = "rtmp", label: Optional[str] = None,
                  location: Optional[str] = None) -> bool:
    """Auto-register an unknown camera id (e.g. an RTMP push to cam7). Returns True if added."""
    if cid in CAMERAS:
        return False
    CAMERAS[cid] = {
        "label": label or cid.upper().replace("CAM", "Camera "),
        "location": location or "",
        "source": {"type": source_type},
        "area_id": None,
        "enabled": True,
    }
    get_state(cid)
    save_cameras()
    return True


def set_camera_area(camera_id: str, area_id: Optional[str]):
    """Assign (or clear) the org area whose officers receive this camera's alerts."""
    cid = normalize_camera_id(camera_id)
    if cid not in CAMERAS:
        return {"success": False, "error": f"Unknown camera {cid}"}
    CAMERAS[cid]["area_id"] = (area_id or "").strip() or None
    save_cameras()
    return {"success": True, "id": cid, "area_id": CAMERAS[cid]["area_id"]}


def create_fallback_frame():
    global fallback_jpeg
    img = np.full((360, 640, 3), 35, dtype=np.uint8)
    cv2.putText(img, "NO VIDEO SIGNAL", (175, 170), cv2.FONT_HERSHEY_SIMPLEX, 1, (230, 230, 230), 2)
    cv2.putText(img, "Waiting for camera source", (180, 210), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 180, 180), 1)
    ok, jpeg = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY])
    fallback_jpeg = jpeg.tobytes() if ok else b""


def _now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _resize_for_processing(frame):
    if frame is None:
        return None
    h, w = frame.shape[:2]
    if w <= MAX_PROCESS_WIDTH:
        return frame
    new_h = int(h * (MAX_PROCESS_WIDTH / float(w)))
    return cv2.resize(frame, (MAX_PROCESS_WIDTH, new_h), interpolation=cv2.INTER_AREA)


def _recording_dir(camera_id: str) -> Path:
    path = RECORDINGS_DIR / normalize_camera_id(camera_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe_label(text: str, limit: int = 80) -> str:
    text = str(text or "")
    return text[:limit]


def add_camera_overlay(frame, camera_id: str, state: Dict[str, Any]):
    h, w = frame.shape[:2]
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (w, 48), (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.58, frame, 0.42, 0, frame)

    title = f"{camera_id.upper()} | {state.get('source', 'idle').upper()} | NEPAL POLICE LIVE | {_now_text()}"
    cv2.putText(frame, title, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (255, 255, 255), 2, cv2.LINE_AA)

    # Live face / match counters (multi-face).
    face_count = state.get("face_count", 0)
    match_count = state.get("match_count", 0)
    if face_count:
        badge = f"FACES: {face_count}"
        if match_count:
            badge += f"  ALERTS: {match_count}"
        bcol = (0, 0, 255) if match_count else (0, 200, 255)
        cv2.putText(frame, badge, (12, h - 52), cv2.FONT_HERSHEY_SIMPLEX, 0.6, bcol, 2, cv2.LINE_AA)

    if state["recording_enabled"]:
        cv2.circle(frame, (w - 85, 24), 7, (0, 0, 255), -1)
        cv2.putText(frame, "REC", (w - 68, 31), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (255, 255, 255), 2, cv2.LINE_AA)

    if state["latest_match"]:
        msg = state["latest_match"]
        if state["latest_similarity"] is not None:
            msg = f"{msg} ({state['latest_similarity'] * 100:.1f}%)"
        cv2.rectangle(frame, (0, h - 44), (w, h), (0, 0, 130), -1)
        cv2.putText(frame, f"ALERT: {_safe_label(msg)}", (12, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.70, (255, 255, 255), 2, cv2.LINE_AA)
    return frame


def _create_tracker():
    # KCF is fast. It may be under cv2.legacy depending on OpenCV build.
    try:
        if hasattr(cv2, "legacy") and hasattr(cv2.legacy, "TrackerKCF_create"):
            return cv2.legacy.TrackerKCF_create()
        if hasattr(cv2, "TrackerKCF_create"):
            return cv2.TrackerKCF_create()
    except Exception:
        return None
    return None


def _reset_tracker(state: Dict[str, Any]):
    state["tracker"] = None
    state["tracked_bbox"] = None
    state["tracked_label"] = None
    state["tracked_similarity"] = None
    state["tracked_is_match"] = False
    state["tracker_ok"] = False
    state["face_tracks"] = []
    state["face_count"] = 0
    state["match_count"] = 0


def _init_tracker(state: Dict[str, Any], frame, bbox_xyxy, label: str, similarity: Optional[float], is_match: bool):
    x1, y1, x2, y2 = [int(v) for v in bbox_xyxy]
    h, w = frame.shape[:2]
    x1 = max(0, min(x1, w - 1)); x2 = max(0, min(x2, w - 1))
    y1 = max(0, min(y1, h - 1)); y2 = max(0, min(y2, h - 1))
    bw, bh = max(2, x2 - x1), max(2, y2 - y1)
    tracker = _create_tracker()
    if tracker is None:
        state["tracked_bbox"] = (x1, y1, bw, bh)
        state["tracked_label"] = label
        state["tracked_similarity"] = similarity
        state["tracked_is_match"] = is_match
        state["tracker_ok"] = False
        state["tracker"] = None
        return
    try:
        tracker.init(frame, (x1, y1, bw, bh))
        state["tracker"] = tracker
        state["tracked_bbox"] = (x1, y1, bw, bh)
        state["tracked_label"] = label
        state["tracked_similarity"] = similarity
        state["tracked_is_match"] = is_match
        state["tracker_ok"] = True
    except Exception:
        _reset_tracker(state)


def _draw_tracked_box(frame, state: Dict[str, Any]):
    tracker = state.get("tracker")
    if tracker is not None:
        try:
            ok, bbox = tracker.update(frame)
            if ok:
                state["tracked_bbox"] = tuple(int(v) for v in bbox)
                state["tracker_ok"] = True
            else:
                state["tracker_ok"] = False
        except Exception:
            state["tracker_ok"] = False

    bbox = state.get("tracked_bbox")
    label = state.get("tracked_label")
    if not bbox or not label:
        return

    x, y, w, h = [int(v) for v in bbox]
    color = (0, 0, 255) if state.get("tracked_is_match") else (255, 180, 0)
    cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
    center_x, center_y = x + w // 2, y + h // 2
    cv2.drawMarker(frame, (center_x, center_y), color, cv2.MARKER_CROSS, 18, 2)
    if state.get("tracked_similarity") is not None:
        text = f"{label} ({state['tracked_similarity'] * 100:.1f}%)"
    else:
        text = label
    cv2.putText(frame, _safe_label(text), (x, max(22, y - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2, cv2.LINE_AA)


def _iou_track_det(track_bbox_xywh, det_xyxy):
    """IoU between a tracker box (x,y,w,h) and a detection box (x1,y1,x2,y2)."""
    tx, ty, tw, th = track_bbox_xywh
    ax1, ay1, ax2, ay2 = tx, ty, tx + tw, ty + th
    bx1, by1, bx2, by2 = det_xyxy[0], det_xyxy[1], det_xyxy[2], det_xyxy[3]
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
    inter = iw * ih
    union = tw * th + (bx2 - bx1) * (by2 - by1) - inter
    return inter / union if union > 0 else 0.0


def _apply_detection(frame, state, faces):
    """
    Reconcile a (slightly stale) detection result with the live trackers.
    Faces that are already being tracked KEEP their smooth KCF position — we only
    refresh their identity/label. Genuinely new faces get a fresh tracker. This
    stops the box from snapping back to an old position on moving subjects.
    """
    existing = state.get("face_tracks") or []
    used = set()
    new_tracks = []
    for det in faces:
        best_iou, best_j = 0.0, -1
        for j, tr in enumerate(existing):
            if j in used:
                continue
            iou = _iou_track_det(tr.get("bbox", (0, 0, 0, 0)), det["bbox"])
            if iou > best_iou:
                best_iou, best_j = iou, j
        if best_j >= 0 and best_iou >= 0.2:
            tr = existing[best_j]
            used.add(best_j)
            tr["label"] = det["label"]          # refresh identity only
            tr["similarity"] = det["similarity"]
            tr["is_match"] = det["is_match"]
            tr["alert"] = det.get("alert", False)
            new_tracks.append(tr)               # keep its live KCF position
        else:
            new_tracks.append(_make_track(frame, det["bbox"], det["label"],
                                          det.get("similarity"), det.get("is_match"),
                                          det.get("alert", False)))
    state["face_tracks"] = new_tracks
    state["face_count"] = len(new_tracks)


def _make_track(frame, bbox_xyxy, label, similarity, is_match, alert=False):
    """Create one tracked-face entry with its own KCF tracker initialised."""
    x1, y1, x2, y2 = [int(v) for v in bbox_xyxy]
    h, w = frame.shape[:2]
    x1 = max(0, min(x1, w - 1)); x2 = max(0, min(x2, w - 1))
    y1 = max(0, min(y1, h - 1)); y2 = max(0, min(y2, h - 1))
    bw, bh = max(2, x2 - x1), max(2, y2 - y1)
    track = {"tracker": None, "bbox": (x1, y1, bw, bh), "label": label,
             "similarity": similarity, "is_match": is_match, "alert": alert, "ok": False}
    tracker = _create_tracker()
    if tracker is not None:
        try:
            tracker.init(frame, (x1, y1, bw, bh))
            track["tracker"] = tracker
            track["ok"] = True
        except Exception:
            track["tracker"] = None
    return track


def _draw_all_tracks(frame, state: Dict[str, Any]) -> int:
    """Update every per-face tracker and draw all boxes/labels. Returns count drawn."""
    tracks = state.get("face_tracks") or []
    drawn = 0
    for t in tracks:
        tr = t.get("tracker")
        if tr is not None:
            try:
                ok, bbox = tr.update(frame)
                if ok:
                    t["bbox"] = tuple(int(v) for v in bbox)
                    t["ok"] = True
                else:
                    t["ok"] = False
            except Exception:
                t["ok"] = False
        bbox = t.get("bbox")
        if not bbox:
            continue
        x, y, w, h = [int(v) for v in bbox]
        # red = wanted/missing alert, green = identified (known, not wanted), amber = unknown
        if t.get("alert"):
            color = (0, 0, 255)
        elif t.get("is_match"):
            color = (0, 200, 0)
        else:
            color = (0, 200, 255)
        cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
        label = t.get("label") or "FACE"
        if t.get("similarity") is not None:
            label = f"{label} {t['similarity'] * 100:.0f}%"
        label = _safe_label(label, 40)
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        ly = max(th + 4, y)
        cv2.rectangle(frame, (x, ly - th - 6), (x + tw + 8, ly), color, -1)
        cv2.putText(frame, label, (x + 4, ly - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (255, 255, 255), 1, cv2.LINE_AA)
        drawn += 1
    return drawn


def _match_face_to_watchlist(face):
    query_enc = face.normed_embedding
    best_sim = -1.0
    best_entry = None
    for entry in watchlist.watchlist:
        try:
            stored = entry["encoding"]
            sim = np.dot(query_enc, stored) / (np.linalg.norm(query_enc) * np.linalg.norm(stored))
            if sim > best_sim:
                best_sim = float(sim)
                best_entry = entry
        except Exception:
            continue
    if best_entry is not None and best_sim >= config.DEFAULT_THRESHOLD:
        return best_entry, best_sim
    return None, best_sim


def _open_new_recording(camera_id: str, width: int, height: int):
    state = get_state(camera_id)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = _recording_dir(camera_id) / f"{camera_id}_{timestamp}.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, RECORDING_FPS, (width, height))
    if not writer.isOpened():
        state["rtsp_last_error"] = f"Could not open recording writer for {path}"
        return
    state["recording_writer"] = writer
    state["recording_path"] = path
    state["recording_started_at"] = time.time()
    state["recording_frame_size"] = (width, height)
    print(f"[REC:{camera_id}] Started {path}")


def _close_recording(camera_id: str):
    state = get_state(camera_id)
    writer = state.get("recording_writer")
    sealed_path = state.get("recording_path")
    if writer is not None:
        try:
            writer.release()
            print(f"[REC:{camera_id}] Saved {sealed_path}")
        except Exception:
            pass
        # Seal the finished segment into the tamper-evident evidence chain.
        if sealed_path and Path(sealed_path).exists():
            try:
                block = blockchain.add_block(
                    normalize_camera_id(camera_id),
                    file_path=str(sealed_path),
                    meta={"fps": RECORDING_FPS, "source": state.get("source")},
                )
                if block:
                    print(f"[CHAIN:{camera_id}] Block #{block['index']} sealed "
                          f"{block['data_sha256'][:12]}… prev={block['prev_hash'][:8]}…")
            except Exception as e:
                print(f"[CHAIN:{camera_id}] seal error: {e}")
    state["recording_writer"] = None
    state["recording_path"] = None
    state["recording_started_at"] = 0.0
    state["recording_frame_size"] = None


def arm_auto_recording(camera_id: str):
    """Start (or extend) a watchlist-triggered recording for this camera.

    Idempotent: re-firing alerts keep pushing the idle deadline forward so the clip
    spans the whole incident, then auto-stops AUTO_RECORD_IDLE_SEC after the last hit.
    The writer itself opens lazily on the next frame in record_frame()."""
    state = get_state(camera_id)
    state["recording_enabled"] = True
    state["recording_auto"] = True
    state["recording_auto_until"] = time.time() + AUTO_RECORD_IDLE_SEC


def record_frame(camera_id: str, frame):
    state = get_state(camera_id)
    if not state["recording_enabled"]:
        return
    # Auto-recording (triggered by a watchlist hit) stops once no fresh alert has
    # extended the window. Manual recordings (recording_auto False) are never idle-stopped.
    if state["recording_auto"] and time.time() > state["recording_auto_until"]:
        stop_recording(camera_id)
        return
    h, w = frame.shape[:2]
    size = (w, h)
    rotate = (
        state["recording_writer"] is None
        or state["recording_frame_size"] != size
        or (state["recording_started_at"] and time.time() - state["recording_started_at"] >= RECORDING_CHUNK_SECONDS)
    )
    if rotate:
        _close_recording(camera_id)
        _open_new_recording(camera_id, w, h)
    writer = state.get("recording_writer")
    if writer is not None:
        writer.write(frame)


def start_recording(camera_id: str = "cam1"):
    state = get_state(camera_id)
    state["recording_enabled"] = True
    state["recording_auto"] = False   # an explicit/manual recording is never idle-stopped
    state["recording_auto_until"] = 0.0
    return get_recording_status(camera_id)


def stop_recording(camera_id: str = "cam1"):
    state = get_state(camera_id)
    state["recording_enabled"] = False
    state["recording_auto"] = False
    state["recording_auto_until"] = 0.0
    _close_recording(camera_id)
    return get_recording_status(camera_id)


def get_recording_status(camera_id: str = "cam1"):
    state = get_state(camera_id)
    return {
        "camera_id": normalize_camera_id(camera_id),
        "enabled": bool(state["recording_enabled"]),
        "active": state["recording_writer"] is not None,
        "path": str(state["recording_path"]) if state["recording_path"] else None,
        "fps": RECORDING_FPS,
        "chunk_seconds": RECORDING_CHUNK_SECONDS,
    }


def list_recordings(camera_id: Optional[str] = None, limit: int = 80):
    if camera_id:
        roots = [_recording_dir(camera_id)]
    else:
        roots = [p for p in RECORDINGS_DIR.glob("cam*") if p.is_dir()]
    files = []
    for root in roots:
        files.extend(root.glob("*.mp4"))
    files = sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    return [
        {
            "camera_id": p.parent.name,
            "filename": p.name,
            "path": str(p),
            "size_bytes": p.stat().st_size,
            "modified": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"),
        }
        for p in files
    ]


def get_camera_status(camera_id: str = "cam1"):
    cid = normalize_camera_id(camera_id)
    state = get_state(cid)
    age = time.time() - state["last_frame_time"] if state["last_frame_time"] else None
    return {
        "camera_id": cid,
        "online": age is not None and age < 3.5,
        "last_frame_age": age,
        "frames_received": state["frame_receive_count"],
        "last_match": state["latest_match"],
        "similarity": state["latest_similarity"],
        "source": state.get("source"),
        "rtsp_running": state.get("rtsp_running"),
        "rtsp_url": state.get("rtsp_url"),
        "rtsp_last_error": state.get("rtsp_last_error"),
        "tracking": bool(state.get("face_tracks")),
        "faces": state.get("face_count", 0),
        "matches": state.get("match_count", 0),
        "recording": get_recording_status(cid),
        "clients": len(state["active_ws_clients"]),
    }


def get_all_camera_status():
    return {cid: get_camera_status(cid) for cid in sorted(camera_states.keys())}


# ==================== Digital zoom / evidence snapshot ====================
ZOOM_MAX = 12.0          # how far admin can zoom in
ZOOM_OUT_WIDTH = 900     # rendered width of the returned zoom/snapshot JPEG
SNAP_QUALITY = 92        # higher quality than the live feed (this is for ID/evidence)

# ---- Admin-managed, persistent zoom level per camera (PTZ-style) ----
# The admin sets a zoom level + centre for a camera; it sticks across reloads and is
# honoured by the zoom view. Stored in zoom_state.json next to cameras.json.
ZOOM_FILE = "zoom_state.json"
ZOOM_DEFAULT = {"cx": 0.5, "cy": 0.5, "zoom": 1.0, "enhance": True}
ZOOM_STATE: Dict[str, Dict[str, Any]] = {}


def load_zoom_state():
    global ZOOM_STATE
    try:
        p = Path(ZOOM_FILE)
        if p.exists():
            ZOOM_STATE = {k: {**ZOOM_DEFAULT, **v} for k, v in json.loads(p.read_text()).items()}
            print(f"🔎 Loaded zoom levels for {len(ZOOM_STATE)} camera(s)")
    except Exception as e:
        print(f"⚠️  zoom_state.json unreadable ({e}); starting fresh")
        ZOOM_STATE = {}


def save_zoom_state():
    try:
        Path(ZOOM_FILE).write_text(json.dumps(ZOOM_STATE, indent=2))
    except Exception as e:
        print(f"⚠️  could not save zoom_state.json: {e}")


def get_zoom_state(camera_id: str) -> Dict[str, Any]:
    cid = normalize_camera_id(camera_id)
    return {**ZOOM_DEFAULT, **ZOOM_STATE.get(cid, {})}


def set_zoom_state(camera_id: str, cx=None, cy=None, zoom=None, enhance=None) -> Dict[str, Any]:
    """Set the absolute zoom level/centre for a camera (admin control). Persists."""
    cid = normalize_camera_id(camera_id)
    st = get_zoom_state(cid)
    if cx is not None:      st["cx"] = _clamp(float(cx), 0.0, 1.0)
    if cy is not None:      st["cy"] = _clamp(float(cy), 0.0, 1.0)
    if zoom is not None:    st["zoom"] = _clamp(float(zoom), 1.0, ZOOM_MAX)
    if enhance is not None: st["enhance"] = bool(enhance)
    ZOOM_STATE[cid] = st
    save_zoom_state()
    return st


def step_zoom_state(camera_id: str, dzoom=0.0, dx=0.0, dy=0.0) -> Dict[str, Any]:
    """Relative nudge for +/- and pan buttons (admin control). Persists."""
    cid = normalize_camera_id(camera_id)
    st = get_zoom_state(cid)
    return set_zoom_state(cid, cx=st["cx"] + float(dx), cy=st["cy"] + float(dy),
                          zoom=st["zoom"] + float(dzoom))


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def _enhance_crop(img):
    """Make a zoomed crop more legible for ID: local-contrast (CLAHE) + unsharp mask."""
    try:
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        l = clahe.apply(l)
        img = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)
        blur = cv2.GaussianBlur(img, (0, 0), 1.2)
        img = cv2.addWeighted(img, 1.55, blur, -0.55, 0)   # unsharp
    except Exception:
        pass
    return img


def store_full_frame(camera_id: str, frame):
    """Stash a dedicated HIGH-RES frame for zoom/snapshot (e.g. a browser source that
    streams a light 480px live feed but periodically uploads a 720p frame just for zoom).
    Preferred over the live frame while fresh."""
    if frame is None:
        return
    state = get_state(camera_id)
    state["latest_full_hi"] = frame
    state["latest_full_hi_time"] = time.time()


def get_full_frame(camera_id: str):
    """Best available full-resolution frame for zoom/snapshot. Prefers the dedicated
    high-res upload when recent, else falls back to the live frame (which is already
    full-res for RTSP/RTMP cameras)."""
    state = get_state(camera_id)
    hi = state.get("latest_full_hi")
    if hi is not None and (time.time() - state.get("latest_full_hi_time", 0)) < 6.0:
        return hi
    return state.get("latest_full")


def get_snapshot_jpeg(camera_id: str, enhance: bool = False):
    """Full clean (no overlay) high-res frame as JPEG bytes + its dimensions."""
    full = get_full_frame(camera_id)
    if full is None:
        return None, None
    img = _enhance_crop(full) if enhance else full
    ok, jpeg = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), SNAP_QUALITY])
    if not ok:
        return None, None
    h, w = full.shape[:2]
    return jpeg.tobytes(), (w, h)


def get_zoom_jpeg(camera_id: str, cx=None, cy=None, zoom=None, enhance=None):
    """
    Server-side digital zoom: crop a region centred on normalised (cx, cy) at the given
    zoom factor from the latest FULL-resolution frame, upscale, optionally enhance.
    Any argument left as None falls back to the camera's ADMIN-SET zoom level, so a
    viewer that just polls /api/zoom/{cam} sees whatever level the admin dialled in.
    Returns (jpeg_bytes, meta) — meta describes the crop region (normalised) so the UI
    can keep its overlay in sync. None when no frame is available.
    """
    st = get_zoom_state(camera_id)
    if cx is None:      cx = st["cx"]
    if cy is None:      cy = st["cy"]
    if zoom is None:    zoom = st["zoom"]
    if enhance is None: enhance = st["enhance"]
    full = get_full_frame(camera_id)
    if full is None:
        return None, None
    h, w = full.shape[:2]
    zoom = _clamp(float(zoom), 1.0, ZOOM_MAX)
    cx = _clamp(float(cx), 0.0, 1.0)
    cy = _clamp(float(cy), 0.0, 1.0)

    crop_w = max(24, int(w / zoom))
    crop_h = max(24, int(h / zoom))
    x0 = int(_clamp(cx * w - crop_w / 2, 0, max(0, w - crop_w)))
    y0 = int(_clamp(cy * h - crop_h / 2, 0, max(0, h - crop_h)))
    crop = full[y0:y0 + crop_h, x0:x0 + crop_w]

    out_w = min(ZOOM_OUT_WIDTH, max(crop_w, ZOOM_OUT_WIDTH))
    scale = out_w / max(1, crop_w)
    out_h = max(1, int(crop_h * scale))
    interp = cv2.INTER_CUBIC if scale >= 1 else cv2.INTER_AREA
    up = cv2.resize(crop, (out_w, out_h), interpolation=interp)
    if enhance:
        up = _enhance_crop(up)
    ok, jpeg = cv2.imencode(".jpg", up, [int(cv2.IMWRITE_JPEG_QUALITY), SNAP_QUALITY])
    if not ok:
        return None, None
    meta = {
        "source_w": w, "source_h": h, "zoom": round(zoom, 2),
        "crop": {"x": round(x0 / w, 4), "y": round(y0 / h, 4),
                 "w": round(crop_w / w, 4), "h": round(crop_h / h, 4)},
        "native": scale <= 1.0,   # True = we down-sampled (real optical-grade detail)
    }
    return jpeg.tobytes(), meta


def get_rtsp_status(camera_id: str = "cam1"):
    state = get_state(camera_id)
    return {
        "camera_id": normalize_camera_id(camera_id),
        "running": bool(state.get("rtsp_running")),
        "url": state.get("rtsp_url"),
        "last_error": state.get("rtsp_last_error"),
        "source": state.get("source"),
    }


async def register_ws(camera_id: str, websocket: WebSocket):
    cid = normalize_camera_id(camera_id)
    state = get_state(cid)
    await websocket.accept()
    state["active_ws_clients"].add(websocket)
    try:
        if state["latest_frame"]:
            await websocket.send_text(_payload_json(cid, state["latest_frame"]))
        while True:
            await websocket.receive_text()
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        state["active_ws_clients"].discard(websocket)


def _payload_json(camera_id: str, frame_jpeg: bytes):
    state = get_state(camera_id)
    b64 = base64.b64encode(frame_jpeg).decode("ascii")
    return json.dumps({
        "camera_id": camera_id,
        "image": b64,
        "match": state["latest_match"] or "",
        "similarity": state["latest_similarity"],
        "frame_count": state["frame_receive_count"],
        "source": state.get("source"),
        "tracking": bool(state.get("face_tracks")),
        "faces": state.get("face_count", 0),
        "matches": state.get("match_count", 0),
        "recording": get_recording_status(camera_id),
        "rtsp": get_rtsp_status(camera_id),
        "server_time": _now_text(),
    })


async def broadcast_frame(camera_id: str, frame_jpeg: bytes):
    state = get_state(camera_id)
    clients = state["active_ws_clients"]
    if not clients:
        return
    payload = _payload_json(camera_id, frame_jpeg)
    disconnected = set()
    for ws in list(clients):
        try:
            await ws.send_text(payload)
        except (WebSocketDisconnect, Exception):
            disconnected.add(ws)
    clients.difference_update(disconnected)


async def process_frame(contents: bytes, camera_id: str = "cam1"):
    """Backward-compatible browser/JPEG frame entry point."""
    if not contents:
        return {"success": False, "error": "Empty file", "camera_id": normalize_camera_id(camera_id)}
    nparr = np.frombuffer(contents, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        return {"success": False, "error": "Invalid image", "camera_id": normalize_camera_id(camera_id)}
    get_state(camera_id)["source"] = "browser"
    return await process_frame_image(camera_id, img)


async def _run_detection_async(cid: str, frame):
    """
    Heavy InsightFace detection, run OFF the frame path so capture stays smooth.
    Stores the chosen bbox/label in state['pending_detection']; the next frame in
    process_frame_image applies it to the tracker (kept single-threaded on purpose).
    """
    state = get_state(cid)
    try:
        # Bound concurrent detections so many simultaneous feeds keep streaming smoothly
        # (capture/broadcast stay unthrottled; only the heavy detect is gated).
        async with _get_detect_sem():
            faces = await asyncio.to_thread(face_engine.detect_faces, frame)
        # Detect and label EVERY face in the frame (not just one).
        detected = []
        for face in (faces or [])[:MAX_TRACKED_FACES]:
            bbox = face.bbox.astype(int).tolist()
            # 1) WATCHLIST (wanted / missing) -> red box + raises an alert.
            entry, sim = _match_face_to_watchlist(face)
            if entry is not None:
                pid = str(entry.get("id", ""))
                info = _person_label(pid)
                status = (entry.get("status") or info.get("status") or "wanted").upper()
                name = info.get("name") or pid
                detected.append({"bbox": bbox, "label": f"{name} - {status}", "person_id": pid,
                                 "similarity": sim, "is_match": True, "alert": True})
                alert = record_alert(cid, entry, sim)   # log suspect/missing detection
                if alert:                               # fresh hit (past the debounce window)
                    _dispatch_alert_actions(cid, alert) # -> auto-record + notify officers
                continue
            # 2) Any ENROLLED person (even if NOT wanted) -> identify + show details.
            pid2, sim2 = face_engine.find_best_match(face.normed_embedding, config.DEFAULT_THRESHOLD)
            if pid2 is not None:
                info = _person_label(str(pid2))
                name = info.get("name") or str(pid2)
                st = (info.get("status") or "").upper()
                label = f"{name} - {st}" if st and st != "NONE" else name
                detected.append({"bbox": bbox, "label": label, "person_id": str(pid2),
                                 "similarity": sim2, "is_match": True, "alert": False})
                continue
            # 3) Unknown face -> amber box, no identity.
            if TRACK_UNKNOWN_FACES:
                detected.append({"bbox": bbox, "label": "FACE",
                                 "similarity": None, "is_match": False, "alert": False})
        state["pending_detection"] = {"faces": detected}
    except Exception as e:
        print(f"[DETECT:{cid}] {e}")
    finally:
        state["detecting"] = False


async def process_frame_image(camera_id: str, frame):
    """Shared CCTV pipeline for browser frames and RTSP frames."""
    global latest_frame, latest_match, latest_similarity, frame_counter, frame_receive_count, last_frame_time

    cid = normalize_camera_id(camera_id)
    state = get_state(cid)
    # Retain the ORIGINAL (pre-downscale) frame for sharp digital zoom / evidence
    # snapshots. AI + broadcast still run on the 640px copy; this clean full-res copy
    # is what /api/zoom and /api/snapshot crop from. Only the latest is kept per camera.
    if frame is not None:
        state["latest_full"] = frame
        state["latest_full_time"] = time.time()
    frame = _resize_for_processing(frame)
    if frame is None:
        return {"success": False, "error": "Empty frame", "camera_id": cid}

    state["frame_receive_count"] += 1
    state["frame_counter"] += 1
    state["last_frame_time"] = time.time()

    if cid == "cam1":
        frame_receive_count = state["frame_receive_count"]
        frame_counter = state["frame_counter"]
        last_frame_time = state["last_frame_time"]

    start = time.time()
    try:
        # ---- Apply any completed background detection (main task only, no races) ----
        pending = state.get("pending_detection")
        if pending is not None:
            state["pending_detection"] = None
            faces = pending.get("faces", [])
            # Associate with live trackers: keep smooth KCF positions, refresh identity,
            # spawn trackers only for genuinely new faces (no snap-back on movement).
            _apply_detection(frame, state, faces)
            matches = [f for f in faces if f.get("is_match")]
            if matches:
                best = max(matches, key=lambda m: m.get("similarity") or 0.0)
                state["latest_match"] = best["label"]
                # cast to native float — the value is a numpy float32 from the face
                # matcher, which json.dumps can't serialize in the WS/stream payload.
                _sim = best.get("similarity")
                state["latest_similarity"] = float(_sim) if _sim is not None else None
                state["match_count"] = len(matches)
            else:
                state["latest_match"] = None
                state["latest_similarity"] = None
                state["match_count"] = 0

        # ---- Update ALL face boxes every frame (cheap) so the display stays fluid ----
        _draw_all_tracks(frame, state)

        # ---- Kick off detection in the BACKGROUND (never block the frame path) ----
        should_detect = (state["frame_counter"] % DETECTION_EVERY_N_FRAMES == 0) or not state.get("face_tracks")
        if should_detect and not state.get("detecting") and face_engine.engine_ready():
            state["detecting"] = True
            asyncio.create_task(_run_detection_async(cid, frame.copy()))

        frame = add_camera_overlay(frame, cid, state)
        record_frame(cid, frame)
        ok, jpeg = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY])
        if not ok:
            return {"success": False, "error": "JPEG encode failed", "camera_id": cid}

        state["latest_frame"] = jpeg.tobytes()
        if cid == "cam1":
            latest_frame = state["latest_frame"]
            latest_match = state["latest_match"]
            latest_similarity = state["latest_similarity"]

        await broadcast_frame(cid, state["latest_frame"])
        elapsed = (time.time() - start) * 1000
        if state["frame_receive_count"] % 40 == 0 or state["latest_match"]:
            print(f"[CAM:{cid}] frame={state['frame_receive_count']} {elapsed:.1f}ms "
                  f"detect={should_detect} faces={state.get('face_count',0)} "
                  f"matches={state.get('match_count',0)} match={state['latest_match']}")
        return {
            "success": True,
            "camera_id": cid,
            "match": state["latest_match"],
            "similarity": state["latest_similarity"],
            "faces": state.get("face_count", 0),
            "matches": state.get("match_count", 0),
            "frame": state["frame_receive_count"],
            "tracking": bool(state.get("face_tracks")),
            "recording": get_recording_status(cid),
            "rtsp": get_rtsp_status(cid),
        }
    except Exception as e:
        print(f"[EXCEPTION:{cid}] {e}")
        return {"success": False, "error": str(e), "camera_id": cid}


async def rtsp_loop(camera_id: str, rtsp_url: str):
    cid = normalize_camera_id(camera_id)
    state = get_state(cid)
    state["rtsp_running"] = True
    state["rtsp_url"] = rtsp_url
    state["source"] = "rtsp"
    state["rtsp_last_error"] = None
    print(f"[RTSP:{cid}] Starting {rtsp_url}")

    cap = None
    frame_interval = 1.0 / max(1.0, PROCESSING_FPS)
    try:
        while state["rtsp_running"]:
            if cap is None or not cap.isOpened():
                # Force TCP transport: RTSP-over-UDP drops packets under load, which is
                # the classic cause of red/green corruption ("glitch") frames. TCP trades
                # a little latency for clean, gap-free decoding.
                os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
                cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
                try:
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    cap.set(cv2.CAP_PROP_FPS, PROCESSING_FPS)
                except Exception:
                    pass
                if not cap.isOpened():
                    state["rtsp_last_error"] = "Could not open RTSP stream"
                    await asyncio.sleep(2)
                    continue

            t0 = time.time()
            ok, frame = await asyncio.to_thread(cap.read)
            if not ok or frame is None:
                state["rtsp_last_error"] = "Failed to read frame; reconnecting"
                try:
                    cap.release()
                except Exception:
                    pass
                cap = None
                await asyncio.sleep(1)
                continue

            await process_frame_image(cid, frame)
            elapsed = time.time() - t0
            if elapsed < frame_interval:
                await asyncio.sleep(frame_interval - elapsed)
    except asyncio.CancelledError:
        pass
    except Exception as e:
        state["rtsp_last_error"] = str(e)
        print(f"[RTSP:{cid}] Error: {e}")
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass
        state["rtsp_running"] = False
        state["source"] = "idle"
        _reset_tracker(state)
        print(f"[RTSP:{cid}] Stopped")


async def start_rtsp_camera(camera_id: str, rtsp_url: str):
    cid = normalize_camera_id(camera_id)
    state = get_state(cid)
    rtsp_url = (rtsp_url or "").strip()
    if not rtsp_url:
        return {"success": False, "camera_id": cid, "error": "RTSP URL is required"}
    await stop_rtsp_camera(cid)
    state["rtsp_running"] = True
    state["rtsp_url"] = rtsp_url
    state["source"] = "rtsp"
    task = asyncio.create_task(rtsp_loop(cid, rtsp_url))
    state["rtsp_task"] = task
    return {"success": True, "camera_id": cid, "rtsp": get_rtsp_status(cid)}


async def stop_rtsp_camera(camera_id: str):
    cid = normalize_camera_id(camera_id)
    state = get_state(cid)
    state["rtsp_running"] = False
    task = state.get("rtsp_task")
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except Exception:
            pass
    state["rtsp_task"] = None
    state["source"] = "idle"
    _reset_tracker(state)
    return {"success": True, "camera_id": cid, "rtsp": get_rtsp_status(cid)}
