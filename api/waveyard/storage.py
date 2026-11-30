import os
import threading
import time

from . import config

_cache = {"at": 0.0, "used": 0}
_lock = threading.Lock()


def used_bytes(max_age: float = 5.0) -> int:
    with _lock:
        if time.time() - _cache["at"] < max_age:
            return _cache["used"]
        total = 0
        for root, _dirs, files in os.walk(config.MUSIC_DIR):
            for name in files:
                try:
                    total += os.lstat(os.path.join(root, name)).st_size
                except OSError:
                    pass
        _cache.update(at=time.time(), used=total)
        return total


def invalidate() -> None:
    with _lock:
        _cache["at"] = 0.0


def summary() -> dict:
    used = used_bytes()
    limit = config.STORAGE_LIMIT_BYTES
    return {
        "usedBytes": used,
        "limitBytes": limit,
        "freeBytes": max(limit - used, 0),
        "full": used >= limit,
    }
