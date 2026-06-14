"""
WiFi Device-Tracking ("MAC geolocation") — Nepal Police CRM + OSINT platform.

Demo capability: a field WiFi sensor (ESP32 in promiscuous mode, or the bundled
software simulator) sniffs nearby devices and reports each sighting:

    {sensor_id, detections:[{mac, rssi, channel?, ssid?}], lat?, lng?}

The backend correlates those MAC sightings against an **MDMS-style device registry**
(the "who bought / registered what phone" data: mac/imei -> brand/model -> buyer),
where the buyer (`owner_id`) is a citizen already in the registry (`records.id`).

Given a suspect, /api/device/locate resolves their device MAC(s), pulls the recent
sensor sightings, and estimates a position:
  * strongest sensor      -> most-likely node
  * RSSI -> distance       (log-distance path-loss, demo model)
  * weighted centroid      -> blended lat/lng across sensors that saw the device
  * time-ordered track     -> the device hopping between sensors

NOTE (honesty for the demo): modern phones randomise the MAC in probe requests, so
in the real world you'd correlate the *associated* MAC (once joined to an AP) or use
the operator/MDMS-registered MAC. The seed + simulator emit the registered MACs so
the end-to-end link is demonstrable.

Persisted in the same DuckDB file as the rest of the app (data/osint.duckdb).
"""

import re
import math
import threading
from datetime import datetime, timezone, timedelta

# DuckDB's single python connection is not safe for concurrent access; serialise our
# own reads/writes. (The rest of the app shares one connection too — this just keeps
# the device-tracking ops internally consistent.)
_LOCK = threading.RLock()

# ---- RSSI -> distance (log-distance path-loss), tuned for a phone probe request ----
TX_POWER_1M = -45.0   # expected RSSI (dBm) at 1 metre
PATH_LOSS_N = 2.7     # environmental factor (2=free space, 2.7-3.5 urban/indoor)
MAX_RANGE_M = 120.0   # clamp — a cheap sensor won't meaningfully hear past this


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def norm_mac(s) -> str:
    """Normalise to aa:bb:cc:dd:ee:ff; pass through anything that isn't 12 hex chars."""
    if s is None:
        return ""
    hexchars = re.sub(r"[^0-9a-fA-F]", "", str(s)).lower()
    if len(hexchars) == 12:
        return ":".join(hexchars[i:i + 2] for i in range(0, 12, 2))
    return str(s).strip().lower()


def rssi_to_distance_m(rssi) -> float:
    """Convert an RSSI (dBm, negative) to an estimated distance in metres."""
    try:
        r = float(rssi)
    except (TypeError, ValueError):
        return MAX_RANGE_M
    d = 10 ** ((TX_POWER_1M - r) / (10 * PATH_LOSS_N))
    return max(1.0, min(MAX_RANGE_M, d))


# ============================== schema / init ==============================

def init(conn):
    """Create tables if missing and seed a few demo sensors (idempotent)."""
    if conn is None:
        return
    with _LOCK:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS wifi_sensors (
                sensor_id  VARCHAR PRIMARY KEY,
                label      VARCHAR,
                location   VARCHAR,
                lat        DOUBLE,
                lng        DOUBLE,
                last_seen  TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS mdms_devices (
                mac           VARCHAR PRIMARY KEY,
                imei          VARCHAR,
                brand         VARCHAR,
                model         VARCHAR,
                owner_id      VARCHAR,   -- links to records.id (a citizen)
                owner_name    VARCHAR,
                phone         VARCHAR,
                purchase_date VARCHAR,
                seller        VARCHAR,
                registered_at TIMESTAMP
            )
        """)
        conn.execute("CREATE SEQUENCE IF NOT EXISTS seq_sighting START 1")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS wifi_sightings (
                id        BIGINT DEFAULT nextval('seq_sighting'),
                mac       VARCHAR,
                sensor_id VARCHAR,
                rssi      INTEGER,
                channel   INTEGER,
                ssid      VARCHAR,
                ts        TIMESTAMP
            )
        """)
        for col in ("mac", "sensor_id", "ts"):
            try:
                conn.execute(f"CREATE INDEX IF NOT EXISTS idx_sight_{col} ON wifi_sightings ({col})")
            except Exception:
                pass

        # First-run convenience: drop a handful of sensors around Kathmandu so the map
        # has nodes even before anyone registers hardware. Devices + sightings come
        # from the seed script / simulator / real ESP32s.
        n = conn.execute("SELECT COUNT(*) FROM wifi_sensors").fetchone()[0]
        if not n:
            demo = [
                ("sensor-ratnapark", "Ratna Park Node",   "Ratna Park, Kathmandu",       27.7044, 85.3140),
                ("sensor-newroad",   "New Road Node",      "New Road Gate, Kathmandu",    27.7039, 85.3098),
                ("sensor-thamel",    "Thamel Node",        "Thamel Chowk, Kathmandu",     27.7151, 85.3107),
                ("sensor-singhadurbar","Singha Durbar Node","Singha Durbar, Kathmandu",   27.6966, 85.3240),
                ("sensor-koteshwor", "Koteshwor Node",     "Koteshwor Chowk, Kathmandu",  27.6776, 85.3470),
            ]
            for sid, label, loc, lat, lng in demo:
                conn.execute(
                    "INSERT INTO wifi_sensors VALUES (?,?,?,?,?,?)",
                    [sid, label, loc, lat, lng, None],
                )
            print(f"📡 device_tracking: seeded {len(demo)} demo WiFi sensors")


# ============================== sensors ==============================

def upsert_sensor(conn, data: dict) -> dict:
    sid = str(data.get("sensor_id") or "").strip()
    if not sid:
        return {"success": False, "error": "sensor_id required"}
    lat = data.get("lat"); lng = data.get("lng")
    with _LOCK:
        exists = conn.execute("SELECT 1 FROM wifi_sensors WHERE sensor_id=?", [sid]).fetchone()
        if exists:
            conn.execute(
                "UPDATE wifi_sensors SET label=COALESCE(?,label), location=COALESCE(?,location), "
                "lat=COALESCE(?,lat), lng=COALESCE(?,lng) WHERE sensor_id=?",
                [data.get("label"), data.get("location"),
                 float(lat) if lat is not None else None,
                 float(lng) if lng is not None else None, sid],
            )
        else:
            conn.execute(
                "INSERT INTO wifi_sensors VALUES (?,?,?,?,?,?)",
                [sid, data.get("label") or sid, data.get("location"),
                 float(lat) if lat is not None else None,
                 float(lng) if lng is not None else None, None],
            )
    return {"success": True, "sensor_id": sid}


def delete_sensor(conn, sensor_id: str) -> dict:
    with _LOCK:
        conn.execute("DELETE FROM wifi_sensors WHERE sensor_id=?", [str(sensor_id)])
    return {"success": True}


def list_sensors(conn) -> list:
    if conn is None:
        return []
    with _LOCK:
        rows = conn.execute("""
            SELECT s.sensor_id, s.label, s.location, s.lat, s.lng, s.last_seen,
                   (SELECT COUNT(*) FROM wifi_sightings g WHERE g.sensor_id = s.sensor_id) AS sightings
            FROM wifi_sensors s ORDER BY s.sensor_id
        """).fetchdf()
    out = []
    for r in rows.to_dict("records"):
        ls = r.get("last_seen")
        online = False
        if ls is not None and not _is_nat(ls):
            online = (_now() - _to_dt(ls)) < timedelta(seconds=30)
        out.append({
            "sensor_id": r["sensor_id"], "label": r.get("label"), "location": r.get("location"),
            "lat": _num(r.get("lat")), "lng": _num(r.get("lng")),
            "sightings": int(r.get("sightings") or 0),
            "last_seen": _iso(ls), "online": online,
        })
    return out


# ============================== device registry (MDMS) ==============================

def register_device(conn, data: dict) -> dict:
    mac = norm_mac(data.get("mac"))
    if not mac:
        return {"success": False, "error": "mac required"}
    with _LOCK:
        conn.execute("DELETE FROM mdms_devices WHERE mac=?", [mac])
        conn.execute(
            "INSERT INTO mdms_devices VALUES (?,?,?,?,?,?,?,?,?,?)",
            [mac, data.get("imei"), data.get("brand"), data.get("model"),
             str(data.get("owner_id") or "") or None, data.get("owner_name"),
             data.get("phone"), data.get("purchase_date"), data.get("seller"), _now()],
        )
    return {"success": True, "mac": mac}


def search_devices(conn, q: str = "", limit: int = 50) -> list:
    if conn is None:
        return []
    q = (q or "").strip()
    with _LOCK:
        if q:
            like = f"%{q}%"
            rows = conn.execute(
                "SELECT * FROM mdms_devices WHERE mac LIKE LOWER(?) OR CAST(imei AS VARCHAR) LIKE ? "
                "OR LOWER(owner_name) LIKE LOWER(?) OR CAST(owner_id AS VARCHAR) LIKE ? "
                "OR LOWER(brand||' '||model) LIKE LOWER(?) LIMIT ?",
                [like, like, like, like, like, limit],
            ).fetchdf()
        else:
            rows = conn.execute("SELECT * FROM mdms_devices ORDER BY registered_at DESC LIMIT ?", [limit]).fetchdf()
    return [_device_row(r) for r in rows.to_dict("records")]


# ============================== ingest (ESP32 / simulator) ==============================

def ingest(conn, data: dict) -> dict:
    """
    Body: {sensor_id, detections:[{mac, rssi, channel?, ssid?}], lat?, lng?, label?}
    Inserts sightings (server-timestamped) and returns any 'hot' hits — MACs whose
    registered owner is flagged wanted/missing in the registry — for instant alerting.
    """
    if conn is None:
        return {"success": False, "error": "db unavailable"}
    sid = str(data.get("sensor_id") or "").strip()
    if not sid:
        return {"success": False, "error": "sensor_id required"}
    dets = data.get("detections") or []
    if not isinstance(dets, list):
        return {"success": False, "error": "detections must be a list"}

    ts = _now()
    rows = []
    for d in dets:
        if not isinstance(d, dict):
            continue
        mac = norm_mac(d.get("mac"))
        if not mac:
            continue
        rows.append((mac, sid, _int(d.get("rssi"), -100), _int(d.get("channel"), None), d.get("ssid"), ts))

    with _LOCK:
        # Auto-register an unknown sensor (real ESP32s self-announce with their GPS).
        ex = conn.execute("SELECT 1 FROM wifi_sensors WHERE sensor_id=?", [sid]).fetchone()
        if not ex:
            conn.execute("INSERT INTO wifi_sensors VALUES (?,?,?,?,?,?)",
                         [sid, data.get("label") or sid, data.get("location"),
                          _num(data.get("lat")), _num(data.get("lng")), ts])
        else:
            conn.execute("UPDATE wifi_sensors SET last_seen=?, lat=COALESCE(?,lat), lng=COALESCE(?,lng) WHERE sensor_id=?",
                         [ts, _num(data.get("lat")), _num(data.get("lng")), sid])
        for r in rows:
            conn.execute("INSERT INTO wifi_sightings (mac,sensor_id,rssi,channel,ssid,ts) VALUES (?,?,?,?,?,?)", list(r))

        hot = []
        if rows:
            # Where is this sensor? (enrich alerts so the dashboard can map/route them.)
            srow = conn.execute(
                "SELECT label, location, lat, lng FROM wifi_sensors WHERE sensor_id=?", [sid],
            ).fetchone()
            s_label = srow[0] if srow else sid
            s_location = srow[1] if srow else None
            s_lat = _num(srow[2]) if srow else None
            s_lng = _num(srow[3]) if srow else None

            macs = list({r[0] for r in rows})
            placeholders = ",".join(["?"] * len(macs))
            try:
                hits = conn.execute(
                    f"SELECT d.mac, d.owner_id, d.owner_name, d.brand, d.model, r.status "
                    f"FROM mdms_devices d JOIN records r ON {_ID_EQ('r.id', 'd.owner_id')} "
                    f"WHERE d.mac IN ({placeholders}) AND LOWER(COALESCE(r.status,'')) IN ('wanted','missing')",
                    macs,
                ).fetchdf()
                for h in hits.to_dict("records"):
                    rssi = max((r[2] for r in rows if r[0] == h["mac"]), default=-100)
                    hot.append({
                        "mac": h["mac"], "owner_id": _s(h.get("owner_id")) or None,
                        "owner_name": _s(h.get("owner_name")), "status": _s(h.get("status")),
                        "brand": _s(h.get("brand")), "model": _s(h.get("model")),
                        "sensor_id": sid, "sensor_label": _s(s_label) or sid,
                        "location": _s(s_location) or None, "lat": s_lat, "lng": s_lng,
                        "rssi": rssi, "distance_m": round(rssi_to_distance_m(rssi), 1),
                    })
            except Exception:
                pass  # records.status may not exist yet

    return {"success": True, "stored": len(rows), "sensor_id": sid, "alerts": hot}


# ============================== co-location / companion devices ==============================

def associates(conn, q: str, minutes: int = 1440, window_sec: int = 120, limit: int = 25) -> dict:
    """Find devices repeatedly co-seen with the subject's device(s) — likely associates.

    For every sighting of a subject MAC, any *other* MAC seen by the **same sensor**
    within ±window_sec is a co-occurrence. Devices that co-occur often, across multiple
    sensors and on multiple occasions, are the strongest "travels-with-the-suspect"
    candidates. Each candidate is enriched with its MDMS owner when registered.
    """
    if conn is None:
        return {"success": False, "error": "db unavailable"}
    q = (q or "").strip()
    if not q:
        return {"success": False, "error": "query required"}

    with _LOCK:
        devices = _resolve_devices(conn, q)
        if not devices:
            return {"success": False, "error": "No registered device matched this subject.",
                    "query": q, "devices": [], "associates": []}

        subject_macs = [d["mac"] for d in devices]
        subj_ph = ",".join(["?"] * len(subject_macs))
        cutoff = _now() - timedelta(minutes=minutes)

        # Self-join sightings on the same sensor within the time window. Exclude the
        # subject's own MAC(s) from the candidate side so a 2-device suspect isn't his
        # own associate. epoch() gives seconds for the |Δt| comparison (DuckDB).
        try:
            rows = conn.execute(
                f"""
                SELECT b.mac AS mac,
                       COUNT(*)                       AS co_count,
                       COUNT(DISTINCT a.sensor_id)    AS shared_sensors,
                       MIN(a.ts)                      AS first_together,
                       MAX(a.ts)                      AS last_together
                FROM wifi_sightings a
                JOIN wifi_sightings b
                  ON b.sensor_id = a.sensor_id
                 AND b.mac <> a.mac
                 AND abs(epoch(b.ts) - epoch(a.ts)) <= ?
                 AND b.ts >= ?
                WHERE a.mac IN ({subj_ph}) AND a.ts >= ?
                  AND b.mac NOT IN ({subj_ph})
                GROUP BY b.mac
                ORDER BY co_count DESC, shared_sensors DESC
                LIMIT ?
                """,
                [int(window_sec), cutoff] + subject_macs + [cutoff] + subject_macs + [int(limit)],
            ).fetchdf().to_dict("records")
        except Exception as e:
            return {"success": False, "error": f"query failed: {e}", "query": q,
                    "devices": devices, "associates": []}

        out = []
        for r in rows:
            mac = r["mac"]
            owner = conn.execute(
                "SELECT owner_id, owner_name, brand, model, phone FROM mdms_devices WHERE mac=?", [mac],
            ).fetchone()
            # which sensors did they share, and how often
            shared = conn.execute(
                f"""
                SELECT a.sensor_id AS sensor_id, s.label AS label, s.location AS location,
                       COUNT(*) AS hits
                FROM wifi_sightings a
                JOIN wifi_sightings b
                  ON b.sensor_id = a.sensor_id AND b.mac = ?
                 AND abs(epoch(b.ts) - epoch(a.ts)) <= ?
                LEFT JOIN wifi_sensors s ON s.sensor_id = a.sensor_id
                WHERE a.mac IN ({subj_ph}) AND a.ts >= ?
                GROUP BY a.sensor_id, s.label, s.location
                ORDER BY hits DESC
                """,
                [mac, int(window_sec)] + subject_macs + [cutoff],
            ).fetchdf().to_dict("records")
            out.append({
                "mac": mac,
                "owner_id": (_s(owner[0]) or None) if owner else None,
                "owner_name": (_s(owner[1]) or None) if owner else None,
                "brand": (_s(owner[2]) or None) if owner else None,
                "model": (_s(owner[3]) or None) if owner else None,
                "phone": (_s(owner[4]) or None) if owner else None,
                "registered": bool(owner),
                "co_count": int(r.get("co_count") or 0),
                "shared_sensors": int(r.get("shared_sensors") or 0),
                "first_together": _iso(r.get("first_together")),
                "last_together": _iso(r.get("last_together")),
                "locations": [{"sensor_id": x["sensor_id"], "label": _s(x.get("label")) or x["sensor_id"],
                               "location": _s(x.get("location")) or None, "hits": int(x.get("hits") or 0)}
                              for x in shared],
            })

    return {
        "success": True, "query": q, "subject": _subject_for(conn, devices),
        "devices": devices, "subject_macs": subject_macs,
        "window_seconds": window_sec, "window_minutes": minutes,
        "associates": out, "count": len(out),
    }


# ============================== locate (the money endpoint) ==============================

def locate(conn, q: str, minutes: int = 1440) -> dict:
    """Resolve a query to device(s) and estimate the holder's current position."""
    if conn is None:
        return {"success": False, "error": "db unavailable"}
    q = (q or "").strip()
    if not q:
        return {"success": False, "error": "query required"}

    with _LOCK:
        devices = _resolve_devices(conn, q)
        if not devices:
            return {"success": False, "error": "No registered device matched this subject.",
                    "query": q, "devices": [], "sightings": []}

        macs = [d["mac"] for d in devices]
        placeholders = ",".join(["?"] * len(macs))
        cutoff = _now() - timedelta(minutes=minutes)
        sight = conn.execute(
            f"SELECT g.mac, g.sensor_id, g.rssi, g.ts, s.label, s.location, s.lat, s.lng "
            f"FROM wifi_sightings g LEFT JOIN wifi_sensors s ON s.sensor_id=g.sensor_id "
            f"WHERE g.mac IN ({placeholders}) AND g.ts >= ? ORDER BY g.ts DESC",
            macs + [cutoff],
        ).fetchdf().to_dict("records")

        # subject identity (enrich from the citizen registry when owner is a citizen)
        subject = _subject_for(conn, devices)

    sightings = [{
        "mac": s["mac"], "sensor_id": s["sensor_id"], "rssi": _int(s["rssi"], None),
        "ts": _iso(s["ts"]), "label": s.get("label"), "location": s.get("location"),
        "lat": _num(s.get("lat")), "lng": _num(s.get("lng")),
        "distance_m": round(rssi_to_distance_m(s["rssi"]), 1),
    } for s in sight]

    estimate = _estimate(sightings)
    track = _build_track(sightings)

    return {
        "success": True, "query": q, "subject": subject,
        "devices": devices, "sightings": sightings,
        "per_sensor": _per_sensor(sightings), "estimate": estimate, "track": track,
        "window_minutes": minutes,
    }


def sightings_for(conn, mac: str, minutes: int = 1440) -> dict:
    if conn is None:
        return {"sightings": []}
    m = norm_mac(mac)
    cutoff = _now() - timedelta(minutes=minutes)
    with _LOCK:
        rows = conn.execute(
            "SELECT g.mac, g.sensor_id, g.rssi, g.ts, s.lat, s.lng, s.label "
            "FROM wifi_sightings g LEFT JOIN wifi_sensors s ON s.sensor_id=g.sensor_id "
            "WHERE g.mac=? AND g.ts>=? ORDER BY g.ts DESC LIMIT 500", [m, cutoff],
        ).fetchdf().to_dict("records")
    return {"mac": m, "sightings": [{
        "sensor_id": r["sensor_id"], "rssi": _int(r["rssi"], None), "ts": _iso(r["ts"]),
        "lat": _num(r.get("lat")), "lng": _num(r.get("lng")), "label": r.get("label"),
        "distance_m": round(rssi_to_distance_m(r["rssi"]), 1),
    } for r in rows]}


def stats(conn) -> dict:
    if conn is None:
        return {}
    with _LOCK:
        return {
            "sensors": conn.execute("SELECT COUNT(*) FROM wifi_sensors").fetchone()[0],
            "devices": conn.execute("SELECT COUNT(*) FROM mdms_devices").fetchone()[0],
            "sightings": conn.execute("SELECT COUNT(*) FROM wifi_sightings").fetchone()[0],
        }


# ============================== internals ==============================

def _resolve_devices(conn, q: str) -> list:
    """Find MDMS devices for q (mac / imei / owner id / owner name / citizen name/phone)."""
    nm = norm_mac(q)
    # 1) direct device hit (mac or imei)
    rows = conn.execute(
        "SELECT * FROM mdms_devices WHERE mac=? OR CAST(imei AS VARCHAR)=?", [nm, q],
    ).fetchdf().to_dict("records")
    if rows:
        return [_device_row(r) for r in rows]

    # 2) owner by citizen id, or by owner_name in the MDMS table
    rows = conn.execute(
        "SELECT * FROM mdms_devices WHERE CAST(owner_id AS VARCHAR)=? OR LOWER(owner_name) LIKE LOWER(?)",
        [q, f"%{q}%"],
    ).fetchdf().to_dict("records")
    if rows:
        return [_device_row(r) for r in rows]

    # 3) resolve a citizen (name / phone / id) -> their owner_id -> devices
    try:
        cit = conn.execute(
            "SELECT trim(CAST(id AS VARCHAR), '\"') AS id FROM records WHERE "
            f"{_ID_EQ('id', '?')} OR CAST(phone AS VARCHAR) LIKE ? "
            "OR LOWER(first_name||' '||COALESCE(middle_name,'')||' '||last_name) LIKE LOWER(?) LIMIT 5",
            [q, f"%{q}%", f"%{q}%"],
        ).fetchdf()["id"].tolist()
    except Exception:
        cit = []
    if cit:
        cit = [_unquote_id(c) for c in cit]
        placeholders = ",".join(["?"] * len(cit))
        rows = conn.execute(
            f"SELECT * FROM mdms_devices WHERE trim(CAST(owner_id AS VARCHAR), '\"') IN ({placeholders})", cit,
        ).fetchdf().to_dict("records")
        return [_device_row(r) for r in rows]
    return []


def _subject_for(conn, devices: list) -> dict:
    owner_id = next((d.get("owner_id") for d in devices if d.get("owner_id")), None)
    subj = {
        "owner_id": owner_id,
        "name": next((d.get("owner_name") for d in devices if d.get("owner_name")), None),
        "phone": next((d.get("phone") for d in devices if d.get("phone")), None),
        "status": None, "district": None, "in_registry": False,
    }
    if owner_id:
        try:
            df = conn.execute(
                f"SELECT * FROM records WHERE {_ID_EQ('id', '?')} LIMIT 1", [str(owner_id)]).fetchdf()
            if not df.empty:
                r = df.to_dict("records")[0]
                subj["in_registry"] = True
                nm = " ".join(filter(None, [_s(r.get("first_name")), _s(r.get("middle_name")), _s(r.get("last_name"))])).strip()
                subj["name"] = nm or subj["name"]
                subj["phone"] = _s(r.get("phone")) or subj["phone"]
                subj["district"] = _s(r.get("district"))
                subj["status"] = _s(r.get("status")) or None
        except Exception:
            pass
    return subj


def _per_sensor(sightings: list) -> list:
    """Latest reading per sensor (sightings come in newest-first)."""
    seen = {}
    for s in sightings:
        sid = s["sensor_id"]
        if sid not in seen:
            seen[sid] = {"sensor_id": sid, "label": s.get("label"), "location": s.get("location"),
                         "lat": s.get("lat"), "lng": s.get("lng"), "rssi": s.get("rssi"),
                         "last_ts": s.get("ts"), "distance_m": s.get("distance_m"), "count": 0}
        seen[sid]["count"] += 1
    return sorted(seen.values(), key=lambda x: (x["rssi"] is None, -(x["rssi"] or -999)))


def _estimate(sightings: list) -> dict:
    """Best sensor + RSSI-weighted centroid across sensors with a fix."""
    per = [p for p in _per_sensor(sightings) if p.get("lat") is not None and p.get("lng") is not None]
    if not per:
        return {"available": False}
    best = per[0]
    wsum = lat = lng = 0.0
    for p in per:
        d = rssi_to_distance_m(p["rssi"])
        w = 1.0 / (d * d)
        wsum += w; lat += w * p["lat"]; lng += w * p["lng"]
    est_lat = lat / wsum if wsum else best["lat"]
    est_lng = lng / wsum if wsum else best["lng"]
    # accuracy ~ distance to strongest node; confidence grows with #nodes + signal
    acc = rssi_to_distance_m(best["rssi"])
    n = len(per)
    conf = max(0.2, min(0.97, 0.45 + 0.12 * (n - 1) + (best["rssi"] + 90) / 120.0))
    return {
        "available": True, "lat": round(est_lat, 6), "lng": round(est_lng, 6),
        "accuracy_m": round(acc, 1), "confidence": round(conf, 2),
        "best_sensor": best["sensor_id"], "best_sensor_label": best.get("label"),
        "best_location": best.get("location"), "sensors_used": n,
        "last_seen": best.get("last_ts"),
    }


def _build_track(sightings: list) -> list:
    """Chronological sensor hops (one point per consecutive sensor change)."""
    chron = sorted(sightings, key=lambda s: s["ts"] or "")
    track = []
    last_sid = None
    for s in chron:
        if s.get("lat") is None:
            continue
        if s["sensor_id"] != last_sid:
            track.append({"ts": s["ts"], "sensor_id": s["sensor_id"], "label": s.get("label"),
                          "lat": s["lat"], "lng": s["lng"], "rssi": s["rssi"]})
            last_sid = s["sensor_id"]
    return track[-50:]


# ---- id matching (records.id in this dataset can carry literal quote chars, e.g. "10662848") ----

def _ID_EQ(a: str, b: str) -> str:
    """SQL fragment: compare two id expressions ignoring stray surrounding quote chars,
    so a device's owner_id matches a citizen records.id whether or not either is quoted."""
    return f"trim(CAST({a} AS VARCHAR), '\"') = trim(CAST({b} AS VARCHAR), '\"')"


def _unquote_id(v) -> str:
    return _s(v).strip().strip('"')


# ---- small coercion helpers ----

def _device_row(r: dict) -> dict:
    return {"mac": r.get("mac"), "imei": _s(r.get("imei")), "brand": _s(r.get("brand")),
            "model": _s(r.get("model")), "owner_id": _s(r.get("owner_id")) or None,
            "owner_name": _s(r.get("owner_name")), "phone": _s(r.get("phone")),
            "purchase_date": _s(r.get("purchase_date")), "seller": _s(r.get("seller"))}


def _s(v):
    if v is None:
        return ""
    try:
        import pandas as pd
        if pd.isna(v):
            return ""
    except Exception:
        pass
    return str(v)


def _num(v):
    try:
        if v is None:
            return None
        import pandas as pd
        if pd.isna(v):
            return None
        return float(v)
    except Exception:
        return None


def _int(v, default):
    try:
        if v is None:
            return default
        return int(v)
    except (TypeError, ValueError):
        return default


def _is_nat(v):
    try:
        import pandas as pd
        return pd.isna(v)
    except Exception:
        return v is None


def _to_dt(v):
    if isinstance(v, datetime):
        return v.replace(tzinfo=None)
    try:
        return datetime.fromisoformat(str(v)).replace(tzinfo=None)
    except Exception:
        return _now()


def _iso(v):
    if v is None or _is_nat(v):
        return None
    if isinstance(v, datetime):
        return v.replace(tzinfo=None).isoformat()
    return str(v)
