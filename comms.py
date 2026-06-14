"""
comms.py — officer location history/trails + in-app notifications + web push.

Everything persists to JSONL/JSON under data/ so history survives restarts.
Push uses VAPID (keys self-generated on first run); it degrades to a no-op if
the browser can't subscribe (e.g. self-signed cert blocks service workers).
"""
import os
import json
import time
import base64
import threading
import collections
from pathlib import Path
from datetime import datetime

DATA_DIR = Path("data"); DATA_DIR.mkdir(exist_ok=True)
TRACKS_FILE = DATA_DIR / "officer_tracks.jsonl"
NOTIFS_FILE = DATA_DIR / "notifications.jsonl"
SUBS_FILE   = DATA_DIR / "push_subscriptions.json"
VAPID_FILE  = DATA_DIR / "vapid.json"

_lock = threading.RLock()


def _append_jsonl(path, obj):
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    except Exception as e:
        print(f"[comms] write {path}: {e}")


# ==================== Location trails (history) ====================
_tracks = collections.defaultdict(lambda: collections.deque(maxlen=5000))


def record_track(pid, lat, lng, accuracy=None, status=None):
    pid = str(pid)
    pt = {"officer_id": pid, "lat": float(lat), "lng": float(lng),
          "accuracy": accuracy, "status": status, "ts": time.time()}
    with _lock:
        _tracks[pid].append(pt)
    _append_jsonl(TRACKS_FILE, pt)
    return pt


def get_trail(pid, minutes=180, limit=1000):
    pid = str(pid); cutoff = time.time() - minutes * 60
    with _lock:
        pts = [p for p in _tracks.get(pid, ()) if p["ts"] >= cutoff]
    return pts[-limit:]


def load_tracks(max_age_hours=48):
    if not TRACKS_FILE.exists():
        return
    cutoff = time.time() - max_age_hours * 3600; n = 0
    try:
        for line in open(TRACKS_FILE, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                p = json.loads(line)
            except Exception:
                continue
            if p.get("ts", 0) >= cutoff:
                _tracks[str(p.get("officer_id"))].append(p); n += 1
    except Exception as e:
        print(f"[comms] load_tracks: {e}")
    print(f"[comms] loaded {n} recent track points")


# ==================== Notifications (in-app, persisted) ====================
_notifs = collections.deque(maxlen=5000)
_seq = [0]


def add_notification(officer_id, title, body, ntype="info", data=None, push=True):
    officer_id = str(officer_id)
    with _lock:
        _seq[0] += 1
        n = {"id": _seq[0], "officer_id": officer_id, "title": title, "body": body,
             "type": ntype, "data": data or {}, "ts": time.time(),
             "time_str": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "read": False}
        _notifs.appendleft(n)
    _append_jsonl(NOTIFS_FILE, n)
    if push:
        _push_to(officer_id, title, body, n.get("data"))
    return n


def broadcast(title, body, ntype="info", data=None, area_id=None):
    """Send the same notification (in-app + push) to officers, optionally scoped to an area.

    With area_id set, only officers assigned to that area are notified — used to route a
    CCTV watchlist hit to the officers responsible for that camera's area. If the area has
    no assigned officers (or no area_id is given), it falls back to the whole roster so an
    alert is never silently dropped. Reuses add_notification per officer so persistence +
    web push behave identically to a targeted notify. Returns the number notified. Never
    raises — a notification failure must not break the caller (e.g. the surveillance pipeline).
    """
    try:
        import org
        officer_ids = org.officers_in_area(area_id) if area_id else []
        if not officer_ids:                       # unassigned area / no area -> station-wide
            if area_id:
                print(f"[comms] broadcast: no officers in area {area_id}; falling back to all")
            officer_ids = list(org.officers().keys())
    except Exception as e:
        print(f"[comms] broadcast: could not load officers ({e})")
        officer_ids = []
    sent = 0
    for pid in officer_ids:
        try:
            add_notification(pid, title, body, ntype=ntype, data=data, push=True)
            sent += 1
        except Exception as e:
            print(f"[comms] broadcast to {pid} failed: {e}")
    return sent


def notifications_for(officer_id, since_id=0, unread_only=False, limit=50):
    oid = str(officer_id)
    with _lock:
        out = [dict(n) for n in _notifs
               if n["officer_id"] == oid and n["id"] > since_id
               and (not unread_only or not n["read"])]
    return out[:limit]


def mark_read(officer_id, ids=None):
    oid = str(officer_id); idset = set(ids) if ids else None
    with _lock:
        for n in _notifs:
            if n["officer_id"] == oid and (idset is None or n["id"] in idset):
                n["read"] = True


def unread_count(officer_id):
    oid = str(officer_id)
    with _lock:
        return sum(1 for n in _notifs if n["officer_id"] == oid and not n["read"])


def load_notifications(max_age_hours=168):
    if not NOTIFS_FILE.exists():
        return
    cutoff = time.time() - max_age_hours * 3600; rows = []; mx = 0
    try:
        for line in open(NOTIFS_FILE, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                n = json.loads(line)
            except Exception:
                continue
            if n.get("ts", 0) >= cutoff:
                rows.append(n); mx = max(mx, n.get("id", 0))
        for n in sorted(rows, key=lambda x: x.get("id", 0)):
            n["read"] = True   # history loaded as already-seen
            _notifs.appendleft(n)
        _seq[0] = mx
    except Exception as e:
        print(f"[comms] load_notifications: {e}")
    print(f"[comms] loaded {len(rows)} notifications from history")


# ==================== Web Push (VAPID) ====================
_subs = {}            # officer_id -> [subscription, ...]
_vapid_pub = None
_vapid_priv_pem = None
PUSH_EMAIL = os.getenv("OSINT_PUSH_EMAIL", "mailto:admin@nepalpolice.local")


def _b64url(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def init_push():
    """Generate/load VAPID keys + subscriptions. Returns the public key or None."""
    global _vapid_pub, _vapid_priv_pem
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        if VAPID_FILE.exists():
            d = json.loads(VAPID_FILE.read_text())
            _vapid_pub = d["public"]; _vapid_priv_pem = d["private_pem"]
        else:
            priv = ec.generate_private_key(ec.SECP256R1())
            raw = priv.public_key().public_bytes(
                serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
            _vapid_pub = _b64url(raw)
            _vapid_priv_pem = priv.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption()).decode()
            VAPID_FILE.write_text(json.dumps({"public": _vapid_pub, "private_pem": _vapid_priv_pem}))
        if SUBS_FILE.exists():
            _subs.update(json.loads(SUBS_FILE.read_text()))
        print("[comms] web push ready (VAPID key generated)")
    except Exception as e:
        print(f"[comms] push unavailable: {e}")
    return _vapid_pub


def vapid_public_key():
    return _vapid_pub


def add_subscription(officer_id, sub):
    officer_id = str(officer_id)
    with _lock:
        lst = _subs.setdefault(officer_id, [])
        if sub not in lst:
            lst.append(sub)
        try:
            SUBS_FILE.write_text(json.dumps(_subs))
        except Exception as e:
            print(f"[comms] subs save: {e}")


def _push_to(officer_id, title, body, data=None):
    if not _vapid_priv_pem:
        return
    subs = list(_subs.get(str(officer_id), []))
    if not subs:
        return
    try:
        from pywebpush import webpush
    except Exception:
        return
    payload = json.dumps({"title": title, "body": body, "data": data or {}})
    dead = []
    for sub in subs:
        try:
            webpush(subscription_info=sub, data=payload,
                    vapid_private_key=_vapid_priv_pem,
                    vapid_claims={"sub": PUSH_EMAIL})
        except Exception as e:
            msg = str(e)
            print(f"[comms] push fail: {msg[:90]}")
            if "410" in msg or "404" in msg:
                dead.append(sub)
    if dead:
        with _lock:
            _subs[str(officer_id)] = [s for s in _subs.get(str(officer_id), []) if s not in dead]
            try:
                SUBS_FILE.write_text(json.dumps(_subs))
            except Exception:
                pass
