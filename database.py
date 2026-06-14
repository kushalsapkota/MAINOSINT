import json
from pathlib import Path
import duckdb
import pandas as pd
import config

conn = None
total_records = 0
COLUMN_MAP = {}
ID_COLUMN = None

def quote_column(col: str) -> str:
    if any(ch in col for ch in (' ', '-', '/', '(')):
        return f'"{col}"'
    return col

def _gather_sources():
    """Every JSONL that makes up the registry: the primary file + anything in DATA_DIR."""
    sources = []
    if Path(config.DATA_FILE).exists():
        sources.append(config.DATA_FILE)
    data_dir = Path(config.DATA_DIR)
    if data_dir.exists():
        for f in sorted(data_dir.glob("*.jsonl")):
            sources.append(str(f))
    return sources


def load_data():
    global conn, total_records, COLUMN_MAP, ID_COLUMN
    print("\n" + "=" * 60)
    print("🚀 LOADING DATA")
    print("=" * 60)

    # Persistent DuckDB on disk (survives restarts) instead of in-memory.
    Path(config.DATA_DIR).mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(config.DB_FILE)

    sources = _gather_sources()
    if not sources:
        print(f"⚠️  No registry data ({config.DATA_FILE} or {config.DATA_DIR}/*.jsonl).")
        print("   (Leaks, Telegram, Vehicle, CCTV and AI modules will still work.)")
        conn.execute("CREATE TABLE IF NOT EXISTS records (id VARCHAR)")
        total_records = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
        COLUMN_MAP = {'applicant_id': 'id'}
        ID_COLUMN = 'id'
        return True

    print(f"📖 Ingesting {len(sources)} file(s): {', '.join(sources)}")
    file_list = "[" + ",".join(f"'{s}'" for s in sources) + "]"
    try:
        # Stage every file — union_by_name aligns differing schemas across sources.
        # filename=true tags each row with its source so dedup precedence is deterministic.
        conn.execute(f"""
            CREATE OR REPLACE TEMP TABLE _staging AS
            SELECT * FROM read_json_auto({file_list},
                format='newline_delimited', union_by_name=true,
                ignore_errors=true, filename=true)
        """)
    except Exception as e:
        print(f"❌ Failed to load JSONL: {e}")
        return False

    staged_cols = [c[0] for c in conn.execute("DESCRIBE _staging").fetchall()]
    staged_total = conn.execute("SELECT COUNT(*) FROM _staging").fetchone()[0]

    # Pick a dedup key: prefer a stable ID column, else fall back to full-row identity.
    # On a clash, the file listed LAST in `sources` wins (data/ drops override the base
    # registry), via list_position() over the ordered source list — so it's reproducible.
    id_candidates = ['id', 'applicant_id', 'user_id', 'uid', 'applicantid', '_id', 'no']
    dedup_col = next((c for c in id_candidates if c in staged_cols), None)
    try:
        if dedup_col:
            print(f"🧹 Deduplicating on '{dedup_col}' (later files win)")
            conn.execute(f"""
                CREATE OR REPLACE TABLE records AS
                SELECT * EXCLUDE (filename) FROM _staging
                QUALIFY ROW_NUMBER() OVER (
                    PARTITION BY {quote_column(dedup_col)}
                    ORDER BY list_position({file_list}, filename) DESC
                ) = 1
            """)
        else:
            print("🧹 No ID column — deduplicating on full-row identity")
            conn.execute("CREATE OR REPLACE TABLE records AS SELECT DISTINCT * EXCLUDE (filename) FROM _staging")
    except Exception as e:
        # Dedup can fail on nested/non-comparable columns — load without it.
        print(f"⚠️ Dedup skipped ({e}); loading as-is")
        conn.execute("CREATE OR REPLACE TABLE records AS SELECT * EXCLUDE (filename) FROM _staging")
    conn.execute("DROP TABLE IF EXISTS _staging")

    total_records = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
    print(f"✅ Loaded {total_records:,} unique records ({staged_total - total_records:,} duplicates removed)")

    # Get actual column names from the table
    actual_cols = [col[0] for col in conn.execute("DESCRIBE records").fetchall()]
    print("📋 Actual columns found:", actual_cols[:10])

    logical_names = {
        'first_name': ['first_name', 'firstname', 'fname', 'first'],
        'middle_name': ['middle_name', 'middlename', 'mname', 'middle'],
        'last_name': ['last_name', 'lastname', 'lname', 'surname', 'last'],
        'father_first_name': ['father_first_name', 'father_firstname', 'father_fname', 'fatherfirstname'],
        'father_middle_name': ['father_middle_name', 'father_middlename', 'father_mname'],
        'father_last_name': ['father_last_name', 'father_lastname', 'father_lname', 'fathersurname'],
        'date_of_birth': ['dob_np', 'dob_ad', 'date_of_birth', 'dob', 'birth_date', 'birthdate', 'birthday'],
        'phone': ['phone', 'mobile', 'phone_number', 'mobilenumber', 'contact'],
        'applicant_id': ['id', 'applicant_id', 'user_id', 'uid', 'applicantid', '_id', 'no']
    }
    for logical, candidates in logical_names.items():
        for cand in candidates:
            if cand in actual_cols:
                COLUMN_MAP[logical] = cand
                break
        if logical not in COLUMN_MAP:
            print(f"⚠️ Could not find column for {logical}")

    if 'applicant_id' not in COLUMN_MAP and actual_cols:
        COLUMN_MAP['applicant_id'] = actual_cols[0]
        print(f"ℹ️ Using first column '{actual_cols[0]}' as ID")

    ID_COLUMN = COLUMN_MAP.get('applicant_id')
    print(f"🆔 ID column: {ID_COLUMN}")

    # Create indexes
    for col in set(COLUMN_MAP.values()):
        if col:
            try:
                conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{col} ON records ({col})")
                print(f"   ✅ Index on {col}")
            except:
                pass

    print(f"📋 Column mapping: {COLUMN_MAP}\n")
    return True
