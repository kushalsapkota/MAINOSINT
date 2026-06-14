import pickle
from pathlib import Path
import config

watchlist = []


def current_file():
    """Watchlist file for the ACTIVE face engine. Watchlist entries store
    embeddings, which are engine/model-specific, so each engine keeps its own
    file — a watchlist built under InsightFace must not be matched under DeepFace."""
    import face_engine  # lazy to avoid import-order issues
    key = face_engine._engine_key()
    if key == "insightface":
        return config.WATCHLIST_FILE
    return f"watchlist_{key}.pkl"


def load_watchlist():
    global watchlist
    path = current_file()
    if Path(path).exists():
        with open(path, "rb") as f:
            watchlist = pickle.load(f)
        print(f"📀 Loaded {len(watchlist)} watchlist entries from {path}.")
    else:
        watchlist = []
        print(f"📭 No watchlist file ({path}), starting empty.")


# Reload the watchlist for whatever engine is now active (called after a switch).
reload = load_watchlist


def save():
    """Persist the current watchlist to the active engine's file."""
    path = current_file()
    with open(path, "wb") as f:
        pickle.dump(watchlist, f)
