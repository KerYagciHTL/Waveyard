"""Import jobs: resolve a link, download missing tracks within the quota, write an .m3u playlist.

Navidrome picks the .m3u up automatically and shows it as a normal playlist. Re-running a job
("refresh") re-reads the source, downloads new tracks and rewrites the .m3u snapshot.
"""

import logging
import os
import queue
import secrets
import threading
import time
from pathlib import Path

from . import config, db, navidrome, sources, storage, users

log = logging.getLogger("waveyard.importer")

ACTIVE = ("queued", "resolving", "downloading")

_jobs: "queue.Queue[str]" = queue.Queue()


def playlist_dir(user: dict) -> Path:
    return Path(user["music_dir"]) / config.PLAYLIST_DIR_NAME


def m3u_path(user: dict, import_id: str) -> Path:
    return playlist_dir(user) / f"waveyard-{import_id}.m3u"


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
        "ownerId": row["owner_id"],
    }


def list_imports(owner_id: str) -> list[dict]:
    with db.tx() as c:
        rows = c.execute(
            "SELECT * FROM imports WHERE owner_id = ? ORDER BY created_at DESC", (owner_id,)
        ).fetchall()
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


def has_active(owner_id: str) -> bool:
    return any(i["status"] in ACTIVE for i in list_imports(owner_id))


def create_import(url: str, owner_id: str) -> dict:
    source, normalized = sources.classify(url)
    with db.tx() as c:
        existing = c.execute(
            "SELECT id FROM imports WHERE url = ? AND owner_id = ?", (normalized, owner_id)
        ).fetchone()
    if existing:
        return refresh_import(existing["id"])
    import_id = secrets.token_hex(6)
    ts = db.now()
    with db.tx() as c:
        c.execute(
            "INSERT INTO imports (id, source, url, name, status, created_at, updated_at, owner_id) "
            "VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)",
            (import_id, source, normalized, normalized, ts, ts, owner_id),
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
    job = get_import(import_id)
    if not job:
        return
    owner = job["ownerId"]
    with db.tx() as c:
        c.execute("DELETE FROM import_tracks WHERE import_id = ?", (import_id,))
        c.execute("DELETE FROM imports WHERE id = ?", (import_id,))
        # Songs of this account that no other import of the same account uses.
        orphans = c.execute(
            "SELECT t.source, t.source_id, t.path FROM tracks t WHERE t.owner_id = ? AND NOT EXISTS ("
            "SELECT 1 FROM import_tracks it JOIN imports i ON i.id = it.import_id "
            "WHERE i.owner_id = t.owner_id AND it.source = t.source AND it.source_id = t.source_id)",
            (owner,),
        ).fetchall()
        if delete_files:
            for o in orphans:
                c.execute(
                    "DELETE FROM tracks WHERE owner_id = ? AND source = ? AND source_id = ?",
                    (owner, o["source"], o["source_id"]),
                )
    user = users.get(owner)
    if user:
        m3u_path(user, import_id).unlink(missing_ok=True)
    if delete_files:
        for o in orphans:
            _remove_file(Path(o["path"]))
    storage.invalidate()


def _remove_file(path: Path) -> None:
    stop = {config.MUSIC_DIR, config.MAIN_DIR, config.USERS_DIR}
    try:
        path.unlink(missing_ok=True)
        parent = path.parent
        while (
            parent not in stop
            and parent.parent != config.USERS_DIR
            and parent.is_dir()
            and not any(parent.iterdir())
        ):
            parent.rmdir()
            parent = parent.parent
    except OSError as exc:
        log.warning("could not remove %s: %s", path, exc)


def _known_track(owner: str, source: str, source_id: str) -> Path | None:
    with db.tx() as c:
        row = c.execute(
            "SELECT path FROM tracks WHERE owner_id = ? AND source = ? AND source_id = ?",
            (owner, source, source_id),
        ).fetchone()
    if row and Path(row["path"]).exists():
        return Path(row["path"])
    return None


def _write_m3u(user: dict, import_id: str, name: str, paths: list[Path]) -> None:
    folder = playlist_dir(user)
    folder.mkdir(parents=True, exist_ok=True)
    lines = ["#EXTM3U", f"#PLAYLIST:{name}"]
    for p in paths:
        lines.append(os.path.relpath(p, folder))
    target = m3u_path(user, import_id)
    tmp = target.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(target)


def _run(import_id: str) -> None:
    job = get_import(import_id)
    if not job:
        return
    owner = job["ownerId"]
    user = users.get(owner)
    if not user:
        _update(import_id, status="failed", error="account not found")
        return
    user_dir = Path(user["music_dir"])
    source = job["source"]
    # Counters start over (a job interrupted by a restart runs again from the top).
    _update(import_id, status="resolving", error=None, done=0, failed=0)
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
        path = _known_track(owner, source, entry.source_id)
        if path is None:
            if _over_limit(user):
                status = "quota"
                break
            try:
                path = sources.download(source, entry, user_dir)
            except Exception as exc:  # one broken track must not stop the playlist
                log.warning("download failed for %s: %s", entry.title, exc)
                path = None
            if path is None or not path.exists():
                failed += 1
                _update(import_id, failed=failed)
                continue
            size = path.stat().st_size
            storage.invalidate()
            if _over_limit(user, strict=True):
                _remove_file(path)
                storage.invalidate()
                status = "quota"
                break
            with db.tx() as c:
                c.execute(
                    "INSERT OR REPLACE INTO tracks (owner_id, source, source_id, path, size) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (owner, source, entry.source_id, str(path), size),
                )
        paths.append(path)
        done += 1
        _update(import_id, done=done)
        if done % 10 == 0:
            _write_m3u(user, import_id, resolved.name, paths)

    _write_m3u(user, import_id, resolved.name, paths)
    if status == "done" and failed:
        status = "partial"
    _update(import_id, status=status, synced_at=db.now())
    log.info("import %s finished: %s (%d ok, %d failed)", import_id, status, done, failed)


def _over_limit(user: dict, strict: bool = False) -> bool:
    """strict: after a download, only a real overshoot counts (the last song may fill it)."""
    used = storage.used_bytes(Path(user["music_dir"]), max_age=0)
    total = storage.used_bytes(max_age=0)
    if strict:
        return used > user["limit_bytes"] or total > config.STORAGE_LIMIT_BYTES
    return used >= user["limit_bytes"] or total >= config.STORAGE_LIMIT_BYTES


def claim_playlists() -> None:
    """Navidrome gives every .m3u playlist to its (only) admin, the hidden system account.
    Hand each imported playlist to the account that imported it."""
    if not users.has_system():
        return
    token = users.system_token()
    owners = {}
    with db.tx() as c:
        for row in c.execute("SELECT id, owner_id FROM imports"):
            owners[row["id"]] = row["owner_id"]
    by_import: dict[str, list[dict]] = {}
    for playlist in navidrome.list_playlists(token):
        import_id = import_id_from_path(playlist.get("path"))
        if import_id:
            by_import.setdefault(import_id, []).append(playlist)
    for import_id, group in by_import.items():
        # A moved .m3u (e.g. by the single-user -> accounts migration) becomes a second
        # playlist in Navidrome; drop the copy whose file is gone once the new one exists.
        if len(group) > 1:
            stale = [p for p in group if not Path(p["path"]).exists()]
            if len(stale) < len(group):
                for playlist in stale:
                    navidrome.delete_playlist(token, playlist["id"])
                    log.info("removed stale playlist %s (%s)", playlist.get("name"), playlist["path"])
                    group.remove(playlist)
        owner = owners.get(import_id)
        for playlist in group:
            _hand_over(token, playlist, owner)


def _hand_over(token: str, playlist: dict, owner: str | None) -> None:
    if not owner or playlist.get("ownerId") == owner:
        return
    try:
        navidrome.set_playlist_owner(token, playlist["id"], owner)
        log.info("playlist %s now belongs to %s", playlist.get("name"), owner)
    except navidrome.NavidromeError as exc:
        log.warning("could not hand over playlist %s: %s", playlist.get("name"), exc)


def _claimer() -> None:
    while True:
        try:
            claim_playlists()
        except Exception as exc:
            log.warning("playlist ownership check failed: %s", exc)
        time.sleep(5)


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
    threading.Thread(target=_claimer, name="playlist-owner", daemon=True).start()
