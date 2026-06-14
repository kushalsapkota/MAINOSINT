#!/usr/bin/env python3
"""
Main entry point – imports all modules and starts the FastAPI server.
Automatic HTTPS with self-signed certificate for secure camera access.
Includes the integrated Intelligence Agent and fixed PDF Report Generator.
"""

import pickle
import json
from pathlib import Path
from typing import Optional
import os, re, threading, ollama, textwrap, io

import cv2
import numpy as np
import pandas as pd
import telegram_module
from fastapi import FastAPI, Query, UploadFile, File, Form, HTTPException, WebSocket, WebSocketDisconnect, Request, Header
import hmac, hashlib, base64
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

# SSL certificate generation
from datetime import datetime, timedelta, timezone
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.backends import default_backend
import socket

# PDF generation
from fpdf import FPDF, FPDFException
FONT_PATH = "NotoSans-Regular.ttf"

def generate_self_signed_cert():
    cert_file = Path("cert.pem")
    key_file = Path("key.pem")
    if cert_file.exists() and key_file.exists():
        return
    print("🔐 Generating self-signed SSL certificate...")
    key = rsa.generate_private_key(65537, 2048, default_backend())
    with open("key.pem", "wb") as f:
        f.write(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption()
        ))
    # Collect every name/IP this server may be reached by, so wss:// validates
    # cleanly on direct-IP access (a SAN with no IP makes browsers drop the WS).
    import ipaddress as _ipaddr
    dns_names = {"localhost", socket.gethostname()}
    ip_addrs = {"127.0.0.1", "0.0.0.0"}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            ip_addrs.add(info[4][0])
    except Exception:
        pass
    try:  # primary outbound IP (LAN/private IP on most cloud hosts)
        _s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); _s.connect(("8.8.8.8", 80))
        ip_addrs.add(_s.getsockname()[0]); _s.close()
    except Exception:
        pass
    # IMPORTANT: on a cloud box the PUBLIC IP you type in the browser isn't visible
    # from inside — add it (and/or your domain) via OSINT_CERT_HOSTS=1.2.3.4,site.com
    for h in os.getenv("OSINT_CERT_HOSTS", "").split(","):
        h = h.strip()
        if not h:
            continue
        try:
            ip_addrs.add(str(_ipaddr.ip_address(h)))
        except ValueError:
            dns_names.add(h)
    san = [x509.DNSName(d) for d in sorted(dns_names) if d]
    for ip in sorted(ip_addrs):
        try:
            san.append(x509.IPAddress(_ipaddr.ip_address(ip)))
        except ValueError:
            pass
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "NP"),
        x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "Bagmati"),
        x509.NameAttribute(NameOID.LOCALITY_NAME, "Kathmandu"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Nepal Police"),
        x509.NameAttribute(NameOID.COMMON_NAME, socket.gethostname()),
    ])
    cert = x509.CertificateBuilder().subject_name(
        subject
    ).issuer_name(
        issuer
    ).public_key(
        key.public_key()
    ).serial_number(
        x509.random_serial_number()
    ).not_valid_before(
        datetime.now(timezone.utc)
    ).not_valid_after(
        datetime.now(timezone.utc) + timedelta(days=3650)
    ).add_extension(
        x509.SubjectAlternativeName(san),
        critical=False,
    ).sign(key, hashes.SHA256(), default_backend())
    print(f"🔐 Cert SANs: {sorted(dns_names)} + IPs {sorted(ip_addrs)}")
    with open("cert.pem", "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    print("✅ SSL certificate generated (cert.pem, key.pem)")

import config
import database as db
import face_engine
import streaming
import watchlist
import blockchain
import vehicle_module
import field_ops
import org
import rtmp_server
import holmes_osint
import detectdee
import device_tracking
import phonebook
from frontend import router as frontend_router
from mobile import router as mobile_router

# ========== AI model config (Ollama) ==========
# Single capable model used everywhere (OSINT agent, leak summaries, investigation
# reports). Override with env vars without touching code.
AI_MODEL = os.getenv("OSINT_AI_MODEL", "qwen2.5:3b")
# The "instant" agent waits up to this many seconds for the model before falling
# back to canned text. Raised from the old hard-coded 2s so the stronger CPU model
# is actually used (first-token latency on CPU is several seconds).
AI_TIMEOUT = int(os.getenv("OSINT_AI_TIMEOUT", "45"))

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory="."), name="static")
app.include_router(frontend_router)
app.include_router(mobile_router)


async def _safe_json(request: Request) -> dict:
    """Parse a JSON body without ever 500-ing on malformed/empty input."""
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


# ========== Officer Authentication (mobile field app) ==========
try:
    from secrets_local import OSINT_AUTH_SECRET as _DEF_AUTH
except Exception:
    _DEF_AUTH = "change-me-in-secrets-local"
AUTH_SECRET = os.getenv("OSINT_AUTH_SECRET", _DEF_AUTH)
ROLE_PERMS = {
    "field_officer":   ["scan", "vehicle", "propose_status", "mark_spotted", "view_mine"],
    "area_supervisor": ["scan", "vehicle", "propose_status", "mark_spotted", "view_mine",
                        "approve", "direct_status", "flag_vehicle"],
    "admin":           ["scan", "vehicle", "propose_status", "mark_spotted", "view_mine",
                        "approve", "direct_status", "flag_vehicle", "admin_panel"],
}

def _role_perms(role):
    return ROLE_PERMS.get(role, ROLE_PERMS["field_officer"])

def _auth_officer(authorization):
    """Resolve an officer dict (with id+role) from a Bearer token, or None."""
    token = (authorization or "").replace("Bearer ", "").strip()
    pid = _verify_token(token)
    if not pid:
        return None
    o = org.get(pid)
    role = o.get("role", "field_officer")
    return {"id": pid, "name": o["name"], "rank": o["rank"],
            "unit": org.area_name(o.get("area_id")) or "",
            "role": role, "perms": _role_perms(role),
            "area_id": o.get("area_id"), "supervisor_id": o.get("supervisor_id")}

def _make_token(pid: str) -> str:
    msg = f"{pid}.0"
    sig = hmac.new(AUTH_SECRET.encode(), msg.encode(), hashlib.sha256).hexdigest()[:32]
    return base64.urlsafe_b64encode(f"{msg}.{sig}".encode()).decode()

def _verify_token(token: str):
    try:
        raw = base64.urlsafe_b64decode(token.encode()).decode()
        pid, ts, sig = raw.split(".")
        exp = hmac.new(AUTH_SECRET.encode(), f"{pid}.{ts}".encode(), hashlib.sha256).hexdigest()[:32]
        if hmac.compare_digest(sig, exp) and org.get(pid) is not None:
            return pid
    except Exception:
        pass
    return None

def _officer_public(pid: str) -> dict:
    o = org.get(pid)
    role = o.get("role", "field_officer")
    return {"id": pid, "name": o["name"], "rank": o["rank"],
            "unit": org.area_name(o.get("area_id")) or o.get("rank", ""),
            "area_id": o.get("area_id"), "area_name": org.area_name(o.get("area_id")),
            "supervisor_id": o.get("supervisor_id"),
            "role": role, "perms": _role_perms(role)}


# ==================== Live Officer Locations (in-memory) ====================
import time as _loctime
import comms
officer_locations = {}  # pid -> {"lat","lng","accuracy","status","ts"}

@app.post("/api/officer/location")
async def officer_report_location(request: Request):
    """An officer's phone posts its GPS here periodically (live patrol tracking)."""
    d = await _safe_json(request)
    pid = str(d.get("officer_id", "")).strip()
    if not pid or org.get(pid) is None:
        return JSONResponse(status_code=400, content={"success": False, "error": "Unknown officer_id"})
    try:
        lat = float(d.get("lat")); lng = float(d.get("lng"))
    except (TypeError, ValueError):
        return JSONResponse(status_code=400, content={"success": False, "error": "lat/lng required"})
    officer_locations[pid] = {
        "lat": lat, "lng": lng, "accuracy": d.get("accuracy"),
        "status": str(d.get("status", "on_patrol")), "ts": _loctime.time(),
    }
    comms.record_track(pid, lat, lng, d.get("accuracy"), d.get("status"))  # history/trail
    return {"success": True}

@app.get("/api/officer/track/{pid}")
async def officer_track(pid: str, minutes: int = 180):
    """Location history (trail) for one officer over the last N minutes."""
    return {"officer_id": pid, "points": comms.get_trail(pid, minutes=minutes)}

# ==================== Notifications + assignment + web push ====================
@app.post("/api/notify")
async def notify(request: Request):
    """Send an in-app (+ push) notification to one officer or every officer in an area."""
    d = await _safe_json(request)
    title = str(d.get("title", "Dispatch")).strip() or "Dispatch"
    body = str(d.get("body", "")).strip()
    ntype = str(d.get("type", "dispatch"))
    targets = []
    if d.get("officer_id"):
        targets = [str(d["officer_id"])]
    elif d.get("area_id"):
        area = str(d["area_id"])
        targets = [pid for pid, o in (org.officers() or {}).items() if o.get("area_id") == area]
    if not targets:
        return JSONResponse(status_code=400, content={"success": False, "error": "No officer_id or area_id target"})
    sent = [comms.add_notification(t, title, body, ntype, data=d.get("data"))["id"] for t in targets]
    return {"success": True, "delivered_to": targets, "ids": sent}

@app.post("/api/officer/assign")
async def officer_assign(request: Request):
    """Assign an officer to an area AND notify (+ ping) them about it."""
    d = await _safe_json(request)
    pid = str(d.get("officer_id", "")).strip()
    area_id = str(d.get("area_id", "")).strip() or None
    o = org.get(pid)
    if o is None:
        return JSONResponse(status_code=400, content={"success": False, "error": "Unknown officer"})
    o["area_id"] = area_id
    org.save()
    aname = org.area_name(area_id) or area_id or "no area"
    comms.add_notification(pid, "New area assignment",
                           f"You have been assigned to {aname}.", ntype="assignment",
                           data={"area_id": area_id, "area_name": aname})
    return {"success": True, "officer_id": pid, "area_id": area_id, "area_name": aname}

@app.get("/api/notifications")
async def get_notifications(officer_id: str, since_id: int = 0, unread: int = 0):
    return {"officer_id": officer_id,
            "notifications": comms.notifications_for(officer_id, since_id, bool(unread)),
            "unread": comms.unread_count(officer_id)}

@app.post("/api/notifications/read")
async def read_notifications(request: Request):
    d = await _safe_json(request)
    comms.mark_read(str(d.get("officer_id", "")), d.get("ids"))
    return {"success": True}

@app.get("/api/push/key")
async def push_key():
    return {"public_key": comms.vapid_public_key()}

@app.post("/api/push/subscribe")
async def push_subscribe(request: Request):
    d = await _safe_json(request)
    pid = str(d.get("officer_id", "")).strip()
    sub = d.get("subscription")
    if not pid or not sub:
        return JSONResponse(status_code=400, content={"success": False, "error": "officer_id + subscription required"})
    comms.add_subscription(pid, sub)
    return {"success": True}

# ==================== OTA app updates (admin uploads APK / ZIP) ====================
import hashlib as _hashlib
APP_RELEASE_DIR = Path("data/app_releases"); APP_RELEASE_DIR.mkdir(parents=True, exist_ok=True)
APP_MANIFEST = APP_RELEASE_DIR / "manifest.json"

def _load_app_manifest():
    if APP_MANIFEST.exists():
        try:
            return json.loads(APP_MANIFEST.read_text())
        except Exception:
            pass
    return {"releases": []}

@app.post("/api/app/upload")
async def app_upload(version: str = Form(...), notes: str = Form(""),
                     file: UploadFile = File(...), authorization: str = Header(None)):
    """Admin uploads a new .apk/.zip build; recorded in the release manifest."""
    officer = _auth_officer(authorization)
    if not officer or officer.get("role") != "admin":
        return JSONResponse(status_code=403, content={"success": False, "error": "Admin only"})
    name = os.path.basename(file.filename or "app.bin")
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ("apk", "zip"):
        return JSONResponse(status_code=400, content={"success": False, "error": "Only .apk or .zip allowed"})
    contents = await file.read()
    if not contents:
        return JSONResponse(status_code=400, content={"success": False, "error": "Empty file"})
    ver = version.strip() or datetime.now().strftime("%Y.%m.%d.%H%M")
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", f"{ver}_{name}")
    (APP_RELEASE_DIR / safe).write_bytes(contents)
    rel = {"version": ver, "filename": safe, "original": name, "ext": ext,
           "size": len(contents), "sha256": _hashlib.sha256(contents).hexdigest(),
           "notes": notes.strip(), "uploaded_by": officer["id"], "ts": _loctime.time(),
           "time_str": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
           "url": f"/api/app/download/{safe}"}
    m = _load_app_manifest()
    m["releases"].insert(0, rel)
    APP_MANIFEST.write_text(json.dumps(m, indent=2))
    return {"success": True, "release": rel}

@app.get("/api/app/latest")
async def app_latest():
    """Devices poll this to see if a newer build is available."""
    rels = _load_app_manifest().get("releases", [])
    return {"latest": rels[0] if rels else None, "count": len(rels)}

@app.get("/api/app/releases")
async def app_releases():
    return _load_app_manifest()

@app.get("/api/app/download/{filename}")
async def app_download(filename: str):
    fn = os.path.basename(filename)
    path = APP_RELEASE_DIR / fn
    if not path.exists():
        return JSONResponse(status_code=404, content={"success": False, "error": "Not found"})
    media = "application/vnd.android.package-archive" if fn.lower().endswith(".apk") else "application/zip"
    return FileResponse(str(path), media_type=media, filename=fn)

@app.get("/sw.js")
async def service_worker():
    """Push service worker. Served at root so its scope covers the whole app."""
    js = """
self.addEventListener('push', function(e) {
  var d = {}; try { d = e.data.json(); } catch (err) {}
  e.waitUntil(self.registration.showNotification(d.title || 'Nepal Police', {
    body: d.body || '', icon: '/static/np_police_logo.png',
    badge: '/static/np_police_logo.png', data: d.data || {}, vibrate: [120, 60, 120]
  }));
});
self.addEventListener('notificationclick', function(e) {
  e.notification.close();
  var url = (e.notification.data && e.notification.data.url) || '/m';
  e.waitUntil(clients.matchAll({type: 'window', includeUncontrolled: true}).then(function(wins) {
    for (var i = 0; i < wins.length; i++) { if ('focus' in wins[i]) return wins[i].focus(); }
    if (clients.openWindow) return clients.openWindow(url);
  }));
});
"""
    return Response(content=js, media_type="application/javascript")

@app.get("/api/officers/locations")
async def officers_locations():
    """Command-center feed: every officer's latest position + identity + area."""
    now = _loctime.time()
    out = []
    for pid, loc in officer_locations.items():
        o = org.get(pid) or {}
        age = now - loc["ts"]
        sup_id = o.get("supervisor_id")
        sup = org.get(sup_id) if sup_id else None
        out.append({
            "officer_id": pid, "name": o.get("name", pid), "rank": o.get("rank", ""),
            "role": o.get("role", "field_officer"),
            "area_id": o.get("area_id"), "area_name": org.area_name(o.get("area_id")),
            "supervisor_id": sup_id, "supervisor_name": (sup.get("name") if sup else None),
            "lat": loc["lat"], "lng": loc["lng"], "accuracy": loc.get("accuracy"),
            "status": loc.get("status"), "age_sec": round(age, 1), "online": age < 30,
            "last_seen": _loctime.strftime("%Y-%m-%d %H:%M:%S", _loctime.localtime(loc["ts"])),
        })
    return {"officers": out, "server_time": _loctime.strftime("%Y-%m-%d %H:%M:%S")}

@app.post("/api/auth/login")
async def auth_login(request: Request):
    data = await _safe_json(request)
    pid = str(data.get("police_id", "")).strip()
    pw = str(data.get("password", ""))
    o = org.get(pid)
    if not o or o["password"] != pw:
        return JSONResponse(status_code=401, content={"success": False, "error": "Invalid Police ID or password"})
    return {"success": True, "token": _make_token(pid), "officer": _officer_public(pid)}

@app.get("/api/auth/me")
async def auth_me(authorization: str = Header(None)):
    token = (authorization or "").replace("Bearer ", "").strip()
    pid = _verify_token(token)
    if not pid:
        return JSONResponse(status_code=401, content={"success": False})
    return {"success": True, "officer": _officer_public(pid)}


def _apply_person_status(target_id: str, new_status: str, reason: str = "") -> bool:
    """Set a person's watchlist status (wanted/missing/none) live + persist."""
    aid = str(target_id)
    new_status = (new_status or "none").lower()
    # Update the registry record's status column (best-effort).
    if db.conn:
        try:
            cols = [c[0] for c in db.conn.execute("DESCRIBE records").fetchall()]
            if "status" not in cols:
                db.conn.execute("ALTER TABLE records ADD COLUMN status VARCHAR")
            db.conn.execute("UPDATE records SET status=? WHERE CAST(id AS VARCHAR)=?", [new_status, aid])
        except Exception as e:
            print(f"[STATUS] db update error: {e}")
    streaming.clear_person_cache()   # camera re-reads name/status on next match
    # Update the live watchlist.
    watchlist.watchlist = [e for e in watchlist.watchlist if str(e.get("id")) != aid]
    if new_status in ("wanted", "missing"):
        enc = face_engine.face_encodings.get(aid)
        watchlist.watchlist.append({
            "id": aid, "label": f"{new_status.upper()}: {aid}",
            "encoding": enc, "status": new_status, "reason": reason,
        })
    try:
        watchlist.save()
    except Exception:
        pass
    return True


@app.post("/api/action/status")
async def action_status(request: Request, authorization: str = Header(None)):
    """Propose (field officer -> pending) or apply (supervisor/admin) a status change."""
    officer = _auth_officer(authorization)
    if not officer:
        return JSONResponse(status_code=401, content={"success": False, "error": "Not authenticated"})
    data = await _safe_json(request)
    target_id = str(data.get("target_id", "")).strip()
    target_name = data.get("target_name", "Unknown")
    new_status = (data.get("new_status", "wanted") or "wanted").lower()
    reason = (data.get("reason", "") or "").strip()
    if not target_id:
        return {"success": False, "error": "Missing target"}
    if not reason:
        return {"success": False, "error": "A reason is required"}

    can_direct = "direct_status" in officer["perms"]
    action = field_ops.add_action(officer, target_id, target_name, new_status, reason, auto_approved=can_direct)
    if can_direct:
        _apply_person_status(target_id, new_status, reason)
        return {"success": True, "applied": True, "action": action,
                "message": f"{new_status.upper()} applied to {target_name}."}
    return {"success": True, "applied": False, "action": action,
            "message": "Submitted for Area Supervisor approval."}


@app.get("/api/actions/pending")
async def actions_pending(authorization: str = Header(None)):
    officer = _auth_officer(authorization)
    if not officer or "approve" not in officer["perms"]:
        return JSONResponse(status_code=403, content={"success": False, "error": "Supervisor only"})
    # Admin sees everything; a supervisor sees only their own team's requests.
    sup = None if officer["role"] == "admin" else officer["id"]
    return {"success": True, "pending": field_ops.list_pending(sup)}


@app.get("/api/actions/mine")
async def actions_mine(authorization: str = Header(None)):
    officer = _auth_officer(authorization)
    if not officer:
        return JSONResponse(status_code=401, content={"success": False})
    return {"success": True, "actions": field_ops.list_mine(officer["id"])}


@app.post("/api/action/decide")
async def action_decide(request: Request, authorization: str = Header(None)):
    officer = _auth_officer(authorization)
    if not officer or "approve" not in officer["perms"]:
        return JSONResponse(status_code=403, content={"success": False, "error": "Supervisor only"})
    data = await _safe_json(request)
    action_id = data.get("action_id")
    approve = bool(data.get("approve"))
    action = field_ops.decide(action_id, approve, officer)
    if not action:
        return {"success": False, "error": "Action not found or already decided"}
    if approve:
        _apply_person_status(action["target_id"], action["new_status"], action.get("reason", ""))
    return {"success": True, "action": action}


@app.post("/api/vehicle/spotted")
async def vehicle_spotted(request: Request, authorization: str = Header(None)):
    officer = _auth_officer(authorization)
    if not officer:
        return JSONResponse(status_code=401, content={"success": False})
    d = await _safe_json(request)
    flag = field_ops.add_sighting(d.get("code", ""), d.get("lotno", ""), d.get("symbol", ""),
                                  d.get("licenceno", ""), officer, d.get("location", ""))
    if not flag:
        return {"success": False, "error": "This vehicle is not flagged as stolen/lost."}
    return {"success": True, "flag": flag, "message": "Sighting logged."}


@app.post("/api/vehicle/flag")
async def vehicle_flag(request: Request, authorization: str = Header(None)):
    officer = _auth_officer(authorization)
    if not officer or "flag_vehicle" not in officer["perms"]:
        return JSONResponse(status_code=403, content={"success": False, "error": "Supervisor only"})
    d = await _safe_json(request)
    flag = field_ops.flag_vehicle(d.get("code", ""), d.get("lotno", ""), d.get("symbol", ""),
                                  d.get("licenceno", ""), (d.get("status", "stolen") or "stolen"),
                                  d.get("reason", ""), officer)
    return {"success": True, "flag": flag}


def get_lan_ip() -> str:
    """Detect the laptop's real LAN IP (the one phones can reach)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "127.0.0.1"
    finally:
        s.close()
    return ip

@app.get("/api/server-info")
async def server_info():
    ip = get_lan_ip()
    return {"ip": ip, "port": config.PORT, "url": f"https://{ip}:{config.PORT}", "app_url": f"https://{ip}:{config.PORT}/m"}

@app.get("/api/rtmp/info")
async def rtmp_info():
    ip = get_lan_ip()
    return {
        "running": rtmp_server.running(),
        "push_base": f"rtmp://{ip}:{rtmp_server.RTMP_PORT}",
        "rtsp_base": f"rtsp://{ip}:{rtmp_server.RTSP_PORT}",
        "hls_base": f"http://{ip}:{rtmp_server.HLS_PORT}",
        "examples": [f"rtmp://{ip}:{rtmp_server.RTMP_PORT}/cam{i}" for i in (1, 2, 3, 4)],
        "active": rtmp_server.active_streams(),
    }

@app.get("/download/app.apk")
async def download_apk():
    for p in ("NepalPoliceField.apk", "android/app/build/outputs/apk/debug/app-debug.apk", "app.apk"):
        if os.path.exists(p):
            return FileResponse(p, media_type="application/vnd.android.package-archive", filename="NepalPoliceField.apk")
    return JSONResponse(status_code=404, content={"error": "APK not built yet. Build the Android project in /android."})


# ========== Admin: add data to the registry (live, no restart) ==========
@app.post("/api/admin/citizen")
async def admin_add_citizen(
    first_name: str = Form(""), middle_name: str = Form(""), last_name: str = Form(""),
    father_first_name: str = Form(""), father_middle_name: str = Form(""), father_last_name: str = Form(""),
    dob_np: str = Form(""), phone: str = Form(""), citizenship_no: str = Form(""),
    district: str = Form(""), case_number: str = Form(""), status: str = Form("none"),
    applicant_id: str = Form(""), file: Optional[UploadFile] = File(None),
):
    if not db.conn:
        return JSONResponse(status_code=503, content={"success": False, "error": "Database not ready"})

    aid = (applicant_id or "").strip()
    if not aid:
        try:
            row = db.conn.execute("SELECT MAX(TRY_CAST(id AS BIGINT)) FROM records").fetchone()
            aid = str(int((row[0] or 9000000)) + 1)
        except Exception:
            aid = "9000001"

    record = {
        "id": aid, "first_name": first_name.strip(), "middle_name": middle_name.strip(),
        "last_name": last_name.strip(), "father_first_name": father_first_name.strip(),
        "father_middle_name": father_middle_name.strip(), "father_last_name": father_last_name.strip(),
        "dob_np": dob_np.strip(), "phone": phone.strip(), "citizenship_no": citizenship_no.strip(),
        "district": district.strip(), "case_number": (case_number or "").strip() or None,
        "status": (status or "none").strip().lower(),
    }

    # 1) Persist to the JSONL registry (survives restart).
    try:
        with open(config.DATA_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception as e:
        print(f"[ADMIN] file append error: {e}")

    # 2) Insert live into the in-memory records table (searchable immediately).
    try:
        cols = [c[0] for c in db.conn.execute("DESCRIBE records").fetchall()]
        for extra in ("case_number", "status"):
            if extra not in cols:
                try:
                    db.conn.execute(f"ALTER TABLE records ADD COLUMN {extra} VARCHAR")
                    cols.append(extra)
                except Exception:
                    pass
        insert_cols = [c for c in cols if c in record]
        placeholders = ",".join("?" for _ in insert_cols)
        vals = [record.get(c) for c in insert_cols]
        db.conn.execute(f"INSERT INTO records ({','.join(insert_cols)}) VALUES ({placeholders})", vals)
        db.total_records = db.conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
    except Exception as e:
        print(f"[ADMIN] live insert error: {e}")

    # 3) Photo -> save + compute face encoding (live face recognition) + optional watchlist.
    face_enrolled = False
    face_error = None
    if file is not None:
        contents = await file.read()
        if contents:
            img = face_engine.decode_image(contents)
            try:
                config.IMAGE_FOLDER.mkdir(exist_ok=True)
                if img is not None:
                    cv2.imwrite(str(config.IMAGE_FOLDER / f"{aid}.jpg"), img)   # valid, upright JPEG
                else:
                    (config.IMAGE_FOLDER / f"{aid}.jpg").write_bytes(contents)
            except Exception as e:
                print(f"[ADMIN] photo save error: {e}")
            enc = face_engine.embed_image(img) if img is not None else None
            if enc is not None:
                face_engine.face_encodings[aid] = enc
                try:
                    face_engine.save_face_encodings()
                except Exception:
                    pass
                face_enrolled = True
                if record["status"] in ("wanted", "missing"):
                    watchlist.watchlist = [e for e in watchlist.watchlist if str(e.get("id")) != aid]
                    watchlist.watchlist.append({
                        "id": aid, "label": f"{record['status'].upper()}: {aid}",
                        "encoding": enc, "status": record["status"],
                    })
                    try:
                        watchlist.save()
                    except Exception:
                        pass
            elif img is None:
                face_error = "Could not read the image. Use a JPG/PNG or HEIC photo."
            else:
                face_error = "No face detected — use a clear, front-facing, upright photo with the face well-lit and filling the frame."

    full_name = " ".join(filter(None, [record["first_name"], record["middle_name"], record["last_name"]])) or "Unknown"
    return {
        "success": True, "id": aid, "name": full_name,
        "face_enrolled": face_enrolled, "face_error": face_error,
        "watchlisted": record["status"] in ("wanted", "missing") and face_enrolled,
        "total_records": db.total_records,
    }


def _rewrite_registry(target_id, new_fields):
    """Replace the JSONL line for target_id (merge fields), keeping order; append if absent."""
    path = config.DATA_FILE
    if not os.path.exists(path):
        return
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
        out, replaced = [], False
        for ln in lines:
            if not ln.strip():
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                out.append(ln); continue
            if str(obj.get("id")) == str(target_id):
                obj.update(new_fields)
                out.append(json.dumps(obj, ensure_ascii=False)); replaced = True
            else:
                out.append(ln)
        if not replaced:
            out.append(json.dumps(dict(new_fields, id=str(target_id)), ensure_ascii=False))
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
    except Exception as e:
        print(f"[ADMIN] registry rewrite error: {e}")


@app.get("/api/admin/get")
async def admin_get(id: str):
    if not db.conn:
        return {"found": False}
    try:
        df = db.conn.execute("SELECT * FROM records WHERE CAST(id AS VARCHAR)=? LIMIT 1", [str(id)]).fetchdf()
        if df.empty:
            return {"found": False}
        rec = df.to_dict("records")[0]
        rec = {k: (None if pd.isna(v) else str(v)) for k, v in rec.items()}
        return {"found": True, "record": rec, "has_photo": _intel_has_photo(str(id))}
    except Exception as e:
        return {"found": False, "error": str(e)}


@app.get("/api/admin/search")
async def admin_search(q: str = Query(..., min_length=1), limit: int = Query(15, ge=1, le=50)):
    return {"results": _intel_citizens(q, limit)}


@app.post("/api/admin/edit")
async def admin_edit(
    applicant_id: str = Form(...),
    first_name: str = Form(""), middle_name: str = Form(""), last_name: str = Form(""),
    father_first_name: str = Form(""), father_middle_name: str = Form(""), father_last_name: str = Form(""),
    dob_np: str = Form(""), phone: str = Form(""), citizenship_no: str = Form(""),
    district: str = Form(""), case_number: str = Form(""), status: str = Form("none"),
    file: Optional[UploadFile] = File(None),
):
    aid = (applicant_id or "").strip()
    if not aid or not db.conn:
        return JSONResponse(status_code=400, content={"success": False, "error": "Missing ID / DB"})

    updates = {
        "first_name": first_name.strip(), "middle_name": middle_name.strip(), "last_name": last_name.strip(),
        "father_first_name": father_first_name.strip(), "father_middle_name": father_middle_name.strip(),
        "father_last_name": father_last_name.strip(), "dob_np": dob_np.strip(), "phone": phone.strip(),
        "citizenship_no": citizenship_no.strip(), "district": district.strip(),
        "case_number": (case_number or "").strip() or None, "status": (status or "none").strip().lower(),
    }
    cols = [c[0] for c in db.conn.execute("DESCRIBE records").fetchall()]
    for extra in ("case_number", "status"):
        if extra not in cols:
            try:
                db.conn.execute(f"ALTER TABLE records ADD COLUMN {extra} VARCHAR"); cols.append(extra)
            except Exception:
                pass
    setcols = [c for c in updates if c in cols]
    try:
        db.conn.execute(
            f"UPDATE records SET {', '.join(c + '=?' for c in setcols)} WHERE CAST(id AS VARCHAR)=?",
            [updates[c] for c in setcols] + [aid],
        )
    except Exception as e:
        print(f"[ADMIN] update error: {e}")
    _rewrite_registry(aid, updates)

    face_enrolled, face_error = False, None
    if file is not None:
        contents = await file.read()
        if contents:
            img = face_engine.decode_image(contents)
            try:
                config.IMAGE_FOLDER.mkdir(exist_ok=True)
                if img is not None:
                    cv2.imwrite(str(config.IMAGE_FOLDER / f"{aid}.jpg"), img)
                else:
                    (config.IMAGE_FOLDER / f"{aid}.jpg").write_bytes(contents)
            except Exception:
                pass
            enc = face_engine.embed_image(img) if img is not None else None
            if enc is not None:
                face_engine.face_encodings[aid] = enc
                try:
                    face_engine.save_face_encodings()
                except Exception:
                    pass
                face_enrolled = True
            elif img is None:
                face_error = "Could not read the image. Use a JPG/PNG or HEIC photo."
            else:
                face_error = "No face detected — use a clear, front-facing, upright photo."

    # Sync watchlist membership with the (possibly changed) status.
    st = updates["status"]
    watchlist.watchlist = [e for e in watchlist.watchlist if str(e.get("id")) != aid]
    if st in ("wanted", "missing") and aid in face_engine.face_encodings:
        watchlist.watchlist.append({"id": aid, "label": f"{st.upper()}: {aid}",
                                    "encoding": face_engine.face_encodings[aid], "status": st})
    try:
        watchlist.save()
    except Exception:
        pass

    name = " ".join(filter(None, [updates["first_name"], updates["middle_name"], updates["last_name"]])) or "Unknown"
    return {"success": True, "id": aid, "name": name, "face_enrolled": face_enrolled, "face_error": face_error,
            "photo_updated": file is not None and face_enrolled}


# ---- Organisation management (areas / supervisors / field officers) ----
@app.get("/api/org/tree")
async def org_tree():
    return {"success": True, "tree": org.tree()}

@app.get("/api/org/options")
async def org_options():
    return {
        "areas": [{"id": a["id"], "name": a["name"]} for a in org.areas().values()],
        "supervisors": [{"id": pid, "name": o["name"], "area_id": o.get("area_id"),
                         "area_name": org.area_name(o.get("area_id"))}
                        for pid, o in org.supervisors().items()],
    }

@app.post("/api/org/area")
async def org_add_area(request: Request):
    data = await _safe_json(request)
    name = (data.get("name", "") or "").strip()
    if not name:
        return {"success": False, "error": "Area name required"}
    return {"success": True, "area": org.add_area(name)}

@app.post("/api/org/officer")
async def org_add_officer(request: Request):
    data = await _safe_json(request)
    res = org.add_officer(
        pid=data.get("police_id", ""), password=data.get("password", ""),
        name=data.get("name", ""), rank=data.get("rank", ""),
        role=data.get("role", "field_officer"),
        area_id=data.get("area_id") or None, supervisor_id=data.get("supervisor_id") or None,
    )
    if not res.get("ok"):
        return {"success": False, "error": res.get("error")}
    return {"success": True, "id": res["id"]}

@app.post("/api/org/delete")
async def org_delete(request: Request):
    data = await _safe_json(request)
    if data.get("officer_id"):
        org.delete_officer(str(data["officer_id"]))
    elif data.get("area_id"):
        org.delete_area(str(data["area_id"]))
    return {"success": True}


@app.get("/api/admin/recent")
async def admin_recent(limit: int = Query(20, ge=1, le=100)):
    """Most recently added citizens (highest IDs)."""
    if not db.conn:
        return {"results": []}
    try:
        df = db.conn.execute(
            "SELECT id, first_name, middle_name, last_name, phone, district FROM records "
            "ORDER BY TRY_CAST(id AS BIGINT) DESC NULLS LAST LIMIT ?", [limit]
        ).fetchdf()
        rows = df.to_dict("records")
        for r in rows:
            for k, v in list(r.items()):
                if pd.isna(v):
                    r[k] = None
        return {"results": rows}
    except Exception as e:
        return {"results": [], "error": str(e)}


# ==================== Face engine: runtime switch (admin) ====================
def _face_engine_status():
    st = face_engine.status()
    st["watchlist_count"] = len(watchlist.watchlist)
    return st


@app.get("/api/admin/face-engine")
async def admin_face_engine_get():
    """Current face engine/model + the options the admin can switch to."""
    return _face_engine_status()


@app.post("/api/admin/face-engine")
async def admin_face_engine_set(engine: str = Form(...), model: str = Form("ArcFace")):
    """Switch the active face engine/model at runtime, then reload that engine's
    watchlist (embeddings are engine-specific). DeepFace's first switch lazily
    loads TensorFlow + YOLO weights and can take a while."""
    try:
        st = face_engine.set_engine(engine, model)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"Failed to switch engine: {e}")
    watchlist.reload()
    st["watchlist_count"] = len(watchlist.watchlist)
    st["success"] = st.get("error") is None
    return st


_rebuild_state = {"running": False, "done": 0, "total": 0, "error": None}


def _rebuild_encodings_worker():
    try:
        face_engine.compute_face_encodings()
        _rebuild_state["error"] = None
    except Exception as e:
        _rebuild_state["error"] = str(e)
    finally:
        _rebuild_state["running"] = False


@app.post("/api/admin/face-engine/rebuild")
async def admin_face_engine_rebuild():
    """Rebuild the ACTIVE engine's encodings from the enrolled photos in
    IMAGE_FOLDER. Needed the first time you switch to a new engine (its pkl is
    empty). Runs in a background thread; poll GET /api/admin/face-engine for count."""
    if _rebuild_state["running"]:
        return {"success": False, "message": "Rebuild already in progress."}
    if not face_engine.engine_ready():
        raise HTTPException(400, "Active face engine is not ready (weights missing?).")
    _rebuild_state.update({"running": True, "error": None})
    threading.Thread(target=_rebuild_encodings_worker, daemon=True).start()
    return {"success": True, "message": "Rebuilding encodings in the background…",
            "engine": face_engine.ACTIVE_ENGINE, "model": face_engine.ACTIVE_MODEL}


# ========== Intelligence Agent Setup ==========
HARD_RESPONSES = {
    "hey": "Hey! How can I help you today?",
    "hello": "Hello! I'm here to assist you.",
    "hi": "Hi there! What can I do for you?",
    "who are you": "I am a large language model created by cmdnepal, a proud AI bot for OSINT and for cyber works.",
    "what are you": "I am a large language model created by cmdnepal, a proud AI bot for OSINT and for cyber works.",
}

LAST_LEAK = {"domain": "", "records": []}

def looks_like_domain(t): return bool(re.search(r'\b[\w.-]+\.(np|com|org|net|gov|edu)\b', t, re.I))
def looks_like_phone(t): return bool(re.search(r'\b\d{7,10}\b', t))
def looks_like_username(t): return bool(re.search(r'@\w+', t))

def agent_search_tables(q: str):
    results = {}
    if any(w in q.lower() for w in ["name","phone","born","age","citizen"]) or looks_like_phone(q) or not any([looks_like_domain(q), looks_like_username(q)]):
        try:
            df = db.conn.execute("""
                SELECT first_name, middle_name, last_name, phone, id AS applicant_id, dob_np AS date_of_birth
                FROM citizens
                WHERE LOWER(TRIM(REGEXP_REPLACE(first_name||' '||middle_name||' '||last_name, '\\s+', ' ', 'g'))) LIKE ?
                   OR CAST(phone AS VARCHAR) LIKE ? OR CAST(id AS VARCHAR) LIKE ? LIMIT 10
            """, (f"%{q.lower().strip()}%", f"%{q}%", f"%{q}%")).fetchdf()
            if not df.empty: results["citizens"] = df.to_dict(orient='records')
        except: pass

    if looks_like_domain(q) or any(w in q.lower() for w in ["leak","password","credential","breach"]):
        try:
            domain_match = re.search(r'[\w.-]+\.(np|com|org|net|gov|edu)', q)
            domain = domain_match.group(0) if domain_match else q
            df = db.conn.execute("""
                SELECT domain, user, password FROM leaks
                WHERE LOWER(domain) LIKE ? OR LOWER(user) LIKE ? OR LOWER(password) LIKE ? LIMIT 10
            """, (f"%{domain}%", f"%{q}%", f"%{q}%")).fetchdf()
            if not df.empty:
                results["leaks"] = df.to_dict(orient='records')
                LAST_LEAK["domain"] = domain
                LAST_LEAK["records"] = results["leaks"]
        except: pass

    if looks_like_username(q) or any(w in q.lower() for w in ["telegram","username","tg"]):
        try:
            username_match = re.search(r'@\w+', q)
            search_term = username_match.group(0) if username_match else q
            df = db.conn.execute("""
                SELECT username, phone, user_id FROM telegram
                WHERE LOWER(username) LIKE ? OR CAST(phone AS VARCHAR) LIKE ? OR CAST(user_id AS VARCHAR) LIKE ? LIMIT 10
            """, (f"%{search_term}%", f"%{q}%", f"%{q}%")).fetchdf()
            if not df.empty: results["telegram"] = df.to_dict(orient='records')
        except: pass
    return results

def call_ai_with_timeout(prompt, max_tokens=30):
    result = [None]
    def _run():
        try:
            resp = ollama.generate(model=AI_MODEL, prompt=prompt,
                                   options={"temperature": 0.0, "num_predict": max_tokens})
            result[0] = resp['response'].strip()
        except: pass
    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(timeout=AI_TIMEOUT)
    return result[0]

def agent_fast_summary(question, records):
    """Instant deterministic leak impact line — NO model."""
    if not records: return ""
    n = len(records)
    domain = LAST_LEAK.get("domain") or "the queried target"
    return (f"{n} exposed account(s) found for {domain}. "
            f"Risk: credential stuffing / account takeover via reused passwords. "
            f"Action: force password resets and enable 2FA on affected accounts.")

def _person_full_name(r):
    return " ".join(str(r.get(k, "")).strip() for k in ("first_name", "middle_name", "last_name")
                    if str(r.get(k, "")).strip() and str(r.get(k, "")).strip().lower() not in ("none", "nan", "null")) or "Unknown"

def agent_person_dossier(question, citizens):
    """Instant, data-driven subject dossier for a matched citizen — NO model.
    Returns a structured dict the frontend renders as a police dossier card,
    plus a plain-text version. Pure SQL, so search never blocks."""
    if not citizens:
        return None
    c = citizens[0] or {}
    cid = str(c.get("applicant_id") or c.get("id") or "").strip()

    # Pull the complete registry row for a richer report (best-effort).
    rec = dict(c)
    if cid and db.conn:
        try:
            df = db.conn.execute(
                "SELECT * FROM citizens WHERE CAST(id AS VARCHAR)=? LIMIT 1", [cid]
            ).fetchdf()
            if not df.empty:
                rec = {k: (None if pd.isna(v) else v) for k, v in df.iloc[0].to_dict().items()}
        except Exception:
            pass

    def g(*keys):
        for k in keys:
            v = rec.get(k)
            if v not in (None, "") and str(v).strip().lower() not in ("nan", "none", "null"):
                return str(v).strip()
        return None

    name = " ".join(filter(None, [g("first_name"), g("middle_name"), g("last_name")])) or "Unknown"
    father = " ".join(filter(None, [g("father_first_name"), g("father_middle_name"), g("father_last_name")]))
    dob_ad = g("dob_ad")
    if dob_ad:
        dob_ad = dob_ad.split(" ")[0]   # drop any time component

    fields = []
    for label, val in (
        ("Citizenship No", g("citizenship_no")),
        ("Phone", g("phone")),
        ("DOB (B.S.)", g("dob_np", "date_of_birth")),
        ("DOB (A.D.)", dob_ad),
        ("Gender", g("gender")),
        ("District", g("district")),
        ("Father's Name", father or None),
    ):
        if val:
            fields.append({"label": label, "value": val})

    # Watchlist status (WANTED / MISSING).
    wl = None
    try:
        for e in watchlist.watchlist:
            if str(e.get("id")) == str(cid):
                wl = (e.get("status") or "").lower() or None
                break
    except Exception:
        pass

    # Mr.Holmes phone intelligence (carrier / region / line-type) — offline, instant.
    phone = g("phone")
    phone_intel = None
    if phone:
        try:
            pi = holmes_osint.phone_intel(phone)
            if pi.get("ok"):
                phone_intel = pi
        except Exception:
            phone_intel = None

    # Quick breach cross-check by phone (instant SQL).
    breach = {"checked": False, "exposed": False, "count": 0}
    if phone and db.conn:
        try:
            n = db.conn.execute(
                "SELECT COUNT(*) FROM leaks WHERE CAST(user AS VARCHAR) LIKE ? OR CAST(password AS VARCHAR) LIKE ?",
                [f"%{phone}%", f"%{phone}%"],
            ).fetchone()[0]
            breach = {"checked": True, "exposed": bool(n), "count": int(n)}
        except Exception:
            pass

    text_lines = [f"Subject: {name}", f"National ID: {cid or 'N/A'}"]
    text_lines += [f"{f['label']}: {f['value']}" for f in fields]
    if breach["checked"]:
        text_lines.append(f"Breach exposure: {breach['count']} leak record(s)." if breach["exposed"]
                          else "Breach check: clear.")

    return {
        "name": name,
        "id": cid,
        "photo_id": cid,
        "fields": fields,
        "watchlist": wl,
        "breach": breach,
        "phone_intel": phone_intel,
        "match_count": len(citizens),
        "text": "\n".join(text_lines),
    }

def agent_ask_ai(prompt, context="", use_context=False):
    clean = prompt.strip().lower().rstrip('?!.')
    for trigger, response in HARD_RESPONSES.items():
        if clean == trigger or clean.startswith(trigger):
            return response
    full_context = ""
    if use_context and context:
        full_context = f"Context from previous leak search:\nDomain: {LAST_LEAK['domain']}\nSample records: {context}\n\n"
    sys = "You are an AI assistant by cmdnepal for OSINT and cyber work. Answer professionally and concisely."
    full_prompt = f"{sys}\n\n{full_context}User: {prompt}\nAssistant:"
    answer = call_ai_with_timeout(full_prompt)
    if answer: return answer
    if use_context:
        return "Credentials were likely stolen via phishing or reused passwords. Reset all affected passwords and enable 2FA."
    return "I'm unable to answer that right now. Please try rephrasing."

# ========== AI REPORT GENERATOR (CASE-SPECIFIC) ==========
def _extract_subject_fields(citizen_data: list) -> dict:
    """Extract subject fields safely from a citizen list. Returns printable fields."""
    if not citizen_data:
        return {
            "full_name": "Unknown Subject",
            "father_name": "N/A",
            "dob": "N/A",
            "phone": "N/A",
            "citizen_id": "N/A",
            "citizenship_no": "N/A",
        }

    c = citizen_data[0] or {}

    def clean(value, default="N/A"):
        if value is None:
            return default
        value = str(value).strip()
        if not value or value.lower() in {"none", "nan", "null"}:
            return default
        return value

    full_name = " ".join(
        clean(c.get(k), "") for k in ("first_name", "middle_name", "last_name")
    ).strip() or "Unknown Subject"
    father_name = " ".join(
        clean(c.get(k), "") for k in ("father_first_name", "father_middle_name", "father_last_name")
    ).strip() or "N/A"

    return {
        "full_name": full_name,
        "father_name": father_name,
        "dob": clean(c.get("date_of_birth", c.get("dob_np", "N/A"))),
        "phone": clean(c.get("phone", "N/A")),
        "citizen_id": clean(c.get("applicant_id", c.get("id", "N/A"))),
        "citizenship_no": clean(c.get("citizenship_no", "N/A")),
    }


def _normalize_case_type(case_type: str) -> str:
    """Map frontend labels/aliases to stable backend case keys."""
    value = (case_type or "general").strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {
        "financial": "fraud",
        "financial_crime": "fraud",
        "finance": "fraud",
        "bank_fraud": "fraud",
        "cyber": "cybercrime",
        "cyber_crime": "cybercrime",
        "missing_person": "missing",
        "human_trafficking": "trafficking",
        "traffic": "trafficking",
        "": "general",
    }
    value = aliases.get(value, value)
    allowed = {"general", "fraud", "homicide", "missing", "cybercrime", "trafficking", "other"}
    return value if value in allowed else "general"


def generate_case_analysis(citizen_data: list, case_type: str, query: str) -> str:
    """
    Generate a case-specific analysis string.
    The deterministic template is the source of truth so every case type stays distinct.
    TinyLlama is allowed to rewrite the same facts only when its output passes validation.
    """
    case_type = _normalize_case_type(case_type)
    fields = _extract_subject_fields(citizen_data)
    full_name = fields["full_name"]
    phone = fields["phone"]
    citizen_id = fields["citizen_id"]
    citizenship_no = fields["citizenship_no"]

    case_templates = {
        "fraud": {
            "keywords": ("financial", "bank", "wallet", "transaction", "account"),
            "findings": (
                f"Subject '{full_name}' (ID: {citizen_id}) was analyzed for suspected fraud indicators. "
                f"Registry identity data and the case query '{query or 'N/A'}' should be correlated with banking, wallet, and transaction records."
            ),
            "actions": (
                f"- Request preservation of banking and wallet logs linked to National ID {citizen_id} and phone {phone}.\n"
                f"- Trace transaction counterparties, withdrawal points, device fingerprints, and account login history.\n"
                f"- Coordinate with financial institutions to freeze suspicious accounts only after lawful authorization."
            ),
        },
        "cybercrime": {
            "keywords": ("ip", "server", "device", "forensic", "digital"),
            "findings": (
                f"Subject '{full_name}' (ID: {citizen_id}) was verified in the registry for a cybercrime inquiry. "
                f"The case query '{query or 'N/A'}' should be correlated with IP logs, device identifiers, online accounts, and server access records."
            ),
            "actions": (
                f"- Cross-reference phone {phone} with ISP subscriber records, IP assignments, login timestamps, and service-provider logs.\n"
                f"- Preserve suspected devices, accounts, cloud sessions, and server records using digital forensic procedures.\n"
                f"- Build a timeline of access logs, recovery emails, usernames, and network indicators before field action."
            ),
        },
        "homicide": {
            "keywords": ("crime scene", "cell tower", "witness", "field", "location"),
            "findings": (
                f"Subject '{full_name}' records were verified for a homicide investigation. "
                f"Registry identity data should be compared against scene proximity, witness statements, and communication-location records."
            ),
            "actions": (
                f"- Request cell tower dumps and call-detail records for phone {phone} around relevant locations and time windows.\n"
                f"- Coordinate field verification, witness interviews, travel history checks, and scene-linked evidence review.\n"
                f"- Preserve registry, communications, and location evidence under chain-of-custody procedures."
            ),
        },
        "missing": {
            "keywords": ("missing", "transit", "family", "border", "location"),
            "findings": (
                f"Subject '{full_name}' registry data matches an active missing-person inquiry. "
                f"The case query '{query or 'N/A'}' should be checked against recent contact, transit, border, and family-network information."
            ),
            "actions": (
                f"- Initiate lawful location checks for phone {phone} and review recent call/message activity.\n"
                f"- Share verified identity details with transit hubs, border points, hospitals, shelters, and local units.\n"
                f"- Interview family and last-known contacts, then build a last-seen timeline."
            ),
        },
        "trafficking": {
            "keywords": ("travel", "border", "hotel", "transit", "trafficking"),
            "findings": (
                f"Subject '{full_name}' registry data was reviewed for a trafficking-related inquiry. "
                f"Citizenship No. {citizenship_no} and phone {phone} should be correlated with travel corridors, border movements, and accommodation records."
            ),
            "actions": (
                f"- Verify Citizenship No. {citizenship_no} with border, transit, and travel-booking records.\n"
                f"- Review hotel, transport, and companion-travel data for coercion or organized movement indicators.\n"
                f"- Coordinate with anti-trafficking units and victim-protection services before any intervention."
            ),
        },
        "general": {
            "keywords": ("identity", "registry", "background", "contact", "verification"),
            "findings": (
                f"Subject '{full_name}' (ID: {citizen_id}) was verified in the registry. "
                f"The case query '{query or 'N/A'}' should be treated as a general intelligence lead requiring corroboration."
            ),
            "actions": (
                f"- Verify physical identity documents and current contact information for phone {phone}.\n"
                f"- Cross-reference registry information with available background, travel, and communication records.\n"
                f"- Forward confirmed leads to the responsible district unit for follow-up."
            ),
        },
        "other": {
            "keywords": ("custom", "other", "case", "lead", "verification"),
            "findings": (
                f"Subject '{full_name}' (ID: {citizen_id}) was verified for an Other/custom investigation category. "
                f"The case query '{query or 'N/A'}' does not match a fixed case template and requires analyst-led classification."
            ),
            "actions": (
                f"- Record the custom case reason and assign the matter to the correct specialized unit after review.\n"
                f"- Verify identity, contact channel {phone}, registry records, and any supporting OSINT artifacts.\n"
                f"- Convert this inquiry to Fraud, Cybercrime, Homicide, Missing, Trafficking, or General if evidence supports reclassification."
            ),
        },
    }

    ctx = case_templates.get(case_type, case_templates["general"])
    fallback = (
        f"INVESTIGATION FINDINGS:\n{ctx['findings']}\n\n"
        f"RECOMMENDED ACTIONS:\n{ctx['actions']}"
    )

    prompt = (
        "You are a Nepal Police intelligence analyst writing an official PDF summary.\n"
        f"The user selected this dropdown case type: {case_type.upper()}.\n"
        "Your analysis MUST match this selected case type. Do not output a General report unless the selected type is GENERAL.\n"
        "Use only the verified facts below. Do not invent evidence, names, locations, drug/toxicology details, or admissions.\n"
        "Return exactly two sections with these exact headers and no extra title.\n\n"
        f"SELECTED CASE TYPE: {case_type.upper()}\n"
        f"SUBJECT NAME: {full_name}\n"
        f"PHONE: {phone}\n"
        f"NATIONAL ID: {citizen_id}\n"
        f"CITIZENSHIP NO: {citizenship_no}\n"
        f"SEARCH QUERY: {query or 'N/A'}\n\n"
        "INVESTIGATION FINDINGS must be specific to the selected case type.\n"
        "RECOMMENDED ACTIONS must be specific to the selected case type.\n\n"
        f"VERIFIED CASE-SPECIFIC FINDINGS TO USE:\n{ctx['findings']}\n\n"
        f"VERIFIED CASE-SPECIFIC ACTIONS TO USE:\n{ctx['actions']}\n\n"
        "Required output format:\n"
        "INVESTIGATION FINDINGS:\n"
        "<case-specific findings>\n\n"
        "RECOMMENDED ACTIONS:\n"
        "<case-specific action bullets>\n"
    )

    try:
        raw = ollama.generate(
            model=AI_MODEL,
            prompt=prompt,
            options={"temperature": 0.0, "top_p": 0.8, "seed": 42, "num_predict": 260},
        ).get("response", "").strip()

        banned = [
            "toxicology", "thc", "blood", "urine", "marijuana", "reddit",
            "swat", "drug test", "[system:", "<<<", ">>>", "as an ai",
        ]
        for word in banned:
            raw = re.sub(re.escape(word), "", raw, flags=re.IGNORECASE)
        raw = normalize_analysis(raw)

        upper = raw.upper()
        has_headers = "INVESTIGATION FINDINGS:" in upper and "RECOMMENDED ACTIONS:" in upper
        has_case_signal = any(k in raw.lower() for k in ctx["keywords"])
        if has_headers and has_case_signal and len(raw) >= 120:
            return raw
    except Exception:
        pass

    return fallback

# ========== PDF REPORT BUILDER ==========
def _write_body_line(pdf, text: str, effective_w: float, line_h: float = 5.0):
    """
    Write a single body line using FPDF's own multi_cell word-wrap.
    Never slices words manually — multi_cell handles all wrapping.
    """
    if not text:
        return
    pdf.set_x(10)
    pdf.multi_cell(effective_w, line_h, text, align="L")


def normalize_analysis(text: str) -> str:
    """
    Light cleanup of AI output — only strip lines that are clearly
    prompt echoes, never strip content lines.
    """
    if not text:
        return ""

    # Exact prompt-echo prefixes to drop (must match from start of stripped line)
    PROMPT_ECHO_PREFIXES = (
        "you are a nepal police",
        "write a brief",
        "use exactly these two section",
        "subject name:",
        "case type:",
        "selected case type:",
        "selected case",
        "subject data (verified",
        "subject:",
        "subject name:",
        "phone:",
        "national id:",
        "citizenship no:",
        "search query:",
        "verified case-specific",
    )

    clean_lines = []
    for line in text.split("\n"):
        stripped = line.strip().lower()
        if any(stripped.startswith(p) for p in PROMPT_ECHO_PREFIXES):
            continue
        clean_lines.append(line)

    text = "\n".join(clean_lines)

    # Ensure headers are on their own line with a blank line before them
    for label in ["INVESTIGATION FINDINGS:", "RECOMMENDED ACTIONS:"]:
        text = re.sub(rf"(?<!\n)\n?({re.escape(label)})", r"\n\n\1", text, flags=re.IGNORECASE)

    return text.strip()


def build_report_pdf(query, leaks, telegram, citizens, sherlock, analysis, case_type="general"):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    if os.path.exists(FONT_PATH):
        pdf.add_font("NotoSans", "", FONT_PATH, uni=True)
        title_font = "NotoSans"
        body_font  = "NotoSans"
    else:
        title_font = "Helvetica"
        body_font  = "Helvetica"

    def safe_text(text):
        if not text: return ""
        text = str(text)
        if body_font == "Helvetica":
            text = (text
                    .replace("\u2013", "-")
                    .replace("\u2014", "--")
                    .replace("\u2019", "'"))
        return text

    case_labels = {
        "fraud":       "FRAUD INVESTIGATION REPORT",
        "homicide":    "HOMICIDE INVESTIGATION REPORT",
        "missing":     "MISSING PERSON INVESTIGATION REPORT",
        "cybercrime":  "CYBERCRIME INVESTIGATION REPORT",
        "trafficking": "HUMAN TRAFFICKING INVESTIGATION REPORT",
        "general":     "GENERAL INQUIRY REPORT",
        "other":       "OTHER INVESTIGATION REPORT",
    }
    case_type = _normalize_case_type(case_type)
    case_title  = case_labels.get(case_type, "GENERAL INQUIRY REPORT")
    effective_w = pdf.w - pdf.l_margin - pdf.r_margin

    # ===== SUBJECT PHOTO =====
    if citizens:
        citizen      = citizens[0]
        applicant_id = citizen.get("applicant_id", citizen.get("id", ""))
        if applicant_id:
            for ext in [".jpg", ".jpeg", ".png"]:
                img_path = config.IMAGE_FOLDER / f"{applicant_id}{ext}"
                if img_path.exists():
                    try:
                        pdf.image(str(img_path), x=160, y=15, w=35, h=42)
                    except Exception:
                        pass
                    break

    # ===== HEADER =====
    pdf.set_font(title_font, size=14)
    pdf.set_x(10)
    pdf.cell(140, 10, safe_text(f"NEPAL POLICE - {case_title}"),
             align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(body_font, size=9)
    pdf.set_x(10)
    pdf.cell(140, 5,
             safe_text(f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC"),
             align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(10)
    pdf.cell(140, 5, safe_text(f"Case Reference: {query}"),
             align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)

    # ===== 1. SUBJECT PARTICULARS =====
    # Extract fields here so they are available for the safety-net block below too
    fields = _extract_subject_fields(citizens)
    full_name      = fields["full_name"]
    father_name    = fields["father_name"]
    dob            = fields["dob"]
    phone          = fields["phone"]
    citizen_id     = fields["citizen_id"]
    citizenship_no = fields["citizenship_no"]

    if citizens:
        pdf.set_font(title_font, size=12)
        pdf.set_x(10)
        pdf.cell(0, 8, "1. SUBJECT PARTICULARS (National Citizen Registry)",
                 new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(body_font, size=10)
        details = [
            ("Full Name:",          full_name),
            ("Father's Name:",       father_name),
            ("Date of Birth (BS):",  dob),
            ("Phone Number:",        phone),
            ("National ID:",         citizen_id),
            ("Citizenship No:",      citizenship_no),
        ]
        for label, value in details:
            pdf.set_x(10)
            pdf.cell(45, 6, safe_text(label),  new_x="RIGHT", new_y="LAST")
            pdf.cell(0,  6, safe_text(value),  new_x="LMARGIN", new_y="NEXT")
        pdf.ln(6)

    # ===== 2. INVESTIGATION ANALYSIS =====
    pdf.set_font(title_font, size=12)
    pdf.set_x(10)
    pdf.cell(0, 8, "2. INVESTIGATION ANALYSIS", new_x="LMARGIN", new_y="NEXT")

    cleaned_analysis = normalize_analysis(analysis)

    if cleaned_analysis and len(cleaned_analysis.strip()) >= 40:
        pdf.set_font(body_font, size=10)
        for line in cleaned_analysis.split("\n"):
            line = safe_text(line.strip())
            if not line:
                pdf.ln(2)
                continue
            is_header = (
                "INVESTIGATION FINDINGS" in line.upper() or
                "RECOMMENDED ACTIONS"    in line.upper()
            )
            if is_header:
                pdf.set_font(title_font, size=11)
                pdf.ln(2)
                pdf.set_x(10)
                pdf.multi_cell(effective_w, 6, line, align="L")
                pdf.set_font(body_font, size=10)
            else:
                _write_body_line(pdf, line, effective_w, 5)
    else:
        # Safety-net: deterministic output — uses fields already defined above
        pdf.set_font(title_font, size=11)
        pdf.set_x(10)
        pdf.cell(0, 6, "INVESTIGATION FINDINGS:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(body_font, size=10)
        _write_body_line(pdf,
            f"Subject '{full_name}' was positively identified within system tracking modules. "
            f"Identity metrics demonstrate registration mappings to active contact channels.",
            effective_w, 5)
        pdf.ln(2)
        pdf.set_font(title_font, size=11)
        pdf.set_x(10)
        pdf.cell(0, 6, "RECOMMENDED ACTIONS:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(body_font, size=10)
        _write_body_line(pdf,
            f"- Verify physical registration documentation profiles during scheduled operations.",
            effective_w, 5)
        _write_body_line(pdf,
            f"- Trace secondary communications records for {case_type} profile matches.",
            effective_w, 5)

    pdf.ln(4)

    # ===== 3. LEAKED CREDENTIALS =====
    if leaks:
        pdf.set_font(title_font, size=12)
        pdf.set_x(10)
        pdf.cell(0, 8, "3. LEAKED CREDENTIALS", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(body_font, size=9)
        for row in leaks:
            line = (f"Domain: {row.get('domain','N/A')}  |  "
                    f"User: {row.get('user','N/A')}  |  "
                    f"Password: {row.get('password','N/A')}")
            _write_body_line(pdf, safe_text(line), effective_w, 5)
        pdf.ln(4)

    # ===== 4. TELEGRAM OSINT =====
    if telegram:
        pdf.set_font(title_font, size=12)
        pdf.set_x(10)
        pdf.cell(0, 8, "4. TELEGRAM OSINT", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(body_font, size=9)
        for row in telegram:
            # Handle both dict rows and list/tuple rows gracefully
            if isinstance(row, dict):
                line = (f"Username: {row.get('username','N/A')}  |  "
                        f"Phone: {row.get('phone','N/A')}  |  "
                        f"UserID: {row.get('user_id','N/A')}")
            else:
                line = "  |  ".join(str(v) for v in row)
            _write_body_line(pdf, safe_text(line), effective_w, 5)
        pdf.ln(4)

    # ===== 5. SOCIAL MEDIA PRESENCE =====
    if sherlock:
        pdf.set_font(title_font, size=12)
        pdf.set_x(10)
        pdf.cell(0, 8, "5. SOCIAL MEDIA PRESENCE", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(body_font, size=9)
        for item in sherlock:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                site, url = item[0], item[1]
            elif isinstance(item, dict):
                site = item.get("site", "")
                url  = item.get("url", "")
            else:
                site, url = str(item), ""
            _write_body_line(pdf, safe_text(f"{site}: {url}"), effective_w, 5)
        pdf.ln(4)

    # ===== FOOTER =====
    pdf.ln(8)
    pdf.set_font(body_font, size=8)
    pdf.set_x(10)
    pdf.cell(0, 5,
             safe_text("CONFIDENTIAL – Nepal Police OSINT Platform – For Official Use Only"),
             align="C")

    out = pdf.output(dest="S")
    if isinstance(out, str):
        return out.encode("latin-1")
    return bytes(out)


# ========== Original Endpoints ==========
@app.get("/image/{applicant_id}")
async def get_image(applicant_id: str):
    for ext in ['.jpg', '.jpeg', '.png']:
        img_path = config.IMAGE_FOLDER / f"{applicant_id}{ext}"
        if img_path.exists():
            return FileResponse(img_path)
    return JSONResponse(status_code=404, content={"error": "No photo"})

@app.get("/api/search")
async def multi_search(
    first_name: Optional[str] = Query(None),
    middle_name: Optional[str] = Query(None),
    last_name: Optional[str] = Query(None),
    father_first_name: Optional[str] = Query(None),
    father_middle_name: Optional[str] = Query(None),
    father_last_name: Optional[str] = Query(None),
    dob: Optional[str] = Query(None),
    phone: Optional[str] = Query(None),
    applicant_id: Optional[str] = Query(None),
    limit: int = Query(500, le=5000)
):
    if not db.conn:
        return {"error": "Database not ready"}
    conditions = []
    params = []
    def add_cond(logical_name, value):
        if value and value.strip():
            actual_col = db.COLUMN_MAP.get(logical_name)
            if actual_col:
                conditions.append(f"LOWER({db.quote_column(actual_col)}) LIKE LOWER(?)")
                params.append(f"%{value.strip()}%")
    add_cond('first_name', first_name)
    add_cond('middle_name', middle_name)
    add_cond('last_name', last_name)
    add_cond('father_first_name', father_first_name)
    add_cond('father_middle_name', father_middle_name)
    add_cond('father_last_name', father_last_name)
    add_cond('date_of_birth', dob)
    add_cond('phone', phone)
    add_cond('applicant_id', applicant_id)
    if not conditions:
        return {"success": False, "error": "No search criteria"}
    where_clause = " AND ".join(conditions)
    sql = f"SELECT * FROM records WHERE {where_clause} LIMIT ?"
    params.append(limit)
    df = db.conn.execute(sql, params).fetchdf()
    total = db.conn.execute(f"SELECT COUNT(*) FROM records WHERE {where_clause}", params[:-1]).fetchone()[0]
    results = df.to_dict(orient='records')
    for row in results:
        for k, v in row.items():
            if pd.isna(v):
                row[k] = None
    return {"success": True, "total": total, "results": results}

@app.get("/api/stats")
async def stats():
    return {"total_records": db.total_records if db.conn else 0}

@app.post("/api/search/face")
async def search_by_face(
    file: UploadFile = File(...),
    threshold: float = Query(config.DEFAULT_THRESHOLD, ge=0.1, le=0.9)
):
    contents = await file.read()
    query_enc = face_engine.get_face_embedding(contents)
    if query_enc is None:
        return {"success": False, "error": "No face detected"}
    best_id, similarity = face_engine.find_best_match(query_enc, threshold)
    if best_id is None:
        return {"success": False, "error": f"No match (best similarity {similarity:.2f} < {threshold})"}
    id_col = db.COLUMN_MAP.get('applicant_id', 'id')
    df = db.conn.execute(f"SELECT * FROM records WHERE CAST({db.quote_column(id_col)} AS VARCHAR) = ?", [best_id]).fetchdf()
    if df.empty:
        return {"success": False, "error": "ID found in encodings but not in database"}
    record = df.iloc[0].to_dict()
    for k, v in record.items():
        if pd.isna(v):
            record[k] = None

    # Watchlist status (WANTED / MISSING) for field alerts.
    wl_status = None
    try:
        for e in watchlist.watchlist:
            if str(e.get("id")) == str(best_id):
                wl_status = e.get("status")
                break
    except Exception:
        pass

    def _g(*keys):
        for k in keys:
            v = record.get(k)
            if v not in (None, "") and str(v).lower() not in ("nan", "none", "null"):
                return str(v)
        return None

    person = {
        "id": best_id,
        "name": " ".join(filter(None, [_g("first_name"), _g("middle_name"), _g("last_name")])) or "Unknown",
        "father_name": " ".join(filter(None, [_g("father_first_name"), _g("father_middle_name"), _g("father_last_name")])) or None,
        "phone": _g("phone"),
        "dob": _g("dob_np", "date_of_birth"),
        "citizenship_no": _g("citizenship_no"),
        "district": _g("district"),
    }
    return {
        "success": True,
        "similarity": float(similarity),
        "applicant_id": best_id,
        "person": person,
        "record": record,
        "watchlist_status": wl_status,
        "threshold_used": threshold
    }

@app.post("/api/upload_frame")
async def upload_frame_legacy(file: UploadFile = File(...)):
    contents = await file.read()
    return await streaming.process_frame(contents, "cam1")

@app.post("/api/upload_frame/{camera_id}")
async def upload_frame(camera_id: str, file: UploadFile = File(...)):
    contents = await file.read()
    return await streaming.process_frame(contents, camera_id)

@app.get("/api/stream_frame")
async def stream_frame_legacy():
    state = streaming.get_state("cam1") if hasattr(streaming, "get_state") else None
    frame = state.get("latest_frame") if state else streaming.latest_frame
    frame = frame if frame is not None else streaming.fallback_jpeg
    match_label = state.get("latest_match") if state else (streaming.latest_match or "")
    headers = {
        "X-Frame-Count": str(state.get("frame_receive_count", 0) if state else streaming.frame_receive_count),
        "X-Match": match_label or "",
    }
    return Response(content=frame, media_type="image/jpeg", headers=headers)

@app.get("/api/stream_frame/{camera_id}")
async def stream_frame(camera_id: str):
    state = streaming.get_state(camera_id)
    frame = state.get("latest_frame") or streaming.fallback_jpeg
    headers = {
        "X-Frame-Count": str(state.get("frame_receive_count", 0)),
        "X-Match": state.get("latest_match") or "",
    }
    return Response(content=frame, media_type="image/jpeg", headers=headers)

@app.post("/api/upload_full/{camera_id}")
async def upload_full_frame(camera_id: str, file: UploadFile = File(...)):
    """High-res frame for sharp zoom/snapshot, separate from the light live feed.
    A browser source streams 480px for the live tiles + AI, but posts a 720p frame here
    ~once/sec so admin zoom has real detail. No AI/broadcast — just stores the frame."""
    try:
        data = await file.read()
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return {"success": False, "error": "decode failed"}
        streaming.store_full_frame(camera_id, img)
        h, w = img.shape[:2]
        return {"success": True, "size": f"{w}x{h}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.get("/api/zoom/{camera_id}")
async def camera_zoom(camera_id: str,
                      cx: Optional[float] = Query(None, ge=0.0, le=1.0),
                      cy: Optional[float] = Query(None, ge=0.0, le=1.0),
                      zoom: Optional[float] = Query(None, ge=1.0, le=12.0),
                      enhance: Optional[int] = Query(None)):
    """Server-side digital zoom from the camera's full-res frame (sharp, for ID/CRM).
    With no query params it renders the camera's ADMIN-SET zoom level; pass cx/cy/zoom
    to preview a different region without changing the saved level. Crop region is
    echoed in the X-Zoom-Meta header so the UI can sync its overlay."""
    jpeg, meta = streaming.get_zoom_jpeg(
        camera_id, cx, cy, zoom, None if enhance is None else bool(enhance))
    if jpeg is None:
        return Response(content=streaming.fallback_jpeg, media_type="image/jpeg",
                        headers={"X-Zoom-Available": "0"})
    return Response(content=jpeg, media_type="image/jpeg",
                    headers={"X-Zoom-Available": "1", "X-Zoom-Meta": json.dumps(meta),
                             "Cache-Control": "no-store"})


def _require_admin(authorization):
    """Return the officer if they may manage camera controls, else None."""
    officer = _auth_officer(authorization)
    if officer and "admin_panel" in officer.get("perms", []):
        return officer
    return None


@app.get("/api/camera/{camera_id}/zoom")
async def camera_zoom_get(camera_id: str):
    """Current saved zoom level/centre for a camera (anyone may read)."""
    return {"camera_id": streaming.normalize_camera_id(camera_id),
            "zoom_state": streaming.get_zoom_state(camera_id), "max_zoom": streaming.ZOOM_MAX}


@app.post("/api/camera/{camera_id}/zoom")
async def camera_zoom_set(camera_id: str, request: Request, authorization: str = Header(None)):
    """ADMIN: set the absolute zoom level/centre for a camera. Body: {cx?,cy?,zoom?,enhance?}.
    Persists and is honoured by the live zoom view for every operator."""
    if not _require_admin(authorization):
        return JSONResponse(status_code=403, content={"success": False, "error": "admin only"})
    d = await _safe_json(request)
    st = streaming.set_zoom_state(camera_id, cx=d.get("cx"), cy=d.get("cy"),
                                  zoom=d.get("zoom"), enhance=d.get("enhance"))
    return {"success": True, "camera_id": streaming.normalize_camera_id(camera_id), "zoom_state": st}


@app.post("/api/camera/{camera_id}/zoom/step")
async def camera_zoom_step(camera_id: str, request: Request, authorization: str = Header(None)):
    """ADMIN: relative zoom/pan for +/- and arrow controls. Body: {dzoom?,dx?,dy?}."""
    if not _require_admin(authorization):
        return JSONResponse(status_code=403, content={"success": False, "error": "admin only"})
    d = await _safe_json(request)
    st = streaming.step_zoom_state(camera_id, dzoom=d.get("dzoom", 0.0),
                                   dx=d.get("dx", 0.0), dy=d.get("dy", 0.0))
    return {"success": True, "camera_id": streaming.normalize_camera_id(camera_id), "zoom_state": st}


@app.get("/api/snapshot/{camera_id}")
async def camera_snapshot(camera_id: str, enhance: int = Query(0)):
    """Latest full-resolution clean (no overlay) frame — for evidence capture / zoom UI."""
    jpeg, dims = streaming.get_snapshot_jpeg(camera_id, bool(enhance))
    if jpeg is None:
        return Response(content=streaming.fallback_jpeg, media_type="image/jpeg",
                        headers={"X-Snapshot-Available": "0"})
    return Response(content=jpeg, media_type="image/jpeg",
                    headers={"X-Snapshot-Available": "1",
                             "X-Source-Size": f"{dims[0]}x{dims[1]}",
                             "Cache-Control": "no-store"})


@app.websocket("/ws/stream")
async def websocket_stream_legacy(websocket: WebSocket):
    await streaming.register_ws("cam1", websocket)

@app.websocket("/ws/stream/{camera_id}")
async def websocket_stream(camera_id: str, websocket: WebSocket):
    await streaming.register_ws(camera_id, websocket)

import ptt

@app.websocket("/ws/ptt")
async def websocket_ptt(websocket: WebSocket, officer_id: str = Query(...), monitor: int = 0):
    """Push-to-talk walkie-talkie net (grouped by area; supervisor + field officers).

    monitor=1 -> control-room dispatch: hears every net and can key up to any channel.
    """
    await websocket.accept()
    if monitor:
        mid = "mon:" + officer_id
        await ptt.connect_monitor(websocket, mid)
        try:
            while True:
                data = await websocket.receive()
                if data.get("type") == "websocket.disconnect":
                    break
                if data.get("bytes") is not None:
                    await ptt.monitor_audio(mid, data["bytes"])
                elif data.get("text") is not None:
                    try:
                        msg = json.loads(data["text"])
                    except Exception:
                        continue
                    await ptt.monitor_handle(mid, msg)
        except WebSocketDisconnect:
            pass
        except Exception:
            pass
        finally:
            await ptt.disconnect_monitor(mid)
        return
    cid, conn_id = await ptt.connect(websocket, officer_id)
    if not cid:
        await websocket.close()
        return
    try:
        while True:
            data = await websocket.receive()
            if data.get("type") == "websocket.disconnect":
                break
            if data.get("bytes") is not None:
                # Live PCM audio frame — relay to the rest of the net immediately.
                await ptt.relay_audio(cid, officer_id, data["bytes"])
            elif data.get("text") is not None:
                try:
                    msg = json.loads(data["text"])
                except Exception:
                    continue
                await ptt.handle(cid, officer_id, msg)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await ptt.disconnect(cid, conn_id)

@app.get("/api/ptt/info")
async def ptt_info(officer_id: str):
    """Channel + live roster for an officer (UI bootstrap before the WS opens)."""
    cid, cname = ptt.channel_for(officer_id)
    if not cid:
        return JSONResponse(status_code=400, content={"success": False, "error": "Unknown officer"})
    return {"channel": cid, "channel_name": cname, "roster": ptt._roster(cid),
            "floor": ptt._current_floor(cid)}

@app.get("/api/ping")
async def ping():
    return {
        "status": "ok",
        "cameras": streaming.get_all_camera_status(),
        "frames_received": streaming.get_state("cam1").get("frame_receive_count", 0),
        "latest_frame_exists": streaming.get_state("cam1").get("latest_frame") is not None,
    }

@app.get("/api/cameras/status")
async def cameras_status():
    return streaming.get_all_camera_status()



# ========== Relationship Graph Endpoint ==========
def _graph_safe(value, default=""):
    """Convert DB values to safe strings for graph details."""
    try:
        if value is None or pd.isna(value):
            return default
    except Exception:
        if value is None:
            return default
    text = str(value).strip()
    if not text or text.lower() in {"none", "nan", "null"}:
        return default
    return text


def _graph_node_key(prefix: str, value: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", _graph_safe(value, "unknown"))[:120]
    return f"{prefix}_{safe}"


def _graph_add_node(nodes: dict, node_type: str, value: str, label: str = None, details: dict = None):
    nid = _graph_node_key(node_type, value)
    if nid not in nodes:
        nodes[nid] = {
            "id": nid,
            "label": label or _graph_safe(value, nid),
            "type": node_type,
            "details": details or {},
        }
    else:
        if details:
            nodes[nid].setdefault("details", {}).update({k: v for k, v in details.items() if v not in [None, "", "N/A"]})
    return nid


def _graph_add_edge(edges: list, seen_edges: set, source: str, target: str, label: str):
    if not source or not target or source == target:
        return
    eid = f"{source}->{target}:{label}"
    if eid not in seen_edges:
        seen_edges.add(eid)
        edges.append({"id": eid, "source": source, "target": target, "label": label})


def _graph_table_exists(table_name: str) -> bool:
    if not db.conn:
        return False
    try:
        row = db.conn.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE lower(table_name)=lower(?)",
            (table_name,),
        ).fetchone()
        if row and row[0] > 0:
            return True
    except Exception:
        pass
    try:
        db.conn.execute(f"SELECT * FROM {table_name} LIMIT 1")
        return True
    except Exception:
        return False


def _graph_quote(col: str) -> str:
    return db.quote_column(col) if hasattr(db, "quote_column") else f'"{col}"'


def _graph_row_get(row: dict, *keys, default=""):
    for key in keys:
        if not key:
            continue
        if key in row:
            value = _graph_safe(row.get(key), "")
            if value:
                return value
    # loose/case-insensitive fallback
    lower_map = {str(k).lower(): k for k in row.keys()}
    for key in keys:
        lk = str(key).lower()
        if lk in lower_map:
            value = _graph_safe(row.get(lower_map[lk]), "")
            if value:
                return value
    return default


def _graph_full_name(row: dict) -> str:
    first = _graph_row_get(row, db.COLUMN_MAP.get("first_name"), "first_name", "firstname", default="")
    middle = _graph_row_get(row, db.COLUMN_MAP.get("middle_name"), "middle_name", "middlename", default="")
    last = _graph_row_get(row, db.COLUMN_MAP.get("last_name"), "last_name", "lastname", "surname", default="")
    name = " ".join([x for x in [first, middle, last] if x]).strip()
    return name or _graph_row_get(row, "name", "full_name", default="Unknown Subject")


def _graph_father_name(row: dict) -> str:
    first = _graph_row_get(row, db.COLUMN_MAP.get("father_first_name"), "father_first_name", default="")
    middle = _graph_row_get(row, db.COLUMN_MAP.get("father_middle_name"), "father_middle_name", default="")
    last = _graph_row_get(row, db.COLUMN_MAP.get("father_last_name"), "father_last_name", default="")
    return " ".join([x for x in [first, middle, last] if x]).strip()


def _graph_search_records(q: str, limit: int = 10):
    """Search the already-loaded records table without changing existing search logic."""
    if not db.conn or not _graph_table_exists("records"):
        return []
    try:
        actual_cols = [r[0] for r in db.conn.execute("DESCRIBE records").fetchall()]
    except Exception:
        actual_cols = list(getattr(db, "COLUMN_MAP", {}).values())

    searchable = []
    for logical in [
        "applicant_id", "phone", "first_name", "middle_name", "last_name",
        "father_first_name", "father_middle_name", "father_last_name", "date_of_birth",
    ]:
        col = db.COLUMN_MAP.get(logical)
        if col and col in actual_cols and col not in searchable:
            searchable.append(col)

    # Extra useful fields if present in the source dataset.
    for extra in ["citizenship_no", "citizenship", "district_code", "email", "username", "name"]:
        if extra in actual_cols and extra not in searchable:
            searchable.append(extra)

    if not searchable:
        return []

    where = " OR ".join([f"LOWER(CAST({_graph_quote(c)} AS VARCHAR)) LIKE LOWER(?)" for c in searchable])
    params = [f"%{q}%"] * len(searchable)
    try:
        df = db.conn.execute(f"SELECT * FROM records WHERE {where} LIMIT ?", params + [limit]).fetchdf()
        if df.empty:
            return []
        records = df.to_dict(orient="records")
        for row in records:
            for k, v in list(row.items()):
                try:
                    if pd.isna(v):
                        row[k] = None
                except Exception:
                    pass
        return records
    except Exception as e:
        print(f"[GRAPH] records search error: {e}")
        return []


def _graph_search_leaks(term: str, limit: int = 15):
    if not term or not db.conn or not _graph_table_exists("leaks"):
        return []
    try:
        df = db.conn.execute("""
            SELECT domain, user, password FROM leaks
            WHERE LOWER(CAST(domain AS VARCHAR)) LIKE LOWER(?)
               OR LOWER(CAST(user AS VARCHAR)) LIKE LOWER(?)
               OR CAST(password AS VARCHAR) LIKE ?
            LIMIT ?
        """, (f"%{term}%", f"%{term}%", f"%{term}%", limit)).fetchdf()
        return [] if df.empty else df.to_dict(orient="records")
    except Exception as e:
        print(f"[GRAPH] leak search error: {e}")
        return []


def _graph_search_telegram(term: str):
    if not term:
        return []
    results = []
    seen = set()
    search_types = ["phone", "user_id"] if re.fullmatch(r"\d+", term) else ["username", "phone", "user_id"]
    for stype in search_types:
        try:
            for row in telegram_module.search_cache(term, stype).get("results", []):
                key = (str(row.get("username", "")), str(row.get("phone", "")), str(row.get("user_id", "")))
                if key not in seen:
                    seen.add(key)
                    results.append(row)
        except Exception as e:
            print(f"[GRAPH] telegram search error ({stype}): {e}")
    return results[:20]


@app.get("/api/relationship-graph")
async def relationship_graph(q: str = Query(..., min_length=1), limit: int = Query(10, ge=1, le=50)):
    """
    Build a relationship graph around a phone, ID, name, username, domain, or leak term.
    This is additive only: it does not alter search, AI chat, report, CCTV, or Telegram logic.
    """
    q = (q or "").strip()
    nodes = {}
    edges = []
    seen_edges = set()
    search_terms = []

    def add_term(value):
        value = _graph_safe(value, "")
        if value and value not in search_terms and len(search_terms) < 30:
            search_terms.append(value)

    root = _graph_add_node(nodes, "query", q, f"Search: {q}", {"query": q})
    add_term(q)

    # Citizen / registry records from the existing records table.
    records = _graph_search_records(q, limit=limit)
    for row in records:
        full_name = _graph_full_name(row)
        applicant_id = _graph_row_get(row, db.COLUMN_MAP.get("applicant_id"), "id", "applicant_id", default="")
        phone = _graph_row_get(row, db.COLUMN_MAP.get("phone"), "phone", "mobile", "phone_number", default="")
        dob = _graph_row_get(row, db.COLUMN_MAP.get("date_of_birth"), "dob_np", "dob_ad", "date_of_birth", "dob", default="")
        citizenship_no = _graph_row_get(row, "citizenship_no", "citizenship", default="")
        district_code = _graph_row_get(row, "district_code", "district", default="")
        father_name = _graph_father_name(row)

        person_value = applicant_id or full_name or phone
        person_id = _graph_add_node(nodes, "person", person_value, full_name, {
            "source": "Citizen Registry / records",
            "national_id": applicant_id or "N/A",
            "phone": phone or "N/A",
            "date_of_birth": dob or "N/A",
            "citizenship_no": citizenship_no or "N/A",
            "district_code": district_code or "N/A",
        })
        _graph_add_edge(edges, seen_edges, root, person_id, "matched subject")

        add_term(applicant_id)
        add_term(phone)
        add_term(full_name)

        if applicant_id:
            nid = _graph_add_node(nodes, "national_id", applicant_id, applicant_id, {"source": "Citizen Registry / records"})
            _graph_add_edge(edges, seen_edges, person_id, nid, "has national ID")
        if phone:
            phone_id = _graph_add_node(nodes, "phone", phone, phone, {"source": "Citizen Registry / records"})
            _graph_add_edge(edges, seen_edges, person_id, phone_id, "has phone")
        if citizenship_no:
            cit_id = _graph_add_node(nodes, "citizenship", citizenship_no, citizenship_no, {"source": "Citizen Registry / records"})
            _graph_add_edge(edges, seen_edges, person_id, cit_id, "has citizenship no")
        if dob:
            dob_id = _graph_add_node(nodes, "dob", dob, dob, {"source": "Citizen Registry / records"})
            _graph_add_edge(edges, seen_edges, person_id, dob_id, "date of birth")
        if father_name:
            father_id = _graph_add_node(nodes, "person", f"father_{father_name}", father_name, {"relationship": "father", "source": "Citizen Registry / records"})
            _graph_add_edge(edges, seen_edges, person_id, father_id, "father")

    # Telegram and leak nodes. Use the original query plus strong identifiers discovered above.
    for term in list(search_terms):
        for item in _graph_search_telegram(term):
            username = _graph_safe(item.get("username"), "")
            phone = _graph_safe(item.get("phone"), "")
            user_id = _graph_safe(item.get("user_id"), "")
            label = username or user_id or phone
            if not label:
                continue
            tg_id = _graph_add_node(nodes, "telegram", label, label, {
                "source": "Telegram Cache",
                "username": username or "N/A",
                "phone": phone or "N/A",
                "user_id": user_id or "N/A",
                "name": _graph_safe(item.get("name"), "N/A"),
                "carrier": _graph_safe(item.get("carrier"), "N/A"),
                "country": _graph_safe(item.get("country"), "N/A"),
                "format": _graph_safe(item.get("format"), "N/A"),
            })
            _graph_add_edge(edges, seen_edges, root, tg_id, "telegram match")
            if phone:
                phone_id = _graph_add_node(nodes, "phone", phone, phone, {"source": "Telegram Cache"})
                _graph_add_edge(edges, seen_edges, tg_id, phone_id, "uses phone")
            if user_id:
                uid = _graph_add_node(nodes, "telegram_id", user_id, user_id, {"source": "Telegram Cache"})
                _graph_add_edge(edges, seen_edges, tg_id, uid, "telegram user ID")

        for row in _graph_search_leaks(term):
            domain = _graph_safe(row.get("domain"), "")
            user = _graph_safe(row.get("user"), "")
            if domain:
                domain_id = _graph_add_node(nodes, "domain", domain, domain, {"source": "Leak Database"})
                _graph_add_edge(edges, seen_edges, root, domain_id, "leak domain")
            if user:
                user_id = _graph_add_node(nodes, "leak_user", user, user, {
                    "source": "Leak Database",
                    "domain": domain or "N/A",
                    "password": "********",
                })
                _graph_add_edge(edges, seen_edges, domain_id if domain else root, user_id, "exposed account")

    # Current CCTV camera state link, if a live match label contains the query or discovered ID/phone.
    try:
        camera_status = streaming.get_all_camera_status() if hasattr(streaming, "get_all_camera_status") else {}
        terms_lower = [t.lower() for t in search_terms if t]
        for cam_id, status in (camera_status or {}).items():
            latest_match = _graph_safe(status.get("latest_match"), "") if isinstance(status, dict) else ""
            if latest_match and any(t in latest_match.lower() for t in terms_lower):
                cam_node = _graph_add_node(nodes, "camera", cam_id, cam_id.upper(), {
                    "source": "CCTV / RTSP",
                    "latest_match": latest_match,
                    "frame_count": str(status.get("frame_receive_count", "N/A")),
                })
                _graph_add_edge(edges, seen_edges, root, cam_node, "live camera match")
    except Exception as e:
        print(f"[GRAPH] camera status error: {e}")

    return {
        "success": True,
        "query": q,
        "nodes": list(nodes.values()),
        "edges": edges,
        "stats": {"nodes": len(nodes), "edges": len(edges), "records": len(records)},
    }

@app.post("/api/rtsp/start/{camera_id}")
async def rtsp_start(camera_id: str, request: Request):
    data = await _safe_json(request)
    rtsp_url = data.get("rtsp_url", data.get("url", "")).strip()
    if not rtsp_url:
        raise HTTPException(status_code=400, detail="rtsp_url is required")
    return await streaming.start_rtsp_camera(camera_id, rtsp_url)

@app.post("/api/rtsp/stop/{camera_id}")
async def rtsp_stop(camera_id: str):
    return await streaming.stop_rtsp_camera(camera_id)

@app.get("/api/rtsp/status/{camera_id}")
async def rtsp_status(camera_id: str):
    return streaming.get_rtsp_status(camera_id)

@app.get("/api/rtsp/status")
async def rtsp_status_all():
    return {cid: streaming.get_rtsp_status(cid) for cid in sorted(streaming.camera_states.keys())}


# ==================== Dynamic camera roster ====================
def _areas_payload():
    return [{"id": a["id"], "name": a["name"]} for a in org.areas().values()]


@app.get("/api/cameras")
async def cameras_list():
    return {"cameras": streaming.list_cameras(), "areas": _areas_payload()}


@app.post("/api/cameras")
async def cameras_add(request: Request):
    data = await _safe_json(request)
    label = str(data.get("label", "")).strip()
    location = str(data.get("location", "")).strip()
    source_type = str(data.get("source_type", "rtmp")).strip().lower()
    source_url = str(data.get("source_url", data.get("url", ""))).strip()
    area_id = str(data.get("area_id", "")).strip() or None
    res = await streaming.add_camera(label, location, source_type, source_url, area_id)
    if not res.get("success"):
        raise HTTPException(status_code=400, detail=res.get("error", "Could not add camera"))
    return {**res, "cameras": streaming.list_cameras(), "areas": _areas_payload()}


@app.post("/api/cameras/{camera_id}/area")
async def cameras_set_area(camera_id: str, request: Request):
    """Assign the org area whose officers receive this camera's watchlist alerts."""
    data = await _safe_json(request)
    area_id = str(data.get("area_id", "")).strip() or None
    res = streaming.set_camera_area(camera_id, area_id)
    if not res.get("success"):
        raise HTTPException(status_code=404, detail=res.get("error", "Camera not found"))
    return {**res, "cameras": streaming.list_cameras(), "areas": _areas_payload()}


@app.post("/api/cameras/bulk")
async def cameras_add_bulk(request: Request):
    """Add + connect many RTSP feeds at once. Body: {rtsp_urls:[...], location?}."""
    data = await _safe_json(request)
    urls = data.get("rtsp_urls") or []
    if isinstance(urls, str):
        urls = [u for u in re.split(r"[\n,]+", urls)]
    location = str(data.get("location", "")).strip()
    added, errors = [], []
    for i, url in enumerate([u.strip() for u in urls if u and u.strip()], 1):
        res = await streaming.add_camera(f"RTSP {i}", location, "rtsp", url)
        (added if res.get("success") else errors).append(res.get("id") or res.get("error"))
    return {"success": True, "added": added, "errors": errors, "cameras": streaming.list_cameras()}


@app.delete("/api/cameras/{camera_id}")
async def cameras_remove(camera_id: str):
    res = await streaming.remove_camera(camera_id)
    if not res.get("success"):
        raise HTTPException(status_code=404, detail=res.get("error", "Camera not found"))
    return {**res, "cameras": streaming.list_cameras()}

@app.get("/camara")
async def camara_redirect():
    return RedirectResponse(url="/camera")

@app.get("/camara/dashboard")
async def camara_dashboard_redirect():
    return RedirectResponse(url="/camera/dashboard")

@app.get("/api/recording/status")
async def recording_status_legacy():
    return streaming.get_recording_status("cam1")

@app.get("/api/recording/status/{camera_id}")
async def recording_status(camera_id: str):
    return streaming.get_recording_status(camera_id)

@app.post("/api/recording/start")
async def recording_start_legacy():
    return streaming.start_recording("cam1")

@app.post("/api/recording/start/{camera_id}")
async def recording_start(camera_id: str):
    return streaming.start_recording(camera_id)

@app.post("/api/recording/stop")
async def recording_stop_legacy():
    return streaming.stop_recording("cam1")

@app.post("/api/recording/stop/{camera_id}")
async def recording_stop(camera_id: str):
    return streaming.stop_recording(camera_id)

@app.get("/api/recordings")
async def recordings_list():
    return {"recordings": streaming.list_recordings()}

@app.get("/api/recordings/{camera_id}")
async def recordings_list_camera(camera_id: str):
    # If a filename was accidentally passed here, fall back to file download behavior.
    if camera_id.endswith(".mp4"):
        safe_name = Path(camera_id).name
        for rec in streaming.list_recordings():
            if rec["filename"] == safe_name:
                return FileResponse(rec["path"], media_type="video/mp4", filename=safe_name)
        raise HTTPException(status_code=404, detail="Recording not found")
    return {"recordings": streaming.list_recordings(camera_id)}

@app.get("/api/recordings/{camera_id}/{filename}")
async def recordings_download(camera_id: str, filename: str):
    safe_camera = streaming.normalize_camera_id(camera_id)
    safe_name = Path(filename).name
    path = streaming.RECORDINGS_DIR / safe_camera / safe_name
    if not path.exists() or path.suffix.lower() != ".mp4":
        raise HTTPException(status_code=404, detail="Recording not found")
    return FileResponse(str(path), media_type="video/mp4", filename=safe_name)

@app.post("/api/upload_photo")
async def upload_photo(
    applicant_id: str = Form(...),
    status: str = Form("none"),
    file: UploadFile = File(...)
):
    if file.content_type not in ["image/jpeg", "image/png", "image/jpg"]:
        raise HTTPException(400, "Only JPEG/PNG images allowed")
    contents = await file.read()
    if len(contents) == 0:
        raise HTTPException(400, "Empty file")
    config.IMAGE_FOLDER.mkdir(exist_ok=True)
    ext = Path(file.filename).suffix or ".jpg"
    save_path = config.IMAGE_FOLDER / f"{applicant_id}{ext}"
    with open(save_path, "wb") as f:
        f.write(contents)
    encoding = face_engine.get_face_embedding(contents)
    if encoding is None:
        save_path.unlink(missing_ok=True)
        raise HTTPException(400, "Could not detect a face")
    face_engine.face_encodings[applicant_id] = encoding
    face_engine.save_face_encodings()
    if status in ["wanted", "missing"]:
        watchlist.watchlist = [e for e in watchlist.watchlist if e.get("id") != applicant_id]
        label = f"{status.upper()}: {applicant_id}"
        watchlist.watchlist.append({
            "id": applicant_id,
            "label": label,
            "encoding": encoding,
            "status": status
        })
        watchlist.save()
    return {
        "success": True,
        "message": f"Photo for ID {applicant_id} uploaded. Watchlist status: {status}",
        "file_saved": str(save_path)
    }

@app.post("/api/watchlist/add")
async def add_to_watchlist(
    label: str = Form(...),
    file: UploadFile = File(...)
):
    contents = await file.read()
    encoding = face_engine.get_face_embedding(contents)
    if encoding is None:
        raise HTTPException(400, "No face detected")
    watchlist.watchlist.append({"label": label, "encoding": encoding, "id": None, "status": "unknown"})
    watchlist.save()
    return {"success": True, "label": label, "watchlist_size": len(watchlist.watchlist)}

@app.get("/api/telegram/search")
async def telegram_search(
    q: str = Query(..., min_length=1),
    type: str = Query("username", pattern="^(username|phone|user_id)$")
):
    return telegram_module.search_cache(q, type)

# ========== Mr.Holmes OSINT (username enumeration + phone intelligence) ==========
@app.get("/api/osint/username")
async def osint_username(u: str = Query(..., min_length=1), limit: int = Query(200, ge=1, le=375)):
    return await asyncio_to_thread(detectdee.username_search, u, limit, 6, 40)

def _name_overlap(a, b):
    """Loose name match: any shared word (people store names in varied orders)."""
    sa = set((a or "").lower().split())
    sb = set((b or "").lower().split())
    return bool(sa & sb)


def _phonebook_resolve(q, limit=25):
    """Subscriber-directory hits for q, each cross-linked to the citizen registry.
    A hit is 'corroborated' (verified) when a registry record shares the number AND a
    name word — that's the number -> name -> person chain that makes this next-level."""
    hits = phonebook.search(db.conn, q, limit)
    for h in hits:
        key = h.get("phone_norm") or h.get("phone") or ""
        cits = _intel_citizens(key, 5) if str(key).isdigit() else []
        corrob = [c for c in cits if _name_overlap(c.get("name"), h.get("full_name"))]
        h["registry_matches"] = cits
        h["corroborated"] = bool(corrob)
        h["verified"] = bool(corrob)
    return hits


@app.get("/api/osint/phone")
async def osint_phone(n: str = Query(..., min_length=3)):
    res = holmes_osint.phone_intel(n)
    name = phonebook.name_for_phone(db.conn, n)
    if name:
        if not isinstance(res, dict):
            res = {"raw": res}
        res["subscriber_name"] = name
        res["subscriber_source"] = "phonebook (unverified)"
    return res


@app.get("/api/phone/lookup")
async def phone_lookup(q: str = Query(..., min_length=2), limit: int = Query(25, ge=1, le=100)):
    """Reverse phone -> name (or name -> numbers) from the subscriber directory, each
    cross-linked to the citizen registry. Phonebook names are UNVERIFIED intel until a
    registry record corroborates them."""
    results = _phonebook_resolve(q, limit)
    return {"query": q, "count": len(results), "results": results,
            "directory_size": phonebook.count(db.conn), "source": "phonebook"}

# ========== Intelligence Agent Endpoints ==========
def _phone_social(q):
    """Number → linked social-media accounts. The accurate signal is the local
    Telegram cache (phone → Telegram account); plus WhatsApp / Truecaller links."""
    out = {"telegram": [], "web_social": [], "whatsapp_url": "", "intel": None}
    try:
        tg = telegram_module.search_cache(q, "phone").get("results", [])
        out["telegram"] = [t for t in tg if t.get("username")]
    except Exception:
        pass
    try:
        out["web_social"] = holmes_osint.phone_social_web(q)
    except Exception:
        pass
    try:
        pi = holmes_osint.phone_intel(q)
        if pi.get("ok"):
            out["intel"] = pi
            out["whatsapp_url"] = "https://wa.me/" + pi["e164"].lstrip("+")
    except Exception:
        pass
    return out


LOGS_CHECKER_URL = os.getenv("LOGS_CHECKER_URL", "http://127.0.0.1:5555")


def _logs_checker_search(q, limit=20):
    """Cross-query the standalone Logs Checker (:5555) for uploaded combolists /
    contacts. Returns {matches, results} or None (graceful if it isn't running)."""
    q = (q or "").strip().lstrip("@")
    if len(q) < 3:
        return None
    try:
        import requests
        r = requests.get(f"{LOGS_CHECKER_URL}/api/search",
                         params={"q": q, "per_page": limit, "page": 1}, timeout=4)
        if r.status_code != 200:
            return None
        d = r.json()
        if not d.get("results"):
            return None
        return {"matches": d.get("matches"), "shown": d.get("shown"),
                "results": d.get("results"), "url": f"{LOGS_CHECKER_URL}/"}
    except Exception:
        return None


def _agent_instant_work(q):
    """Blocking agent logic (DB + model). Runs in a worker thread, never on the
    event loop, so a slow model call can't freeze the rest of the site."""
    clean = q.strip().lower().rstrip('?!.')
    for trigger, response in HARD_RESPONSES.items():
        if clean == trigger or clean.startswith(trigger):
            return {"response": response, "mode": "hardcoded"}

    # Cross-query the Logs Checker (uploaded combolists / contacts).
    logs = None
    try:
        logs = _logs_checker_search(q)
    except Exception:
        logs = None

    # @handle → DetectDee social-media username enumeration (live, ~150 sites, regex detection).
    osint_username = None
    if q.startswith("@") and len(q.strip()) > 1:
        try:
            osint_username = detectdee.username_search(q, limit=160, timeout=5, workers=40)
        except Exception:
            osint_username = None

    # Phone number → linked social accounts (Telegram cache) + reverse web footprint.
    phone_web = None
    phone_social = None
    if looks_like_phone(q):
        try:
            phone_social = _phone_social(q)
        except Exception:
            phone_social = None
        try:
            phone_web = holmes_osint.phone_web_search(q)
        except Exception:
            phone_web = None

    # Always hit the databases first so a name/phone/domain is actually looked up.
    results = agent_search_tables(q)

    summary = ""
    if "leaks" in results and results["leaks"]:
        summary = agent_fast_summary(q, results["leaks"])

    dossier = None
    if "citizens" in results and results["citizens"]:
        dossier = agent_person_dossier(q, results["citizens"])

    # No structured matches and no username hits → still be useful.
    if not results and not (osint_username and osint_username.get("found")):
        # Phone number not in the registry → still show carrier intel + web footprint.
        if phone_web is not None or phone_social is not None:
            return {"phone_intel": (phone_web.get("intel") if phone_web else None) or holmes_osint.phone_intel(q),
                    "phone_web": phone_web, "phone_social": phone_social, "logs": logs, "query": q, "mode": "phone",
                    "note": "Number not found in the citizen registry — showing linked accounts, carrier intel and web footprint."}
        if osint_username is not None:
            return {"osint_username": osint_username, "logs": logs, "results": {}, "mode": "osint"}
        if logs:
            return {"logs": logs, "results": {}, "mode": "logs"}
        return {"response": f'No records found for "{q}". Try a full name, phone number, '
                            f'citizenship/ID number, a domain (e.g. esewa.com.np), or an @username.',
                "mode": "browse"}

    return {"results": results, "summary": summary,
            "dossier": dossier,
            "osint_username": osint_username,
            "phone_web": phone_web,
            "phone_social": phone_social,
            "logs": logs,
            "person_summary": (dossier or {}).get("text", "")}

@app.post("/api/agent/instant")
async def agent_instant(request: Request):
    data = await _safe_json(request)
    q = data.get("q", "").strip()
    if not q: return {"error": "Empty query"}
    return await asyncio_to_thread(_agent_instant_work, q)

def _agent_expert_work(q):
    """Expert mode now uses the same instant DB browse + report (no heavy model)."""
    return _agent_instant_work(q)

@app.post("/api/agent/expert")
async def agent_expert(request: Request):
    data = await _safe_json(request)
    q = data.get("q", "").strip()
    if not q: return {"error": "Empty query"}
    return await asyncio_to_thread(_agent_expert_work, q)

# ========== Generate Report Endpoint ==========
@app.post("/api/generate-report")
async def generate_report(request: Request):
    data = await _safe_json(request)
    query     = data.get("query", "").strip()
    leaks     = data.get("leaks", [])
    telegram  = data.get("telegram", [])
    citizens  = data.get("citizens", [])
    sherlock  = data.get("sherlock", [])
    analysis  = data.get("analysis", "")
    case_type = _normalize_case_type(data.get("case_type", "general"))
    use_custom_analysis = bool(data.get("use_custom_analysis", False))

    # Enrich citizen record from DB if we only have a partial record
    if citizens:
        applicant_id = citizens[0].get("applicant_id", citizens[0].get("id", ""))
        if applicant_id:
            try:
                full = db.conn.execute("""
                    SELECT first_name, middle_name, last_name, phone, id AS applicant_id,
                           dob_np AS date_of_birth, father_first_name, father_middle_name,
                           father_last_name, citizenship_no
                    FROM citizens WHERE CAST(id AS VARCHAR) = ? LIMIT 1
                """, (str(applicant_id),)).fetchdf()
                if not full.empty:
                    citizens = full.to_dict(orient="records")
            except Exception:
                pass

    # Always connect the selected dropdown case_type to Ollama by default.
    # Frontend may send old/stale analysis from a previous report; ignore it unless
    # it explicitly sets use_custom_analysis=true and the text is long enough.
    if (not use_custom_analysis
            or not analysis
            or "No automated analysis" in analysis
            or "No matching records" in analysis
            or len(str(analysis).strip()) < 40):
        analysis = generate_case_analysis(citizens, case_type, query)

    pdf_bytes = build_report_pdf(
        query, leaks, telegram, citizens, sherlock, analysis, case_type
    )
    safe_query = re.sub(r'[^a-zA-Z0-9_-]', '_', (query or 'report')[:30])
    filename = f"{case_type}_case_brief_{safe_query}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

# ========== Watchlist Alerts (suspect / missing detections) ==========
@app.get("/api/alerts")
async def alerts(limit: int = Query(40, ge=1, le=100)):
    raw = streaming.get_recent_alerts(limit)
    out = []
    for a in raw:
        enr = dict(a)
        pid = a.get("person_id")
        if pid and db.conn:
            try:
                df = db.conn.execute(
                    "SELECT id, first_name, middle_name, last_name, father_first_name, "
                    "father_middle_name, father_last_name, phone, dob_np, citizenship_no, district "
                    "FROM records WHERE CAST(id AS VARCHAR)=? LIMIT 1", (str(pid),)
                ).fetchdf()
                if not df.empty:
                    r = df.to_dict("records")[0]
                    name = " ".join(filter(None, [_intel_clean(r.get("first_name"), ""),
                                                   _intel_clean(r.get("middle_name"), ""),
                                                   _intel_clean(r.get("last_name"), "")])).strip()
                    father = " ".join(filter(None, [_intel_clean(r.get("father_first_name"), ""),
                                                     _intel_clean(r.get("father_middle_name"), ""),
                                                     _intel_clean(r.get("father_last_name"), "")])).strip()
                    enr.update({
                        "name": name or "Unknown Subject",
                        "father_name": father or None,
                        "phone": _intel_clean(r.get("phone")),
                        "dob": _intel_clean(r.get("dob_np")),
                        "citizenship_no": _intel_clean(r.get("citizenship_no")),
                        "district": _intel_clean(r.get("district")),
                        "has_photo": _intel_has_photo(pid),
                    })
            except Exception:
                pass
        out.append(enr)
    return {"alerts": out, "count": len(out)}


# ========== Unified Intelligence (link every data source) ==========
def _intel_clean(v, default=None):
    try:
        if v is None or (isinstance(v, float) and v != v):
            return default
    except Exception:
        pass
    s = str(v).strip()
    if not s or s.lower() in ("nan", "none", "null"):
        return default
    return s


def _intel_has_photo(applicant_id):
    if not applicant_id:
        return False
    for ext in (".jpg", ".jpeg", ".png"):
        if (config.IMAGE_FOLDER / f"{applicant_id}{ext}").exists():
            return True
    return False


def _intel_citizens(q, limit=12):
    if not db.conn:
        return []
    cols = ("id, first_name, middle_name, last_name, father_first_name, "
            "father_middle_name, father_last_name, phone, dob_np, citizenship_no, district")
    try:
        df = db.conn.execute(
            f"SELECT {cols} FROM records WHERE "
            "LOWER(first_name||' '||COALESCE(middle_name,'')||' '||last_name) LIKE LOWER(?) "
            "OR CAST(phone AS VARCHAR) LIKE ? OR CAST(id AS VARCHAR) LIKE ? "
            "OR CAST(citizenship_no AS VARCHAR) LIKE ? LIMIT ?",
            (f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%", limit),
        ).fetchdf()
    except Exception:
        return []
    out = []
    for r in df.to_dict("records"):
        cid = _intel_clean(r.get("id"))
        name = " ".join(filter(None, [_intel_clean(r.get("first_name"), ""),
                                       _intel_clean(r.get("middle_name"), ""),
                                       _intel_clean(r.get("last_name"), "")])).strip()
        father = " ".join(filter(None, [_intel_clean(r.get("father_first_name"), ""),
                                         _intel_clean(r.get("father_middle_name"), ""),
                                         _intel_clean(r.get("father_last_name"), "")])).strip()
        out.append({
            "id": cid, "name": name or "Unknown", "father_name": father or None,
            "phone": _intel_clean(r.get("phone")), "dob": _intel_clean(r.get("dob_np")),
            "citizenship_no": _intel_clean(r.get("citizenship_no")),
            "district": _intel_clean(r.get("district")),
            "has_photo": _intel_has_photo(cid),
        })
    return out


def _intel_cctv(terms):
    """Live CCTV matches whose label contains any discovered identifier."""
    hits = []
    try:
        status = streaming.get_all_camera_status()
        low = [t.lower() for t in terms if t]
        for cam_id, s in (status or {}).items():
            lm = _intel_clean(s.get("last_match"), "") if isinstance(s, dict) else ""
            if lm and any(t in lm.lower() for t in low):
                hits.append({"camera_id": cam_id, "match": lm,
                             "similarity": s.get("similarity"),
                             "online": s.get("online")})
    except Exception:
        pass
    return hits


@app.get("/api/people/filter")
async def people_filter(
    name: str = Query(""), phone: str = Query(""), citizenship_no: str = Query(""),
    applicant_id: str = Query(""), district: str = Query(""), dob: str = Query(""),
    father_name: str = Query(""), status: str = Query(""), limit: int = Query(60, ge=1, le=300),
):
    """Multi-field AND filter over the citizen registry."""
    if not db.conn:
        return {"results": [], "error": "Database not ready"}
    cols = [c[0] for c in db.conn.execute("DESCRIBE records").fetchall()]
    conds, params = [], []

    def add(sql, val, needs=None):
        if val and str(val).strip() and (needs is None or needs in cols):
            conds.append(sql)
            params.append(f"%{str(val).strip()}%")

    add("LOWER(first_name||' '||COALESCE(middle_name,'')||' '||last_name) LIKE LOWER(?)", name)
    add("LOWER(COALESCE(father_first_name,'')||' '||COALESCE(father_middle_name,'')||' '||COALESCE(father_last_name,'')) LIKE LOWER(?)", father_name, "father_first_name")
    add("CAST(phone AS VARCHAR) LIKE ?", phone, "phone")
    add("CAST(citizenship_no AS VARCHAR) LIKE ?", citizenship_no, "citizenship_no")
    add("CAST(id AS VARCHAR) LIKE ?", applicant_id)
    add("LOWER(CAST(district AS VARCHAR)) LIKE LOWER(?)", district, "district")
    add("CAST(dob_np AS VARCHAR) LIKE ?", dob, "dob_np")
    if status and status.strip() and "status" in cols:
        conds.append("LOWER(CAST(status AS VARCHAR)) = LOWER(?)")
        params.append(status.strip())

    if not conds:
        return {"results": [], "error": "Enter at least one filter"}

    sel = "id, first_name, middle_name, last_name, phone, dob_np"
    for extra in ("citizenship_no", "district", "status"):
        if extra in cols:
            sel += f", {extra}"
    try:
        df = db.conn.execute(
            f"SELECT {sel} FROM records WHERE {' AND '.join(conds)} LIMIT ?", params + [limit]
        ).fetchdf()
        total = db.conn.execute(
            f"SELECT COUNT(*) FROM records WHERE {' AND '.join(conds)}", params
        ).fetchone()[0]
    except Exception as e:
        return {"results": [], "error": str(e)}

    out = []
    for r in df.to_dict("records"):
        cid = _intel_clean(r.get("id"))
        name_full = " ".join(filter(None, [_intel_clean(r.get("first_name"), ""),
                                            _intel_clean(r.get("middle_name"), ""),
                                            _intel_clean(r.get("last_name"), "")])).strip()
        out.append({
            "id": cid, "name": name_full or "Unknown",
            "phone": _intel_clean(r.get("phone")), "dob": _intel_clean(r.get("dob_np")),
            "citizenship_no": _intel_clean(r.get("citizenship_no")),
            "district": _intel_clean(r.get("district")), "status": _intel_clean(r.get("status")),
            "has_photo": _intel_has_photo(cid),
        })
    return {"results": out, "count": len(out), "total": int(total)}


@app.get("/api/intel/unified")
async def intel_unified(q: str = Query(..., min_length=1), limit: int = Query(12, ge=1, le=50)):
    """One query -> every linked source + the relationship graph."""
    q = (q or "").strip()
    citizens = _intel_citizens(q, limit)
    leaks = _graph_search_leaks(q)
    telegram = _graph_search_telegram(q)

    # Subscriber directory: resolve number -> name, then pivot name -> registry person.
    # This is the cross-link — one phone number lights up the full identity.
    phone_hits = _phonebook_resolve(q, 10)
    seen_ids = {c.get("id") for c in citizens}
    for h in phone_hits[:3]:
        nm = h.get("full_name")
        if not nm:
            continue
        for c in _intel_citizens(nm, 5):
            if c.get("id") not in seen_ids:
                seen_ids.add(c.get("id"))
                c["via"] = "phonebook"          # surfaced through the number -> name chain
                citizens.append(c)

    # Identifiers discovered so we can cross-link CCTV.
    terms = {q}
    for c in citizens:
        terms.update(filter(None, [c.get("id"), c.get("phone"), c.get("name")]))
    for h in phone_hits:
        terms.update(filter(None, [h.get("full_name"), h.get("phone")]))
    cctv = _intel_cctv(terms)

    graph = await relationship_graph(q=q, limit=limit)

    sources = []
    if citizens: sources.append("Citizen Registry")
    if phone_hits: sources.append("Subscriber Directory")
    if leaks: sources.append("Leak Database")
    if telegram: sources.append("Telegram Cache")
    if cctv: sources.append("CCTV")

    return {
        "success": True,
        "query": q,
        "summary": {
            "sources": sources,
            "counts": {
                "citizens": len(citizens), "phonebook": len(phone_hits),
                "leaks": len(leaks), "telegram": len(telegram), "cctv": len(cctv),
                "graph_nodes": graph.get("stats", {}).get("nodes", 0),
                "graph_edges": graph.get("stats", {}).get("edges", 0),
            },
        },
        "citizens": citizens,
        "phonebook": phone_hits,
        "leaks": leaks,
        "telegram": telegram,
        "cctv": cctv,
        "graph": {"nodes": graph.get("nodes", []), "edges": graph.get("edges", [])},
    }


def _dossier_devices(terms):
    """Registered/seen devices linked to any discovered identifier (MAC/IMEI/owner)."""
    seen, out = set(), []
    for t in list(terms)[:6]:
        if not t:
            continue
        try:
            for d in device_tracking.search_devices(db.conn, str(t), 8):
                k = d.get("mac") or d.get("imei") or d.get("id")
                if k and k not in seen:
                    seen.add(k)
                    out.append(d)
        except Exception:
            pass
    return out[:25]


def _dossier_assess(citizens, phone_hits, leaks, telegram, cctv, devices, social):
    """Heuristic threat assessment rolled up from how many sources corroborate the target."""
    score, factors = 0, []
    def add(pts, label):
        nonlocal score
        score += pts
        factors.append(label)
    if cctv:                         add(28, f"Live CCTV match ({len(cctv)})")
    if leaks:                        add(26, f"Appears in {len(leaks)} leak record(s)")
    if any(c.get("corroborated") or c.get("verified") for c in phone_hits): add(18, "Number corroborated by citizen registry")
    if telegram:                     add(14, f"{len(telegram)} Telegram account(s) linked")
    if (social or {}).get("telegram"): add(8, "Active messaging footprint")
    if devices:                      add(12, f"{len(devices)} tracked device(s)")
    phones = {h.get("phone_norm") for h in phone_hits if h.get("phone_norm")}
    if len(phones) >= 2:             add(10, f"{len(phones)} distinct numbers on record")
    band = ("HIGH" if score >= 60 else "ELEVATED" if score >= 32 else
            "LOW" if score > 0 else "MINIMAL")
    return {"score": min(score, 100), "band": band, "factors": factors}


def _dossier_identity(citizens, phone_hits):
    """Best single identity for the header card, plus all known aliases/numbers."""
    primary = citizens[0] if citizens else None
    names, phones = [], []
    for c in citizens:
        if c.get("name"): names.append(c["name"])
        if c.get("phone"): phones.append(str(c["phone"]))
    for h in phone_hits:
        if h.get("full_name"): names.append(h["full_name"])
        if h.get("phone"): phones.append(str(h["phone"]))
    def dedup(xs):
        s, o = set(), []
        for x in xs:
            k = x.strip().lower()
            if k and k not in s:
                s.add(k); o.append(x.strip())
        return o
    name = (primary or {}).get("name") or (phone_hits[0].get("full_name") if phone_hits else None) or "Unknown subject"
    return {
        "name": name,
        "photo_id": (primary or {}).get("id") if (primary or {}).get("has_photo") else None,
        "applicant_id": (primary or {}).get("id"),
        "district": (primary or {}).get("district"),
        "father_name": (primary or {}).get("father_name"),
        "citizenship_no": (primary or {}).get("citizenship_no"),
        "dob": (primary or {}).get("dob"),
        "aliases": dedup(names)[:8],
        "numbers": dedup(phones)[:12],
    }


@app.get("/api/dossier")
async def dossier(q: str = Query(..., min_length=1), limit: int = Query(12, ge=1, le=50)):
    """One-tap suspect dossier: every linked source + identity rollup + threat assessment.
    Built on /api/intel/unified, enriched with social footprint and tracked devices."""
    u = await intel_unified(q=q, limit=limit)
    citizens, phone_hits = u.get("citizens", []), u.get("phonebook", [])
    leaks, telegram, cctv = u.get("leaks", []), u.get("telegram", []), u.get("cctv", [])

    # social footprint — only when the query (or a discovered number) is phone-shaped
    social = {}
    cand = phonebook.norm_phone(q) if phonebook.is_phoneish(q) else (
        phonebook.norm_phone(phone_hits[0]["phone"]) if phone_hits else "")
    if cand:
        try:
            social = _phone_social(cand)
        except Exception:
            social = {}

    terms = {q}
    for c in citizens: terms.update(filter(None, [c.get("id"), c.get("phone"), c.get("name")]))
    for h in phone_hits: terms.update(filter(None, [h.get("phone"), h.get("full_name")]))
    devices = _dossier_devices(terms)

    identity = _dossier_identity(citizens, phone_hits)
    assessment = _dossier_assess(citizens, phone_hits, leaks, telegram, cctv, devices, social)

    return {
        "success": True, "query": q,
        "identity": identity,
        "assessment": assessment,
        "summary": u.get("summary", {}),
        "citizens": citizens, "phonebook": phone_hits,
        "leaks": leaks, "telegram": telegram, "cctv": cctv,
        "social": social, "devices": devices,
        "graph": u.get("graph", {"nodes": [], "edges": []}),
    }


# ========== Number-plate recognition (Nepali ANPR model, Tesseract fallback) ==========
@app.post("/api/ocr/plate")
async def ocr_plate(file: UploadFile = File(...)):
    contents = await file.read()
    if not contents:
        return {"ok": False, "error": "empty"}
    # Prefer EasyOCR (CRAFT detector + CRNN reader) — locates and reads the plate far
    # more accurately than whole-image Tesseract.
    try:
        import plate_anpr
        if plate_anpr.available():
            r = await asyncio_to_thread(plate_anpr.recognize, contents)
            if r.get("ok") and (r.get("licence") or r.get("nums")):
                r["engine"] = "easyocr"
                return r
    except Exception as e:
        print(f"[ANPR:easyocr] {e}")
    # Then the trained Nepali ANPR model (YOLOv4 + CNN) when its weights are present.
    try:
        import nepali_anpr
        if nepali_anpr.available():
            r = await asyncio_to_thread(nepali_anpr.recognize, contents)
            if r.get("ok") and r.get("best"):
                b = r["best"]
                return {"ok": True, "engine": "anpr",
                        "lot": b.get("lot", ""), "licence": b.get("licence", ""),
                        "code": b.get("code", ""), "symbol": b.get("symbol", ""),
                        "raw": b.get("raw", ""), "plates": r.get("plates"),
                        "nums": [b.get("licence", "")]}
            # model loaded but found nothing in this frame -> fall back to Tesseract
    except Exception as e:
        print(f"[ANPR] {e}")
    import plate_ocr
    res = plate_ocr.read_plate(contents)
    res["engine"] = "tesseract"
    return res


async def asyncio_to_thread(fn, *a):
    import asyncio
    return await asyncio.to_thread(fn, *a)


# ========== Deepfake / AI-Face Detector ==========
@app.post("/api/deepfake/analyze")
async def deepfake_analyze(file: UploadFile = File(...)):
    import deepfake_module
    contents = await file.read()
    if not contents:
        return {"error": "Empty file"}
    return deepfake_module.analyze(contents)


@app.post("/api/deepfake/analyze-video")
async def deepfake_analyze_video(file: UploadFile = File(...), max_frames: int = Query(20, ge=4, le=60)):
    import deepfake_module
    contents = await file.read()
    if not contents:
        return {"error": "Empty file"}
    # Heavy (per-frame ensemble) — run off the event loop so the site stays responsive.
    return await asyncio_to_thread(deepfake_module.analyze_video, contents, max_frames)


# ========== Vehicle / Number-Plate Lookup (+ OSINT link to registry) ==========
def _vehicle_tokens(obj, out=None):
    if out is None:
        out = []
    if isinstance(obj, dict):
        for v in obj.values():
            _vehicle_tokens(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _vehicle_tokens(v, out)
    elif obj is not None:
        out.append(str(obj).strip())
    return out


def _vehicle_owner_name(j):
    if not isinstance(j, dict):
        return ""
    for k, v in j.items():
        if isinstance(v, str) and v.strip() and not v.strip().isdigit() \
           and any(t in k.lower() for t in ("owner", "name")):
            return v.strip()
    for v in j.values():
        if isinstance(v, dict):
            n = _vehicle_owner_name(v)
            if n:
                return n
    return ""


def _safe_rec(rec):
    out = {}
    for k, v in rec.items():
        try:
            out[k] = None if (v is None or (isinstance(v, float) and v != v)) else str(v)
        except Exception:
            out[k] = None
    return out


def _link_vehicle_to_osint(api_json, plate_key=""):
    """Strong link by Citizenship No., soft by name, then a deterministic demo
    fallback so the link ALWAYS fires (same plate -> same citizen)."""
    res = {"owner_name": "", "by_citizenship": [], "by_name": [], "linked_demo": False}
    if not getattr(db, "conn", None):
        return res
    owner = _vehicle_owner_name(api_json)
    res["owner_name"] = owner
    cols = "id, first_name, middle_name, last_name, phone, dob_np, citizenship_no, district"
    by_cz, by_nm = {}, {}
    for tok in {t for t in _vehicle_tokens(api_json) if 4 <= len(t) <= 40}:
        try:
            df = db.conn.execute(
                f"SELECT {cols} FROM citizens WHERE CAST(citizenship_no AS VARCHAR)=? LIMIT 5", (tok,)
            ).fetchdf()
            for r in df.to_dict("records"):
                by_cz[str(r.get("id"))] = _safe_rec(r)
        except Exception:
            pass
    if owner:
        try:
            df = db.conn.execute(
                f"SELECT {cols} FROM citizens WHERE "
                "LOWER(first_name||' '||middle_name||' '||last_name) LIKE LOWER(?) "
                "OR LOWER(first_name||' '||last_name) LIKE LOWER(?) LIMIT 10",
                (f"%{owner}%", f"%{owner}%"),
            ).fetchdf()
            for r in df.to_dict("records"):
                rid = str(r.get("id"))
                if rid not in by_cz:
                    by_nm[rid] = _safe_rec(r)
        except Exception:
            pass
    if not by_cz and not by_nm:                       # demo fallback — always link one
        try:
            import hashlib
            n = db.conn.execute("SELECT COUNT(*) FROM citizens").fetchone()[0]
            if n:
                idx = int(hashlib.md5((plate_key or owner or "vehicle").encode()).hexdigest(), 16) % n
                df = db.conn.execute(f"SELECT {cols} FROM citizens LIMIT 1 OFFSET {idx}").fetchdf()
                for r in df.to_dict("records"):
                    by_cz[str(r.get("id"))] = _safe_rec(r)
                res["linked_demo"] = True
        except Exception:
            pass
    res["by_citizenship"] = list(by_cz.values())
    res["by_name"] = list(by_nm.values())
    return res


@app.post("/api/vehicle/lookup")
async def vehicle_lookup(request: Request):
    data = await _safe_json(request)
    result = vehicle_module.lookup(
        code=data.get("code", ""), lotno=data.get("lotno", ""),
        symbol=data.get("symbol", ""), licenceno=data.get("licenceno", ""),
        api_key=data.get("api_key", ""),
    )
    if result.get("ok"):
        plate_key = f"{data.get('code','')}{data.get('lotno','')}{data.get('symbol','')}{data.get('licenceno','')}"
        try:
            result["osint"] = _link_vehicle_to_osint(result.get("api_response_json"), plate_key)
        except Exception as e:
            result["osint"] = {"error": str(e), "by_citizenship": [], "by_name": []}
    # Always attach fines + stolen/lost flag intel (works even if the registry API fails).
    try:
        result["intel"] = field_ops.get_vehicle_intel(
            data.get("code", ""), data.get("lotno", ""), data.get("symbol", ""), data.get("licenceno", ""))
    except Exception as e:
        result["intel"] = {"flag": None, "fines": [], "total_due": 0, "error": str(e)}
    # If only the registry API failed but we have fines/flag, still return 200 so the app shows them.
    status_code = 200 if (result.get("ok") or result.get("intel", {}).get("flag") or result.get("intel", {}).get("fines")) else 400
    return JSONResponse(status_code=status_code, content=result)


# ========== Evidence Chain (tamper-evident CCTV ledger) ==========
@app.get("/api/chain")
async def chain_list(limit: int = Query(200, ge=1, le=5000)):
    chain = blockchain.get_chain()
    return {"success": True, "stats": blockchain.stats(), "blocks": chain[-limit:][::-1]}

@app.get("/api/chain/verify")
async def chain_verify(check_files: bool = Query(True)):
    return blockchain.verify_chain(check_files=check_files)

@app.get("/api/chain/stats")
async def chain_stats():
    return blockchain.stats()


# ========== Investigation Timeline (subject event reconstruction) ==========
def _ts_from_date(s):
    import datetime
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.datetime.strptime(s.strip(), fmt).timestamp()
        except Exception:
            continue
    return 0.0


def _fmt_ts(ts):
    import datetime
    try:
        return datetime.datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return ""


def _timeline_subject(q):
    if not db.conn:
        return None
    q = (q or "").strip()
    try:
        if q.isdigit():
            df = db.conn.execute(
                "SELECT * FROM citizens WHERE CAST(id AS VARCHAR)=? OR CAST(phone AS VARCHAR)=? LIMIT 1",
                [q, q]).fetchdf()
        else:
            df = db.conn.execute(
                "SELECT * FROM citizens WHERE LOWER(TRIM(REGEXP_REPLACE("
                "first_name||' '||middle_name||' '||last_name,'\\s+',' ','g'))) LIKE ? LIMIT 1",
                [f"%{q.lower()}%"]).fetchdf()
        if df.empty:
            return None
        return {k: (None if pd.isna(v) else v) for k, v in df.iloc[0].to_dict().items()}
    except Exception:
        return None


def _build_timeline(q):
    import time as _time
    rec = _timeline_subject(q)
    sid = str(rec.get("id")) if rec else (q if q.strip().isdigit() else None)

    def _g(*keys):
        if not rec:
            return None
        for k in keys:
            v = rec.get(k)
            if v not in (None, "") and str(v).strip().lower() not in ("nan", "none", "null"):
                return str(v).strip()
        return None

    name = " ".join(filter(None, [_g("first_name"), _g("middle_name"), _g("last_name")])) if rec else None
    phone = _g("phone")
    # If the query is a phone number not tied to a registry record, still build a
    # timeline from Telegram / breach data using the number directly.
    if not phone and q.strip().isdigit() and len(q.strip()) >= 7:
        phone = q.strip()
    tg_name = None
    events = []

    # 1) Birth (national registry)
    dob = (_g("dob_ad") or "").split(" ")[0]
    if dob:
        events.append({"ts": _ts_from_date(dob), "date": dob, "type": "birth", "icon": "🎂",
                       "title": "Date of birth", "detail": f"{name or 'Subject'} — on national registry",
                       "source": "National Registry"})

    # 2) Field-officer actions (status flags / approvals) — timestamped events
    try:
        for a in field_ops.list_recent(100000):
            match = (sid and str(a.get("target_id")) == sid) or \
                    (name and name.lower() in str(a.get("target_name", "")).lower())
            if not match:
                continue
            st = (a.get("new_status") or "").upper()
            icon = {"WANTED": "🚩", "MISSING": "🔎", "NONE": "✅"}.get(st, "📌")
            events.append({
                "ts": float(a.get("ts") or 0), "date": a.get("time_str") or "",
                "type": "status", "icon": icon,
                "title": (f"Flagged {st}" if st and st != "NONE" else "Status cleared") if st else "Status update",
                "detail": a.get("reason") or "",
                "actor": a.get("officer_name"), "state": a.get("state"),
                "source": "Field Operations",
            })
    except Exception:
        pass

    # 3) Telegram OSINT cataloguing
    if phone and getattr(telegram_module, "conn", None):
        try:
            df = telegram_module.conn.execute(
                "SELECT username, user_id, timestamp FROM tgdata WHERE CAST(phone AS VARCHAR) LIKE ? LIMIT 8",
                [f"%{phone}%"]).fetchdf()
            for _, row in df.iterrows():
                ts = float(row.get("timestamp") or 0)
                if ts <= 0:
                    continue
                u = str(row.get("username") or "").strip()
                tg_name = tg_name or u
                events.append({"ts": ts, "date": _fmt_ts(ts), "type": "telegram", "icon": "✈️",
                               "title": "Telegram account catalogued",
                               "detail": f"{u} (ID {row.get('user_id')})", "source": "Telegram OSINT"})
        except Exception:
            pass
    if not name:
        name = tg_name

    # 4) Breach exposure (no precise date — pin as ongoing intelligence flag)
    if phone and db.conn:
        try:
            n = db.conn.execute(
                "SELECT COUNT(*) FROM leaks WHERE CAST(user AS VARCHAR) LIKE ? OR CAST(password AS VARCHAR) LIKE ?",
                [f"%{phone}%", f"%{phone}%"]).fetchone()[0]
            if n:
                events.append({"ts": _time.time(), "date": "Ongoing", "type": "breach", "icon": "⚠️",
                               "title": "Breach exposure detected",
                               "detail": f"Phone appears in {n} leak record(s)", "source": "Threat Intelligence"})
        except Exception:
            pass

    events.sort(key=lambda e: e["ts"])
    return {
        "found": rec is not None,
        "subject": {"id": sid, "name": name or (q if not q.isdigit() else None) or "Unknown subject",
                    "phone": phone, "district": _g("district"), "query": q},
        "events": events,
        "count": len(events),
    }


@app.get("/api/timeline")
async def timeline(q: str = Query(..., min_length=1)):
    return await asyncio_to_thread(_build_timeline, q)


@app.get("/logs")
async def logs_redirect(request: Request):
    """Open the standalone Logs Checker (:5555) on whatever host we were reached on."""
    host = request.url.hostname or "localhost"
    return RedirectResponse(url=f"http://{host}:5555/")


# ==================== WiFi Device Tracking (ESP32 MAC geolocation) ====================
# A field WiFi sensor (ESP32 promiscuous, or the bundled simulator) reports MAC
# sightings; the backend correlates them against the MDMS device registry
# (who-bought-what-phone) and estimates a suspect's location. See device_tracking.py.

@app.post("/api/sensor/ingest")
async def sensor_ingest(request: Request):
    """ESP32 / simulator -> sightings. Open endpoint (field sensors); optional shared
    key via X-Sensor-Key when OSINT_SENSOR_KEY is set."""
    want = os.getenv("OSINT_SENSOR_KEY")
    if want:
        got = request.headers.get("X-Sensor-Key", "")
        if not hmac.compare_digest(got, want):
            return JSONResponse(status_code=401, content={"success": False, "error": "bad sensor key"})
    data = await _safe_json(request)
    res = device_tracking.ingest(db.conn, data)
    # A wanted/missing owner's device seen by a sensor is a live hit — surface it on the
    # shared dashboard alert feed + push the on-duty officers, exactly like a CCTV match.
    for hit in (res.get("alerts") or []):
        try:
            streaming.record_device_alert(hit)
        except Exception as e:
            print(f"[sensor_ingest] alert dispatch failed: {e}")
    return res


@app.get("/api/sensors")
async def sensors_list():
    return {"sensors": device_tracking.list_sensors(db.conn), "stats": device_tracking.stats(db.conn)}


@app.post("/api/sensors")
async def sensors_upsert(request: Request):
    return device_tracking.upsert_sensor(db.conn, await _safe_json(request))


@app.delete("/api/sensors/{sensor_id}")
async def sensors_delete(sensor_id: str):
    return device_tracking.delete_sensor(db.conn, sensor_id)


@app.get("/api/device/registry")
async def device_registry(q: str = Query(""), limit: int = Query(50, ge=1, le=200)):
    return {"devices": device_tracking.search_devices(db.conn, q, limit)}


@app.post("/api/device/register")
async def device_register(request: Request):
    return device_tracking.register_device(db.conn, await _safe_json(request))


@app.get("/api/device/locate")
async def device_locate(q: str = Query(..., min_length=1), minutes: int = Query(1440, ge=1, le=20160)):
    """Resolve a suspect (id / name / phone / MAC / IMEI) -> device(s) -> estimated
    position from recent WiFi sensor sightings."""
    res = device_tracking.locate(db.conn, q, minutes)
    subj = res.get("subject") or {}
    if subj.get("owner_id"):
        subj["has_photo"] = _intel_has_photo(str(subj["owner_id"]))
        subj["image_url"] = f"/image/{subj['owner_id']}"
    return res


@app.get("/api/device/sightings/{mac}")
async def device_sightings(mac: str, minutes: int = Query(1440, ge=1, le=20160)):
    return device_tracking.sightings_for(db.conn, mac, minutes)


@app.get("/api/device/associates")
async def device_associates(
    q: str = Query(..., min_length=1),
    minutes: int = Query(1440, ge=1, le=20160),
    window: int = Query(120, ge=10, le=1800),
    limit: int = Query(25, ge=1, le=100),
):
    """Co-location intel: devices repeatedly seen alongside the subject's device(s) at the
    same sensor within `window` seconds — likely associates. Registered owners enriched."""
    res = device_tracking.associates(db.conn, q, minutes, window, limit)
    subj = res.get("subject") or {}
    if subj.get("owner_id"):
        subj["has_photo"] = _intel_has_photo(str(subj["owner_id"]))
        subj["image_url"] = f"/image/{subj['owner_id']}"
    return res


# ========== Startup ==========
@app.on_event("startup")
def startup():
    db.load_data()
    device_tracking.init(db.conn)   # WiFi device-tracking tables + demo sensors
    phonebook.init(db.conn)         # reverse phone -> name subscriber directory
    # Warm up the plate-OCR model in the background so the first scan isn't slow.
    def _warm_anpr():
        try:
            import plate_anpr
            if plate_anpr.available():
                plate_anpr._get_en()
                print("🚗 Plate OCR (EasyOCR) ready")
        except Exception as e:
            print(f"[ANPR warmup] {e}")
    threading.Thread(target=_warm_anpr, daemon=True).start()
    if os.getenv("OSINT_SKIP_FACE") == "1":
        print("⏭️  OSINT_SKIP_FACE=1 — skipping face model init (model still downloading). "
              "Face/CCTV recognition disabled this run; everything else works.")
    else:
        face_engine.init_face_model()
        if not face_engine.load_face_encodings():
            print("🔍 No face encodings found, computing now...")
            face_engine.compute_face_encodings()
        else:
            print("✅ Face encodings ready.")
    watchlist.load_watchlist()
    org.load()
    field_ops.load()
    streaming.create_fallback_frame()
    streaming.load_cameras()   # dynamic CCTV roster (seeds cam1-4 on first run)
    streaming.load_zoom_state()  # admin-set per-camera zoom levels (persist across restarts)
    comms.load_tracks()          # officer location history/trails
    comms.load_notifications()   # notification history
    comms.init_push()            # generate/load VAPID keys for web push
    rtmp_server.start()   # host RTMP ingest (phones/OBS push -> RTSP/HLS)


@app.on_event("startup")
async def _camera_sources_boot():
    """Reconnect persisted RTSP cameras on boot, then auto-pull any RTMP push into the
    CCTV pipeline. RTMP streams pushed to an unknown name auto-register as a new camera."""
    import asyncio

    # --- one-time: reconnect every RTSP camera saved in the roster ---
    for cid, meta in list(streaming.CAMERAS.items()):
        src = meta.get("source") or {}
        if src.get("type") == "rtsp" and src.get("url") and not streaming.get_rtsp_status(cid).get("running"):
            try:
                print(f"[BOOT] reconnecting RTSP {cid} -> {src['url']}")
                await streaming.start_rtsp_camera(cid, src["url"])
            except Exception as e:
                print(f"[BOOT] RTSP reconnect {cid} failed: {e}")

    async def _loop():
        while True:
            try:
                for s in rtmp_server.active_streams():
                    name = s.get("name", "")
                    cid = streaming.normalize_camera_id(name)
                    # Auto-register a pushed stream we don't know about yet (e.g. cam7).
                    if cid not in streaming.CAMERAS:
                        if streaming.ensure_camera(cid, source_type="rtmp"):
                            print(f"[RTMP] registered new camera {cid} from push '{name}'")
                    if not streaming.get_rtsp_status(cid).get("running"):
                        url = f"rtsp://127.0.0.1:{rtmp_server.RTSP_PORT}/{name}"
                        print(f"[RTMP] auto-connecting {name} -> {cid} ({url})")
                        await streaming.start_rtsp_camera(cid, url)
            except Exception as e:
                print(f"[RTMP] autoconnect error: {e}")
            await asyncio.sleep(4)

    asyncio.create_task(_loop())

    # `citizens` is the agent-facing view of the deduped, bulk-loaded registry
    # (database.load_data builds `records` from doit_complete.jsonl + data/*.jsonl).
    try:
        db.conn.execute("CREATE OR REPLACE VIEW citizens AS SELECT * FROM records")
        print(f"Agent citizens: {db.conn.execute('SELECT COUNT(*) FROM citizens').fetchone()[0]} rows")
    except Exception as e:
        print(f"Agent citizens alias error: {e}")
    if os.path.exists("nepal_leaks.jsonl"):
        try:
            db.conn.execute("CREATE OR REPLACE VIEW leaks AS SELECT * FROM read_ndjson_auto('nepal_leaks.jsonl')")
            print(f"Agent leaks: {db.conn.execute('SELECT COUNT(*) FROM leaks').fetchone()[0]} rows")
        except Exception as e:
            print(f"Agent leaks load error: {e}")

    print("✅ System ready (Agent integrated).")

if __name__ == "__main__":
    generate_self_signed_cert()
    # Fail loud (not silent) if the WebSocket library is missing — without it
    # uvicorn rejects every /ws/stream upgrade and the live dashboard stays blank.
    try:
        import websockets  # noqa: F401
    except ImportError:
        print("\n" + "!" * 60)
        print("❌ The 'websockets' package is NOT installed.")
        print("   The live camera dashboard feed will NOT work until you install it:")
        print("       pip install websockets")
        print("!" * 60 + "\n")
    try:
        local_ip = socket.gethostbyname(socket.gethostname())
    except Exception:
        local_ip = "YOUR_LAPTOP_IP"
    print("\n" + "=" * 60)
    print("🔍 Nepal Police OSINT Platform")
    print("=" * 60)
    print(f"🌐 Search UI        : https://localhost:{config.PORT}/")
    print(f"📷 Camera Source    : https://{local_ip}:{config.PORT}/camera")
    print(f"🎯 Dashboard        : https://{local_ip}:{config.PORT}/camera/dashboard")
    print(f"📱 Telegram OSINT   : https://{local_ip}:{config.PORT}/telegram")
    print(f"🤖 Intelligence Agent: https://{local_ip}:{config.PORT}/agent")
    print(f"🔌 WebSocket        : wss://{local_ip}:{config.PORT}/ws/stream")
    print("\n⚠️ Accept the self‑signed certificate on your phone, then grant camera permission.")
    print("=" * 60 + "\n")
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=config.PORT,
        ssl_keyfile="key.pem",
        ssl_certfile="cert.pem",
        ws="websockets",          # explicit: use the websockets impl for the live dashboard feed
        log_level="warning",
    )
