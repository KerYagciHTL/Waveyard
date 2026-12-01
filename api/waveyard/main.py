import json
import logging
import threading
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from . import config, db, importer, navidrome, sources, storage, users

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("waveyard")
# The playlist owner check polls Navidrome every few seconds; keep request logs out.
logging.getLogger("httpx").setLevel(logging.WARNING)

app = FastAPI(title="Waveyard API", docs_url=None, redoc_url=None, openapi_url=None)

_token_cache: dict[str, tuple[float, dict]] = {}
_token_lock = threading.Lock()


def require_user(x_nd_authorization: str = Header(default="")) -> dict:
    token = x_nd_authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(401, "not authenticated")
    with _token_lock:
        cached = _token_cache.get(token)
        if cached and time.time() - cached[0] < 60:
            return {**cached[1], "_token": token}
    try:
        user = navidrome.current_user(token)
    except navidrome.NavidromeError as exc:
        raise HTTPException(401, str(exc))
    account = users.get(user["id"])
    if account is None and user.get("isAdmin") and user["userName"] != config.SYSTEM_USERNAME:
        # Single-user install from before accounts existed: its admin becomes the Waveyard admin.
        try:
            account = users.adopt(user, token)
        except (navidrome.NavidromeError, users.UserError) as exc:
            log.exception("could not set up accounts")
            raise HTTPException(503, f"account setup failed: {exc}")
    if account is None:
        raise HTTPException(403, "not a Waveyard account")
    user = {**user, "account": account}
    with _token_lock:
        _token_cache[token] = (time.time(), user)
    return {**user, "_token": token}


def require_admin(user: dict = Depends(require_user)) -> dict:
    if user["account"]["role"] != "admin":
        raise HTTPException(403, "admin only")
    return user


def _account(user: dict) -> dict:
    """Fresh copy of the account (limits change while the token cache is warm)."""
    return users.get(user["id"]) or user["account"]


class ImportRequest(BaseModel):
    url: str


class PasswordRequest(BaseModel):
    currentPassword: str
    newPassword: str


@app.on_event("startup")
def startup() -> None:
    # Runs before Navidrome starts (it waits for this API to be healthy), so the library
    # folders are in place when Navidrome scans them.
    users.migrate_layout()

    def bootstrap() -> None:
        if not navidrome.wait_until_ready():
            log.error("Navidrome did not become ready")
            return
        try:
            users.bootstrap()
        except Exception:
            log.exception("initial account setup failed")

    threading.Thread(target=bootstrap, daemon=True).start()
    importer.start()


@app.get("/waveyard/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/waveyard/api/me")
def me(user: dict = Depends(require_user)) -> dict:
    account = _account(user)
    return {
        "username": account["username"],
        "role": account["role"],
        "mustChangePassword": bool(account["must_change_password"]),
    }


@app.post("/waveyard/api/password")
def change_password(body: PasswordRequest, user: dict = Depends(require_user)) -> dict:
    new = body.newPassword
    if len(new) < config.MIN_PASSWORD_LENGTH:
        raise HTTPException(400, f"password must be at least {config.MIN_PASSWORD_LENGTH} characters")
    if new == body.currentPassword or new == config.ADMIN_INITIAL_PASSWORD:
        raise HTTPException(400, "new password must differ from the current one")
    # Accounts are regular Navidrome users without self-editing, so the system account sets
    # the password after the current one has been checked with a real login.
    if not navidrome.login(user["userName"], body.currentPassword):
        raise HTTPException(400, "wrong_current_password")
    try:
        users.set_password(user["id"], new)
    except (navidrome.NavidromeError, users.UserError) as exc:
        raise HTTPException(400, str(exc))
    users.set_must_change(user["id"], False)
    with _token_lock:
        _token_cache.clear()
    return {"ok": True}


class PreferencesRequest(BaseModel):
    playback: dict


PLAYBACK_KEYS = {"transitionType", "crossfadeDuration", "crossfadeStyle"}


def _prefs_key(user: dict) -> str:
    return f"preferences:{user['id']}"


@app.get("/waveyard/api/preferences")
def get_preferences(user: dict = Depends(require_user)) -> dict:
    """Player settings shared by all devices (crossfade etc.)."""
    raw = db.get_setting(_prefs_key(user))
    return json.loads(raw) if raw else {"playback": None}


@app.put("/waveyard/api/preferences")
def put_preferences(body: PreferencesRequest, user: dict = Depends(require_user)) -> dict:
    playback = {k: v for k, v in body.playback.items() if k in PLAYBACK_KEYS}
    if not all(isinstance(v, (str, int, float)) for v in playback.values()):
        raise HTTPException(400, "invalid preferences")
    data = {"playback": playback}
    db.set_setting(_prefs_key(user), json.dumps(data))
    return data


@app.get("/waveyard/api/storage")
def get_storage(user: dict = Depends(require_user)) -> dict:
    return storage.summary(_account(user))


@app.get("/waveyard/api/imports")
def get_imports(user: dict = Depends(require_user)) -> dict:
    return {"imports": importer.list_imports(user["id"]), "storage": storage.summary(_account(user))}


@app.post("/waveyard/api/imports")
def post_import(body: ImportRequest, user: dict = Depends(require_user)) -> dict:
    if storage.summary(_account(user))["full"]:
        raise HTTPException(507, "storage limit reached")
    try:
        return importer.create_import(body.url, user["id"])
    except sources.UnsupportedLink as exc:
        raise HTTPException(400, str(exc))


def _own_import(import_id: str, user: dict) -> dict:
    job = importer.get_import(import_id)
    if not job or job["ownerId"] != user["id"]:
        raise HTTPException(404, "import not found")
    return job


@app.post("/waveyard/api/imports/{import_id}/refresh")
def post_refresh(import_id: str, user: dict = Depends(require_user)) -> dict:
    _own_import(import_id, user)
    return importer.refresh_import(import_id)


@app.delete("/waveyard/api/imports/{import_id}")
def delete_import(import_id: str, deleteFiles: bool = True, user: dict = Depends(require_user)) -> dict:
    job = _own_import(import_id, user)
    if job["status"] in importer.ACTIVE:
        raise HTTPException(409, "import is still running")
    token = users.system_token()
    playlist = _navidrome_playlist_for(token, import_id)
    importer.delete_import(import_id, deleteFiles)
    if playlist:
        navidrome.delete_playlist(token, playlist["id"])
    return {"ok": True}


@app.get("/waveyard/api/playlists/{playlist_id}")
def playlist_import(playlist_id: str, user: dict = Depends(require_user)) -> dict:
    """Maps a Navidrome playlist id to the Waveyard import it came from (if any)."""
    playlist = navidrome.get_playlist(user["_token"], playlist_id)
    import_id = importer.import_id_from_path((playlist or {}).get("path"))
    job = importer.get_import(import_id) if import_id else None
    if job and job["ownerId"] != user["id"]:
        job = None
    return {"import": job}


def _navidrome_playlist_for(token: str, import_id: str) -> dict | None:
    for p in navidrome.list_playlists(token):
        if importer.import_id_from_path(p.get("path")) == import_id:
            return p
    return None


# --------------------------------------------------------------------------- admin


class CreateUserRequest(BaseModel):
    username: str
    password: str
    limitBytes: int


class UpdateUserRequest(BaseModel):
    limitBytes: int | None = None
    password: str | None = None


def _user_dto(account: dict) -> dict:
    return {
        "id": account["id"],
        "username": account["username"],
        "role": account["role"],
        "limitBytes": account["limit_bytes"],
        "usedBytes": storage.used_bytes(Path(account["music_dir"])),
        "imports": len(importer.list_imports(account["id"])),
        "mustChangePassword": bool(account["must_change_password"]),
        "createdAt": account["created_at"],
    }


def _users_response() -> dict:
    accounts = users.list_all()
    return {
        "users": [_user_dto(a) for a in accounts],
        "totalBytes": config.STORAGE_LIMIT_BYTES,
        "allocatedBytes": sum(a["limit_bytes"] for a in accounts),
        "usedBytes": storage.used_bytes(),
    }


def _user_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except users.UserError as exc:
        raise HTTPException(exc.status, str(exc))
    except navidrome.NavidromeError as exc:
        raise HTTPException(502, str(exc))
    finally:
        storage.invalidate()
        with _token_lock:
            _token_cache.clear()


@app.get("/waveyard/api/admin/users")
def admin_list_users(_admin: dict = Depends(require_admin)) -> dict:
    return _users_response()


@app.post("/waveyard/api/admin/users")
def admin_create_user(body: CreateUserRequest, _admin: dict = Depends(require_admin)) -> dict:
    _user_call(users.create, body.username, body.password, body.limitBytes)
    return _users_response()


@app.patch("/waveyard/api/admin/users/{user_id}")
def admin_update_user(
    user_id: str, body: UpdateUserRequest, _admin: dict = Depends(require_admin)
) -> dict:
    _user_call(users.update, user_id, limit_bytes=body.limitBytes, password=body.password)
    return _users_response()


@app.delete("/waveyard/api/admin/users/{user_id}")
def admin_delete_user(user_id: str, _admin: dict = Depends(require_admin)) -> dict:
    if importer.has_active(user_id):
        raise HTTPException(409, "import_running")
    _user_call(users.delete, user_id)
    return _users_response()
