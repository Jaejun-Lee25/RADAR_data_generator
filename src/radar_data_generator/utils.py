from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def stable_json_hash(value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def create_run_directory(outputs_root: Path, mode: str, source_sha256: str) -> tuple[str, Path]:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = f"m00_kobbq_{mode}_{timestamp}_{source_sha256[:8]}"
    runs_root = outputs_root / "runs"
    runs_root.mkdir(parents=True, exist_ok=True)
    candidate = runs_root / base
    suffix = 1
    while candidate.exists():
        suffix += 1
        candidate = runs_root / f"{base}_{suffix:02d}"
    candidate.mkdir(parents=False, exist_ok=False)
    return candidate.name, candidate
