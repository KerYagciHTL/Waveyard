"""Import jobs: resolve a link, download missing tracks within the quota, write an .m3u playlist.

Navidrome picks the .m3u up automatically and shows it as a normal playlist. Re-running a job
("refresh") re-reads the source, downloads new tracks and rewrites the .m3u snapshot.
"""

import logging
import os
import queue
import secrets
import threading
from pathlib import Path

from . import config, db, sources, storage

log = logging.getLogger("waveyard.importer")

ACTIVE = ("queued", "resolving", "downloading")

_jobs: "queue.Queue[str]" = queue.Queue()


def m3u_path(import_id: str) -> Path:
    return config.PLAYLIST_DIR / f"waveyard-{import_id}.m3u"


def import_id_from_path(path: str | None) -> str | None:
    if not path:
        return None
    name = os.path.basename(path)
    if name.startswith("waveyard-") and name.endswith(".m3u"):
        return name[len("waveyard-") : -len(".m3u")]
    return None


def row_to_dict(row) -> dict:
    return {
        "id": row["id"],
        "source": row["source"],
        "url": row["url"],
        "name": row["name"],
        "status": row["status"],
        "total": row["total"],
        "done": row["done"],
        "failed": row["failed"],
        "error": row["error"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
        "syncedAt": row["synced_at"],
    }


def list_imports() -> list[dict]:
    with db.tx() as c:
        rows = c.execute("SELECT * FROM imports ORDER BY created_at DESC").fetchall()
    return [row_to_dict(r) for r in rows]


def get_import(import_id: str) -> dict | None:
    with db.tx() as c:
        row = c.execute("SELECT * FROM imports WHERE id = ?", (import_id,)).fetchone()
    return row_to_dict(row) if row else None


def _update(import_id: str, **fields) -> None:
    fields["updated_at"] = db.now()
    cols = ", ".join(f"{k} = ?" for k in fields)
    with db.tx() as c:
        c.execute(f"UPDATE imports SET {cols} WHERE id = ?", (*fields.values(), import_id))


def create_import(url: str) -> dict:
    source, normalized = sources.classify(url)
    with db.tx() as c:
        existing = c.execute("SELECT id FROM imports WHERE url = ?", (normalized,)).fetchone()
    if existing:
        return refresh_import(existing["id"])
    import_id = secrets.token_hex(6)
    ts = db.now()
    with db.tx() as c:
        c.execute(
            "INSERT INTO imports (id, source, url, name, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 'queued', ?, ?)",
            (import_id, source, normalized, normalized, ts, ts),
        )
    _jobs.put(import_id)
    return get_import(import_id)


def refresh_import(import_id: str) -> dict:
    current = get_import(import_id)
    if not current:
        raise KeyError(import_id)
    if current["status"] not in ACTIVE:
        _update(import_id, status="queued", error=None, done=0, failed=0)
        _jobs.put(import_id)
    return get_import(import_id)


def delete_import(import_id: str, delete_files: bool) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM import_tracks WHERE import_id = ?", (import_id,))
        c.execute("DELETE FROM imports WHERE id = ?", (import_id,))
        orphans = c.execute(
            "SELECT t.source, t.source_id, t.path FROM tracks t WHERE NOT EXISTS ("
            "SELECT 1 FROM import_tracks it WHERE it.source = t.source AND it.source_id = t.source_id)"
        ).fetchall()
        if delete_files:
            for o in orphans:
                c.execute(
                    "DELETE FROM tracks WHERE source = ? AND source_id = ?",
                    (o["source"], o["source_id"]),
                )
    m3u_path(import_id).unlink(missing_ok=True)
    if delete_files:
        for o in orphans:
            _remove_file(Path(o["path"]))
    storage.invalidate()


def _remove_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
        parent = path.parent
        while parent != config.MUSIC_DIR and parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
    except OSError as exc:
        log.warning("could not remove %s: %s", path, exc)


def _known_track(source: str, source_id: str) -> Path | None:
    with db.tx() as c:
        row = c.execute(
            "SELECT path FROM tracks WHERE source = ? AND source_id = ?", (source, source_id)
        ).fetchone()
    if row and Path(row["path"]).exists():
        return Path(row["path"])
    return None


def _write_m3u(import_id: str, name: str, paths: list[Path]) -> None:
    config.PLAYLIST_DIR.mkdir(parents=True, exist_ok=True)
    lines = ["#EXTM3U", f"#PLAYLIST:{name}"]
    for p in paths:
        lines.append(os.path.relpath(p, config.PLAYLIST_DIR))
    target = m3u_path(import_id)
    tmp = target.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(target)


def _run(import_id: str) -> None:
    job = get_import(import_id)
    if not job:
        return
    source = job["source"]
    _update(import_id, status="resolving", error=None)
    resolved = sources.resolve(source, job["url"])
    _update(import_id, name=resolved.name, total=len(resolved.entries), status="downloading")

    with db.tx() as c:
        c.execute("DELETE FROM import_tracks WHERE import_id = ?", (import_id,))
        c.executemany(
            "INSERT INTO import_tracks (import_id, position, source, source_id) VALUES (?, ?, ?, ?)",
            [(import_id, i, source, e.source_id) for i, e in enumerate(resolved.entries)],
        )

    paths: list[Path] = []
    done = failed = 0
    status = "done"
    for entry in resolved.entries:
        path = _known_track(source, entry.source_id)
        if path is None:
            if storage.used_bytes(max_age=0) >= config.STORAGE_LIMIT_BYTES:
                status = "quota"
                break
            try:
                path = sources.download(source, entry)
            except Exception as exc:  # one broken track must not stop the playlist
                log.warning("download failed for %s: %s", entry.title, exc)
                path = None
            if path is None or not path.exists():
                failed += 1
                _update(import_id, failed=failed)
                continue
            size = path.stat().st_size
            storage.invalidate()
            if storage.used_bytes(max_age=0) > config.STORAGE_LIMIT_BYTES:
                _remove_file(path)
                storage.invalidate()
                status = "quota"
                break
            with db.tx() as c:
                c.execute(
                    "INSERT OR REPLACE INTO tracks (source, source_id, path, size) VALUES (?, ?, ?, ?)",
                    (source, entry.source_id, str(path), size),
                )
        paths.append(path)
        done += 1
        _update(import_id, done=done)
        if done % 10 == 0:
            _write_m3u(import_id, resolved.name, paths)

    _write_m3u(import_id, resolved.name, paths)
    if status == "done" and failed:
        status = "partial"
    _update(import_id, status=status, synced_at=db.now())
    log.info("import %s finished: %s (%d ok, %d failed)", import_id, status, done, failed)


def _worker() -> None:
    while True:
        import_id = _jobs.get()
        try:
            _run(import_id)
        except Exception as exc:
            log.exception("import %s failed", import_id)
            _update(import_id, status="failed", error=str(exc)[:500])
        finally:
            storage.invalidate()


def start() -> None:
    # Jobs interrupted by a restart are re-queued.
    with db.tx() as c:
        rows = c.execute(
            "SELECT id FROM imports WHERE status IN (?, ?, ?) ORDER BY created_at",
            ACTIVE,
        ).fetchall()
    for r in rows:
        _jobs.put(r["id"])
    threading.Thread(target=_worker, name="importer", daemon=True).start()
