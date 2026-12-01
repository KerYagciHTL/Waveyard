import os
import threading
import time
from pathlib import Path

from . import config

_cache: dict[str, tuple[float, int]] = {}
_lock = threading.Lock()


def used_bytes(path: Path | None = None, max_age: float = 5.0) -> int:
    """Size of a folder (default: the whole music volume), cached for a few seconds."""
    root_dir = str(path or config.MUSIC_DIR)
    with _lock:
        cached = _cache.get(root_dir)
        if cached and time.time() - cached[0] < max_age:
            return cached[1]
        total = 0
        for root, _dirs, files in os.walk(root_dir):
            for name in files:
                try:
                    total += os.lstat(os.path.join(root, name)).st_size
                except OSError:
                    pass
        _cache[root_dir] = (time.time(), total)
        return total


def invalidate() -> None:
    with _lock:
        _cache.clear()


def total_full() -> bool:
    return used_bytes(max_age=0) >= config.STORAGE_LIMIT_BYTES


def summary(user: dict) -> dict:
    """Storage of one account. Also full when the volume as a whole is full."""
    used = used_bytes(Path(user["music_dir"]))
    limit = user["limit_bytes"]
    total_used = used_bytes()
    return {
        "usedBytes": used,
        "limitBytes": limit,
        "freeBytes": max(min(limit - used, config.STORAGE_LIMIT_BYTES - total_used), 0),
        "full": used >= limit or total_used >= config.STORAGE_LIMIT_BYTES,
    }
