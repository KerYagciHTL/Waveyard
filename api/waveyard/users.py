"""Accounts: one Waveyard admin plus any number of users, each with an own library and limit.

Navidrome admins always see every library, so every Waveyard account (including the Waveyard
admin) is a regular Navidrome user with access to exactly one library. A hidden Navidrome admin
("system") owned by this API creates users and libraries and hands playlists to their owners.
"""

import json
import logging
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

from . import config, db, navidrome

log = logging.getLogger("waveyard.users")

SYSTEM_KEY = "system_account"
LEGACY_MUST_CHANGE = "must_change_password"
DEFAULT_LIBRARY_ID = 1
USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$")

_system_lock = threading.Lock()
_system_token: dict = {"token": None, "at": 0.0}


class UserError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


# --------------------------------------------------------------------------- folder layout


def migrate_layout() -> None:
    """Single-user installs kept the library directly in the music folder. Move it into
    MAIN_DIR (Navidrome's default library). Runs before Navidrome starts."""
    config.MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    config.USERS_DIR.mkdir(parents=True, exist_ok=True)
    config.INCOMING_DIR.mkdir(parents=True, exist_ok=True)
    if config.MAIN_DIR.exists():
        return
    reserved = {config.MAIN_DIR.name, config.USERS_DIR.name, config.INCOMING_DIR.name, ".incoming", "lost+found"}
    old = [p for p in config.MUSIC_DIR.iterdir() if p.name not in reserved]
    config.MAIN_DIR.mkdir()
    for p in old:
        p.rename(config.MAIN_DIR / p.name)
    if old:
        prefix = str(config.MUSIC_DIR) + "/"
        with db.tx() as c:
            rows = c.execute("SELECT rowid, path FROM tracks").fetchall()
            for row in rows:
                if row["path"].startswith(prefix):
                    rel = row["path"][len(prefix) :]
                    c.execute(
                        "UPDATE tracks SET path = ? WHERE rowid = ?",
                        (str(config.MAIN_DIR / rel), row["rowid"]),
                    )
        log.info("moved %d entries of the single-user library into %s", len(old), config.MAIN_DIR)


# --------------------------------------------------------------------------- system account


def _system_account() -> dict | None:
    raw = db.get_setting(SYSTEM_KEY)
    return json.loads(raw) if raw else None


def has_system() -> bool:
    return _system_account() is not None


def system_token(force: bool = False) -> str:
    account = _system_account()
    if not account:
        raise UserError(503, "Waveyard is not set up yet")
    with _system_lock:
        # Navidrome sessions last 48h; renew well before that.
        if force or not _system_token["token"] or time.time() - _system_token["at"] > 6 * 3600:
            token = navidrome.login(account["username"], account["password"])
            if not token:
                raise UserError(503, "system account login failed")
            _system_token.update(token=token, at=time.time())
        return _system_token["token"]


def _save_system(user_id: str, password: str) -> None:
    db.set_setting(
        SYSTEM_KEY,
        json.dumps({"id": user_id, "username": config.SYSTEM_USERNAME, "password": password}),
    )


def bootstrap() -> None:
    """Fresh install: create the system admin, then the Waveyard admin account."""
    password = secrets.token_urlsafe(32)
    if not navidrome.create_first_admin(config.SYSTEM_USERNAME, password):
        return  # existing install; adopt() runs at the next login of its admin
    token = navidrome.login(config.SYSTEM_USERNAME, password)
    claims = navidrome.token_claims(token or "")
    _save_system(claims.get("uid", ""), password)
    user_id = navidrome.create_user(
        system_token(), config.ADMIN_USERNAME, config.ADMIN_INITIAL_PASSWORD
    )
    _register(user_id, config.ADMIN_USERNAME, "admin", DEFAULT_LIBRARY_ID, config.MAIN_DIR,
              config.STORAGE_LIMIT_BYTES, must_change=True)
    navidrome.set_user_libraries(system_token(), user_id, [DEFAULT_LIBRARY_ID])
    log.info("created admin account %s", config.ADMIN_USERNAME)


def adopt(nd_user: dict, token: str) -> dict:
    """Single-user install: its Navidrome admin becomes the Waveyard admin and a regular
    Navidrome user, and the system admin takes over Navidrome administration."""
    with _system_lock:
        if not _system_account():
            password = secrets.token_urlsafe(32)
            system_id = navidrome.create_user(token, config.SYSTEM_USERNAME, password, is_admin=True)
            _save_system(system_id, password)
    sys_token = system_token(force=True)
    if not get(nd_user["id"]):
        must_change = db.get_setting(LEGACY_MUST_CHANGE) == "1"
        _register(nd_user["id"], nd_user["userName"], "admin", DEFAULT_LIBRARY_ID,
                  config.MAIN_DIR, config.STORAGE_LIMIT_BYTES, must_change=must_change)
        with db.tx() as c:
            c.execute("UPDATE imports SET owner_id = ? WHERE owner_id = ''", (nd_user["id"],))
            c.execute("UPDATE tracks SET owner_id = ? WHERE owner_id = ''", (nd_user["id"],))
    navidrome.update_user(sys_token, nd_user, isAdmin=False)
    navidrome.set_user_libraries(sys_token, nd_user["id"], [DEFAULT_LIBRARY_ID])
    log.info("%s is now the Waveyard admin", nd_user["userName"])
    return get(nd_user["id"])


# --------------------------------------------------------------------------- accounts


def _register(user_id, username, role, library_id, music_dir, limit_bytes, must_change) -> None:
    with db.tx() as c:
        c.execute(
            "INSERT INTO users (id, username, role, library_id, music_dir, limit_bytes, "
            "must_change_password, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, username, role, library_id, str(music_dir), int(limit_bytes),
             1 if must_change else 0, db.now()),
        )


def get(user_id: str) -> dict | None:
    with db.tx() as c:
        row = c.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def list_all() -> list[dict]:
    with db.tx() as c:
        rows = c.execute("SELECT * FROM users ORDER BY role = 'admin' DESC, created_at").fetchall()
    return [dict(r) for r in rows]


def allocated_bytes(exclude: str | None = None) -> int:
    return sum(u["limit_bytes"] for u in list_all() if u["id"] != exclude)


def _check_limit(limit_bytes: int, exclude: str | None = None) -> None:
    if limit_bytes < 0:
        raise UserError(400, "invalid_limit")
    if allocated_bytes(exclude) + limit_bytes > config.STORAGE_LIMIT_BYTES:
        raise UserError(400, "limit_exceeds_total")


def set_must_change(user_id: str, value: bool) -> None:
    with db.tx() as c:
        c.execute("UPDATE users SET must_change_password = ? WHERE id = ?", (1 if value else 0, user_id))


def create(username: str, password: str, limit_bytes: int) -> dict:
    username = username.strip()
    if not USERNAME_RE.match(username) or username.lower() == config.SYSTEM_USERNAME:
        raise UserError(400, "invalid_username")
    if len(password) < config.MIN_PASSWORD_LENGTH:
        raise UserError(400, "password_too_short")
    if any(u["username"].lower() == username.lower() for u in list_all()):
        raise UserError(409, "username_taken")
    _check_limit(limit_bytes)

    token = system_token()
    try:
        user_id = navidrome.create_user(token, username, password)
    except navidrome.NavidromeError as exc:
        raise UserError(409 if "unique" in str(exc) else 400, str(exc))
    music_dir = config.USERS_DIR / user_id
    library_id = None
    try:
        music_dir.mkdir(parents=True, exist_ok=True)
        (music_dir / config.PLAYLIST_DIR_NAME).mkdir(exist_ok=True)
        library_id = navidrome.create_library(token, username, str(music_dir))
        navidrome.set_user_libraries(token, user_id, [library_id])
        _register(user_id, username, "user", library_id, music_dir, limit_bytes, must_change=True)
    except Exception:
        # Roll back so a retry with the same name works.
        if library_id is not None:
            navidrome.delete_library(token, library_id)
        navidrome.delete_user(token, user_id)
        shutil.rmtree(music_dir, ignore_errors=True)
        raise
    log.info("created user %s with %d bytes", username, limit_bytes)
    return get(user_id)


def update(user_id: str, limit_bytes: int | None = None, password: str | None = None) -> dict:
    user = get(user_id)
    if not user:
        raise UserError(404, "user not found")
    if limit_bytes is not None:
        _check_limit(limit_bytes, exclude=user_id)
        with db.tx() as c:
            c.execute("UPDATE users SET limit_bytes = ? WHERE id = ?", (int(limit_bytes), user_id))
    if password is not None:
        if len(password) < config.MIN_PASSWORD_LENGTH:
            raise UserError(400, "password_too_short")
        set_password(user_id, password)
        if user["role"] != "admin":
            set_must_change(user_id, True)
    return get(user_id)


def set_password(user_id: str, password: str) -> None:
    token = system_token()
    nd_user = navidrome.get_user(token, user_id)
    if not nd_user:
        raise UserError(404, "user not found")
    navidrome.update_user(token, nd_user, password=password)


def delete(user_id: str) -> None:
    """Removes the account, its library, playlists and every downloaded file."""
    user = get(user_id)
    if not user:
        raise UserError(404, "user not found")
    if user["role"] == "admin":
        raise UserError(400, "cannot_delete_admin")
    token = system_token()
    for playlist in navidrome.list_playlists(token):
        if playlist.get("ownerId") == user_id:
            navidrome.request(token, "DELETE", f"/api/playlist/{playlist['id']}")
    navidrome.delete_user(token, user_id)
    navidrome.delete_library(token, user["library_id"])
    with db.tx() as c:
        c.execute(
            "DELETE FROM import_tracks WHERE import_id IN (SELECT id FROM imports WHERE owner_id = ?)",
            (user_id,),
        )
        c.execute("DELETE FROM imports WHERE owner_id = ?", (user_id,))
        c.execute("DELETE FROM tracks WHERE owner_id = ?", (user_id,))
        c.execute("DELETE FROM settings WHERE key = ?", (f"preferences:{user_id}",))
        c.execute("DELETE FROM users WHERE id = ?", (user_id,))
    music_dir = Path(user["music_dir"])
    if music_dir.parent == config.USERS_DIR:
        shutil.rmtree(music_dir, ignore_errors=True)
    log.info("deleted user %s", user["username"])
