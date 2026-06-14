#!/usr/bin/env python3
"""
Tamper-evident evidence chain for CCTV recordings (court-admissible integrity).

Every time a recording segment is sealed, we append a block that binds together:
  - the SHA-256 digest of the actual .mp4 file on disk,
  - a UTC wall-clock timestamp AND a monotonic counter (ordering proof),
  - the camera id and file metadata,
  - the hash of the PREVIOUS block (the chain link).

Each block hash therefore depends on every block before it. Editing or replacing
any recording, or reordering/deleting any block, breaks the chain and is detected
by verify_chain(). The chain is an append-only JSONL ledger on disk, so it can be
exported and independently re-verified by a third party (e.g. a court IT cell)
using only this file and the original video files.

No external dependencies — pure Python hashlib/json so it runs fully offline.
"""
import hashlib
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

CHAIN_FILE = Path("cctv_chain.jsonl")
GENESIS_PREV = "0" * 64
_LOCK = threading.Lock()
_CHAIN: List[Dict[str, Any]] = []
_LOADED = False


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> Optional[str]:
    """Stream a (possibly large) file through SHA-256. Returns None if unreadable."""
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(chunk), b""):
                h.update(block)
        return h.hexdigest()
    except Exception:
        return None


def _compute_block_hash(block: Dict[str, Any]) -> str:
    """Deterministic hash over the canonical, hash-excluded block body."""
    body = {k: v for k, v in block.items() if k != "block_hash"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _sha256_bytes(canonical.encode("utf-8"))


def _load() -> None:
    global _LOADED
    if _LOADED:
        return
    _CHAIN.clear()
    if CHAIN_FILE.exists():
        with open(CHAIN_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    _CHAIN.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    _LOADED = True


def latest_hash() -> str:
    _load()
    return _CHAIN[-1]["block_hash"] if _CHAIN else GENESIS_PREV


def add_block(
    camera_id: str,
    file_path: Optional[str] = None,
    data_digest: Optional[str] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Seal a piece of evidence into the chain.

    Provide either file_path (the .mp4 segment to digest) or a precomputed
    data_digest (e.g. a hash of a frame batch). Returns the new block, or None
    if no digest could be produced.
    """
    with _LOCK:
        _load()

        digest = data_digest
        file_info: Dict[str, Any] = {}
        if file_path is not None:
            p = Path(file_path)
            digest = sha256_file(p)
            if digest is None:
                return None
            try:
                stat = p.stat()
                file_info = {
                    "filename": p.name,
                    "path": str(p),
                    "size_bytes": stat.st_size,
                }
            except Exception:
                file_info = {"filename": p.name, "path": str(p)}

        if not digest:
            return None

        index = len(_CHAIN)
        block = {
            "index": index,
            "timestamp_utc": _utc_iso(),
            "monotonic": round(time.monotonic(), 6),
            "camera_id": camera_id,
            "data_sha256": digest,
            "prev_hash": latest_hash(),
            **file_info,
        }
        if meta:
            block["meta"] = meta
        block["block_hash"] = _compute_block_hash(block)

        with open(CHAIN_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(block, ensure_ascii=False) + "\n")
        _CHAIN.append(block)
        return block


def get_chain() -> List[Dict[str, Any]]:
    _load()
    return list(_CHAIN)


def verify_chain(check_files: bool = True) -> Dict[str, Any]:
    """
    Re-verify the whole ledger. Returns a structured report:
      - valid: overall boolean
      - blocks: total blocks
      - errors: list of {index, type, detail}
    Detects: tampered block contents, broken prev_hash links, and (optionally)
    recordings whose file digest no longer matches what was sealed.
    """
    _load()
    errors: List[Dict[str, Any]] = []
    prev = GENESIS_PREV

    for i, block in enumerate(_CHAIN):
        if block.get("index") != i:
            errors.append({"index": i, "type": "index_mismatch",
                           "detail": f"stored index {block.get('index')} != position {i}"})

        recomputed = _compute_block_hash(block)
        if recomputed != block.get("block_hash"):
            errors.append({"index": i, "type": "content_tampered",
                           "detail": "block hash does not match block contents"})

        if block.get("prev_hash") != prev:
            errors.append({"index": i, "type": "chain_broken",
                           "detail": "prev_hash does not match previous block"})

        if check_files and block.get("path"):
            current = sha256_file(Path(block["path"]))
            if current is None:
                errors.append({"index": i, "type": "file_missing",
                               "detail": f"recording not found: {block.get('path')}"})
            elif current != block.get("data_sha256"):
                errors.append({"index": i, "type": "file_modified",
                               "detail": f"recording digest changed: {block.get('filename')}"})

        prev = block.get("block_hash", prev)

    return {
        "valid": len(errors) == 0,
        "blocks": len(_CHAIN),
        "errors": errors,
        "verified_at": _utc_iso(),
        "latest_hash": latest_hash(),
    }


def stats() -> Dict[str, Any]:
    _load()
    cams = sorted({b.get("camera_id", "?") for b in _CHAIN})
    return {
        "blocks": len(_CHAIN),
        "cameras": cams,
        "latest_hash": latest_hash(),
        "chain_file": str(CHAIN_FILE),
        "first_block_utc": _CHAIN[0]["timestamp_utc"] if _CHAIN else None,
        "last_block_utc": _CHAIN[-1]["timestamp_utc"] if _CHAIN else None,
    }


if __name__ == "__main__":
    # Self-test: build a tiny chain in memory and verify tamper detection.
    import os
    CHAIN_FILE = Path("cctv_chain.selftest.jsonl")
    if CHAIN_FILE.exists():
        CHAIN_FILE.unlink()
    _CHAIN.clear()
    _LOADED = False
    add_block("cam1", data_digest=_sha256_bytes(b"frame-batch-1"), meta={"note": "test1"})
    add_block("cam2", data_digest=_sha256_bytes(b"frame-batch-2"), meta={"note": "test2"})
    print("verify (clean):", verify_chain(check_files=False)["valid"])
    # Tamper with block 0 on disk and reload
    lines = CHAIN_FILE.read_text().splitlines()
    b0 = json.loads(lines[0]); b0["camera_id"] = "HACKED"
    lines[0] = json.dumps(b0)
    CHAIN_FILE.write_text("\n".join(lines) + "\n")
    _LOADED = False; _CHAIN.clear()
    report = verify_chain(check_files=False)
    print("verify (tampered):", report["valid"], "errors:", len(report["errors"]))
    os.remove(CHAIN_FILE)
