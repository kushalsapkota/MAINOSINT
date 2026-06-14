from pathlib import Path

DATA_FILE = "doit_complete.jsonl"
DATA_DIR = "data"                 # drop extra .jsonl datasets here for bulk ingest
DB_FILE = "data/osint.duckdb"     # persistent DuckDB file (survives restarts)
IMAGE_FOLDER = Path("applicant_fail")
PORT = 8000
FACE_ENCODINGS_FILE = "face_encodings.pkl"
DEFAULT_THRESHOLD = 0.55      # Stops false matches on random faces
WATCHLIST_FILE = "watchlist.pkl"
CAMERAS_FILE = "cameras.json"   # dynamic CCTV camera roster (survives restarts)
