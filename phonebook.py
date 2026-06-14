"""
Reverse phone -> name directory (subscriber book) for the OSINT/CRM platform.

Loads a JSONL file ({phone, full_name, first_name, last_name} per line) into an indexed
DuckDB table so a phone number instantly resolves to a name — and cross-links into the
citizen registry, leaks, Telegram, CCTV and device-tracking already in the platform.

Phones are normalised to the last 10 digits (drops +977 / 977 / leading 0), so lookups
match regardless of how the number was stored. Scales to millions of rows (columnar +
index). Treated as UNVERIFIED intel until corroborated by the citizen registry.

File path: OSINT_PHONEBOOK env, else ./phonebook.jsonl
"""
import os
import re
import threading

_lock = threading.RLock()

DEFAULT_PATH = os.getenv("OSINT_PHONEBOOK", "phonebook.jsonl")


def norm_phone(s) -> str:
    """Canonical key = last 10 digits (Nepali mobiles are 10 digits)."""
    d = re.sub(r"\D", "", str(s or ""))
    return d[-10:] if len(d) >= 10 else d


def is_phoneish(q: str) -> bool:
    digits = re.sub(r"\D", "", q or "")
    return len(digits) >= 5 and len(digits) >= len(q.strip()) - 2


def init(conn, path: str = None):
    if conn is None:
        return
    path = path or DEFAULT_PATH
    with _lock:
        if not os.path.exists(path):
            conn.execute("CREATE TABLE IF NOT EXISTS phonebook "
                         "(phone_norm VARCHAR, phone_raw VARCHAR, full_name VARCHAR, "
                         "first_name VARCHAR, last_name VARCHAR)")
            print(f"📞 phonebook: no file at {path} (empty table)")
            return
        try:
            conn.execute(f"""
                CREATE OR REPLACE TABLE phonebook AS
                SELECT
                    right(regexp_replace(CAST(phone AS VARCHAR), '[^0-9]', '', 'g'), 10) AS phone_norm,
                    CAST(phone AS VARCHAR) AS phone_raw,
                    full_name, first_name, last_name
                FROM read_json_auto('{path}', format='newline_delimited',
                                    union_by_name=true, ignore_errors=true)
                WHERE phone IS NOT NULL
            """)
            try:
                conn.execute("CREATE INDEX IF NOT EXISTS idx_pb_phone ON phonebook(phone_norm)")
            except Exception:
                pass
            n = conn.execute("SELECT COUNT(*) FROM phonebook").fetchone()[0]
            print(f"📞 phonebook: loaded {n:,} subscriber records from {path}")
        except Exception as e:
            print(f"⚠️  phonebook load error: {e}")
            conn.execute("CREATE TABLE IF NOT EXISTS phonebook "
                         "(phone_norm VARCHAR, phone_raw VARCHAR, full_name VARCHAR, "
                         "first_name VARCHAR, last_name VARCHAR)")


def count(conn) -> int:
    try:
        return conn.execute("SELECT COUNT(*) FROM phonebook").fetchone()[0]
    except Exception:
        return 0


def _rows(conn, sql, params):
    try:
        with _lock:
            return [_clean(r) for r in conn.execute(sql, params).fetchdf().to_dict("records")]
    except Exception:
        return []


def lookup_phone(conn, phone: str) -> list:
    """Exact reverse lookup for a phone number."""
    if conn is None:
        return []
    pn = norm_phone(phone)
    if not pn:
        return []
    return _rows(conn, "SELECT * FROM phonebook WHERE phone_norm = ? LIMIT 25", [pn])


def name_for_phone(conn, phone: str):
    """Single best name for a number, or None."""
    hits = lookup_phone(conn, phone)
    return hits[0]["full_name"] if hits else None


def search(conn, q: str, limit: int = 25) -> list:
    """Lookup by number (exact or partial) or by name."""
    if conn is None or not q:
        return []
    q = q.strip()
    if is_phoneish(q):
        pn = norm_phone(q)
        exact = _rows(conn, "SELECT * FROM phonebook WHERE phone_norm = ? LIMIT ?", [pn, limit])
        if exact:
            return exact
        digits = re.sub(r"\D", "", q)
        return _rows(conn, "SELECT * FROM phonebook WHERE phone_norm LIKE ? LIMIT ?",
                     [f"%{digits}%", limit])
    return _rows(conn,
                 "SELECT * FROM phonebook WHERE full_name ILIKE ? "
                 "OR first_name ILIKE ? OR last_name ILIKE ? LIMIT ?",
                 [f"%{q}%", f"%{q}%", f"%{q}%", limit])


def _clean(r: dict) -> dict:
    def s(v):
        if v is None:
            return None
        try:
            import pandas as pd
            if pd.isna(v):
                return None
        except Exception:
            pass
        return str(v)
    return {
        "phone": s(r.get("phone_raw")) or s(r.get("phone_norm")),
        "phone_norm": s(r.get("phone_norm")),
        "full_name": s(r.get("full_name")),
        "first_name": s(r.get("first_name")),
        "last_name": s(r.get("last_name")),
        "source": "phonebook",
        "verified": False,   # unverified intel until corroborated by the registry
    }
