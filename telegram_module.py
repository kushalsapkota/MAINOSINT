#!/usr/bin/env python3
"""Telegram OSINT – local cache lookup (offline)"""
import os, duckdb

CACHE_FILE = "tgusernum.jsonl"
conn = None

if os.path.exists(CACHE_FILE):
    conn = duckdb.connect(':memory:')
    conn.execute(f"CREATE VIEW tgdata AS SELECT * FROM read_ndjson_auto('{CACHE_FILE}')")
    print(f"Telegram cache: {conn.execute('SELECT COUNT(*) FROM tgdata').fetchone()[0]} records")
else:
    print("Warning: tgusernum.jsonl not found – Telegram search disabled")

def search_cache(query: str, stype: str):
    if conn is None:
        return {"results": []}
    if stype == "username":
        df = conn.execute("SELECT * FROM tgdata WHERE LOWER(CAST(username AS VARCHAR)) LIKE ? LIMIT 30", (f"%{query.lower()}%",)).fetchdf()
    elif stype == "phone":
        df = conn.execute("SELECT * FROM tgdata WHERE CAST(phone AS VARCHAR) LIKE ? LIMIT 30", (f"%{query}%",)).fetchdf()
    else:
        df = conn.execute("SELECT * FROM tgdata WHERE CAST(user_id AS VARCHAR) LIKE ? LIMIT 30", (f"%{query}%",)).fetchdf()
    if df.empty:
        return {"results": []}
    seen = {}
    for _, row in df.iterrows():
        key = (str(row.get("phone","")), str(row.get("user_id","")))
        username = str(row.get("username",""))
        if key not in seen:
            seen[key] = row
        else:
            prev = str(seen[key].get("username",""))
            if len(username) > len(prev):
                seen[key] = row
    def clean(value, default=""):
        # pandas/json-safe: NaN, None, numpy types -> safe string/default.
        try:
            if value is None or (isinstance(value, float) and value != value):
                return default
        except Exception:
            pass
        text = str(value).strip()
        if not text or text.lower() in ("nan", "none", "null"):
            return default
        return text

    results = []
    for row in seen.values():
        rec = {
            "username": clean(row.get("username")),
            "user_id": clean(row.get("user_id")),
            "phone": clean(row.get("phone")),
            "name": clean(row.get("name"), "N/A"),
        }
        raw = row.get("raw_response", {})
        net = raw.get("network_analysis") if isinstance(raw, dict) else None
        if not isinstance(net, dict):
            net = {}
        rec["carrier"] = clean(net.get("carrier"), "N/A")
        rec["country"] = clean(net.get("location"), "N/A")
        rec["format"] = clean(net.get("format"), "N/A")
        results.append(rec)
    return {"results": results}
