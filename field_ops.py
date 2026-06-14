"""
Field operations store: approval-workflow actions + vehicle intelligence
(stolen-vehicle watchlist, sightings, unpaid fines). JSON-file persisted so it
survives restarts. Pure data layer — endpoints live in main.py.
"""
import json
import os
import time
from datetime import datetime

ACTIONS_FILE = "actions.json"
VEHICLE_FILE = "vehicle_intel.json"

_actions = []          # list of action dicts (status-change requests / approvals)
_vehicle = {"flags": {}, "fines": {}}
_seq = [1000]


def _now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _next_id(prefix):
    _seq[0] += 1
    return f"{prefix}{_seq[0]}"


def load():
    global _actions, _vehicle
    if os.path.exists(ACTIONS_FILE):
        try:
            _actions = json.load(open(ACTIONS_FILE, encoding="utf-8"))
        except Exception:
            _actions = []
    # keep _seq ahead of existing ids
    for a in _actions:
        try:
            n = int("".join(ch for ch in str(a.get("id", "")) if ch.isdigit()) or 0)
            if n > _seq[0]:
                _seq[0] = n
        except Exception:
            pass
    if os.path.exists(VEHICLE_FILE):
        try:
            _vehicle = json.load(open(VEHICLE_FILE, encoding="utf-8"))
            _vehicle.setdefault("flags", {})
            _vehicle.setdefault("fines", {})
        except Exception:
            _vehicle = {"flags": {}, "fines": {}}
    _seed_demo()


def _save_actions():
    try:
        json.dump(_actions, open(ACTIONS_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    except Exception as e:
        print(f"[FIELD] save actions error: {e}")


def _save_vehicle():
    try:
        json.dump(_vehicle, open(VEHICLE_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    except Exception as e:
        print(f"[FIELD] save vehicle error: {e}")


# ---------------- Approval-workflow actions ----------------
def add_action(officer, target_id, target_name, new_status, reason, auto_approved=False):
    a = {
        "id": _next_id("ACT"),
        "type": "person_status",
        "target_id": str(target_id or ""),
        "target_name": target_name or "Unknown",
        "new_status": new_status,
        "reason": (reason or "").strip(),
        "officer_id": officer.get("id"),
        "officer_name": officer.get("name"),
        "officer_role": officer.get("role"),
        "supervisor_id": officer.get("supervisor_id"),
        "area_id": officer.get("area_id"),
        "ts": time.time(),
        "time_str": _now_str(),
        "state": "approved" if auto_approved else "pending",
        "decided_by": (officer.get("name") if auto_approved else None),
        "decided_ts": (_now_str() if auto_approved else None),
    }
    _actions.append(a)
    _save_actions()
    return a


def list_pending(supervisor_id=None):
    """All pending (admin) or only those routed to this supervisor (their team)."""
    out = [a for a in reversed(_actions) if a.get("state") == "pending"]
    if supervisor_id is not None:
        out = [a for a in out if a.get("supervisor_id") == supervisor_id]
    return out


def list_recent(limit=40):
    return list(reversed(_actions))[:limit]


def list_mine(officer_id, limit=40):
    return [a for a in reversed(_actions) if a.get("officer_id") == officer_id][:limit]


def get_action(action_id):
    for a in _actions:
        if a.get("id") == action_id:
            return a
    return None


def decide(action_id, approve, decider):
    a = get_action(action_id)
    if not a or a.get("state") != "pending":
        return None
    a["state"] = "approved" if approve else "rejected"
    a["decided_by"] = decider.get("name")
    a["decided_ts"] = _now_str()
    _save_actions()
    return a


# ---------------- Vehicle intelligence ----------------
def plate_key(code, lotno, symbol, licenceno):
    return f"{(code or '').strip()}|{(lotno or '').strip()}|{(symbol or '').strip()}|{(licenceno or '').strip()}"


def plate_label(code, lotno, symbol, licenceno):
    return f"{code} {lotno} {symbol} {licenceno}".strip()


def get_vehicle_intel(code, lotno, symbol, licenceno):
    key = plate_key(code, lotno, symbol, licenceno)
    flag = _vehicle["flags"].get(key)
    fines = _vehicle["fines"].get(key, [])
    unpaid = [f for f in fines if not f.get("paid")]

    def _amt(f):
        try:
            return int(float(str(f.get("amount", 0)).replace(",", "").strip() or 0))
        except (TypeError, ValueError):
            return 0

    return {
        "plate": plate_label(code, lotno, symbol, licenceno),
        "flag": flag,                       # {status, reason, ...} or None
        "fines": unpaid,
        "total_due": sum(_amt(f) for f in unpaid),
    }


def flag_vehicle(code, lotno, symbol, licenceno, status, reason, officer):
    key = plate_key(code, lotno, symbol, licenceno)
    _vehicle["flags"][key] = {
        "plate": plate_label(code, lotno, symbol, licenceno),
        "status": status, "reason": (reason or "").strip(),
        "reported_by": officer.get("name"), "reported_at": _now_str(),
        "sightings": _vehicle["flags"].get(key, {}).get("sightings", []),
    }
    _save_vehicle()
    return _vehicle["flags"][key]


def add_sighting(code, lotno, symbol, licenceno, officer, location):
    key = plate_key(code, lotno, symbol, licenceno)
    flag = _vehicle["flags"].get(key)
    if not flag:
        return None
    flag.setdefault("sightings", []).append({
        "officer": officer.get("name"), "location": location or "Unknown",
        "time_str": _now_str(),
    })
    _save_vehicle()
    return flag


def _seed_demo():
    changed = False
    if not _vehicle["fines"]:
        # demo unpaid fines keyed by plate
        _vehicle["fines"] = {
            plate_key("बा", "1", "च", "0123"): [
                {"amount": 1500, "reason": "No parking zone", "date": "2026-04-12", "paid": False},
                {"amount": 1000, "reason": "Over-speeding (Ring Road)", "date": "2026-05-03", "paid": False},
            ],
            plate_key("को", "2", "प", "4567"): [
                {"amount": 500, "reason": "Signal jump", "date": "2026-05-21", "paid": False},
            ],
        }
        changed = True
    if not _vehicle["flags"]:
        _vehicle["flags"] = {
            plate_key("बा", "9", "ख", "8888"): {
                "plate": "बा 9 ख 8888", "status": "stolen",
                "reason": "Reported stolen from Thamel, 2026-05-28",
                "reported_by": "Insp. Bishnu Adhikari", "reported_at": "2026-05-28 09:10:00",
                "sightings": [],
            },
        }
        changed = True
    if changed:
        _save_vehicle()
