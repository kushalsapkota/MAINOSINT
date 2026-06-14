"""
Organisation directory: Areas -> Area Supervisors -> Field Officers.
Field officers report to their supervisor (approval routing). JSON-persisted,
editable from the admin panel. Replaces the old hardcoded officer list.
"""
import json
import os

ORG_FILE = "org.json"
_data = {"areas": {}, "officers": {}}
_seq = {"area": 100, "off": 1000}

_DEFAULT_AREAS = {
    "A1": {"id": "A1", "name": "Kathmandu Metropolitan"},
    "A2": {"id": "A2", "name": "Lalitpur District"},
}
_DEFAULT_OFFICERS = {
    "admin":  {"password": "admin",    "name": "DSP Hari Koirala",        "rank": "Dy. Superintendent", "role": "admin",            "area_id": None, "supervisor_id": None},
    "super":  {"password": "super",    "name": "Insp. Bishnu Adhikari",   "rank": "Inspector",          "role": "area_supervisor",  "area_id": "A1", "supervisor_id": None},
    "police": {"password": "police",   "name": "SI Sita Sharma",          "rank": "Sub-Inspector",      "role": "area_supervisor",  "area_id": "A2", "supervisor_id": None},
    "12345":  {"password": "nepal123", "name": "Const. Ram Bahadur Thapa","rank": "Police Constable",   "role": "field_officer",    "area_id": "A1", "supervisor_id": "super"},
    "field":  {"password": "field",    "name": "Const. Maya Gurung",      "rank": "Police Constable",   "role": "field_officer",    "area_id": "A1", "supervisor_id": "super"},
    "54321":  {"password": "khukuri",  "name": "ASI Hari Prasad Koirala", "rank": "Asst. Sub-Inspector","role": "field_officer",    "area_id": "A2", "supervisor_id": "police"},
}


def load():
    global _data
    if os.path.exists(ORG_FILE):
        try:
            _data = json.load(open(ORG_FILE, encoding="utf-8"))
            _data.setdefault("areas", {})
            _data.setdefault("officers", {})
        except Exception:
            _data = {"areas": dict(_DEFAULT_AREAS), "officers": dict(_DEFAULT_OFFICERS)}
    else:
        _data = {"areas": dict(_DEFAULT_AREAS), "officers": dict(_DEFAULT_OFFICERS)}
        save()
    _bump_seq()


def _bump_seq():
    for aid in _data["areas"]:
        if aid.startswith("A") and aid[1:].isdigit():
            _seq["area"] = max(_seq["area"], int(aid[1:]))


def save():
    try:
        json.dump(_data, open(ORG_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception as e:
        print(f"[ORG] save error: {e}")


def officers():
    return _data["officers"]

def areas():
    return _data["areas"]

def get(pid):
    return _data["officers"].get(pid)

def area_name(area_id):
    a = _data["areas"].get(area_id or "")
    return a["name"] if a else None


def officers_in_area(area_id):
    """Police IDs of every officer (field + supervisor) assigned to this area."""
    if not area_id:
        return []
    return [pid for pid, o in _data["officers"].items() if o.get("area_id") == area_id]


def add_area(name):
    _seq["area"] += 1
    aid = f"A{_seq['area']}"
    _data["areas"][aid] = {"id": aid, "name": (name or "").strip() or aid}
    save()
    return _data["areas"][aid]


def delete_area(area_id):
    # Detach officers in this area
    for o in _data["officers"].values():
        if o.get("area_id") == area_id:
            o["area_id"] = None
    _data["areas"].pop(area_id, None)
    save()


def add_officer(pid, password, name, rank, role, area_id=None, supervisor_id=None):
    pid = (pid or "").strip()
    if not pid:
        return {"ok": False, "error": "Police ID required"}
    if pid in _data["officers"]:
        return {"ok": False, "error": "Police ID already exists"}
    if role == "field_officer" and supervisor_id and supervisor_id in _data["officers"]:
        # inherit area from supervisor if not given
        area_id = area_id or _data["officers"][supervisor_id].get("area_id")
    _data["officers"][pid] = {
        "password": (password or "").strip() or "police",
        "name": (name or "").strip() or pid,
        "rank": (rank or "").strip() or ("Inspector" if role == "area_supervisor" else "Police Constable"),
        "role": role if role in ("field_officer", "area_supervisor", "admin") else "field_officer",
        "area_id": area_id,
        "supervisor_id": supervisor_id if role == "field_officer" else None,
    }
    save()
    return {"ok": True, "id": pid}


def delete_officer(pid):
    # reassign anyone reporting to this officer
    for o in _data["officers"].values():
        if o.get("supervisor_id") == pid:
            o["supervisor_id"] = None
    _data["officers"].pop(pid, None)
    save()


def supervisors():
    return {pid: o for pid, o in _data["officers"].items() if o.get("role") == "area_supervisor"}


def tree():
    """Areas -> their supervisors -> field officers under each supervisor."""
    out = []
    for aid, a in _data["areas"].items():
        sups = []
        for pid, o in _data["officers"].items():
            if o.get("role") == "area_supervisor" and o.get("area_id") == aid:
                team = [{"id": fpid, "name": fo["name"], "rank": fo["rank"]}
                        for fpid, fo in _data["officers"].items()
                        if fo.get("role") == "field_officer" and fo.get("supervisor_id") == pid]
                sups.append({"id": pid, "name": o["name"], "rank": o["rank"], "team": team})
        out.append({"id": aid, "name": a["name"], "supervisors": sups})
    # unassigned field officers (no supervisor)
    orphans = [{"id": pid, "name": o["name"], "rank": o["rank"]}
               for pid, o in _data["officers"].items()
               if o.get("role") == "field_officer" and not o.get("supervisor_id")]
    admins = [{"id": pid, "name": o["name"], "rank": o["rank"]}
              for pid, o in _data["officers"].items() if o.get("role") == "admin"]
    return {"areas": out, "unassigned": orphans, "admins": admins}
