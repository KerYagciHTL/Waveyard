import json
import logging
import threading
import time

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from . import config, db, importer, navidrome, sources, storage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("waveyard")

MUST_CHANGE = "must_change_password"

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
    with _token_lock:
        _token_cache[token] = (time.time(), user)
    return {**user, "_token": token}


class ImportRequest(BaseModel):
    url: str


class PasswordRequest(BaseModel):
    currentPassword: str
    newPassword: str


@app.on_event("startup")
def startup() -> None:
    config.MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    config.PLAYLIST_DIR.mkdir(parents=True, exist_ok=True)

    def bootstrap() -> None:
        if not navidrome.wait_until_ready():
            log.error("Navidrome did not become ready")
            return
        if navidrome.create_first_admin(config.ADMIN_USERNAME, config.ADMIN_INITIAL_PASSWORD):
            db.set_setting(MUST_CHANGE, "1")

    threading.Thread(target=bootstrap, daemon=True).start()
    importer.start()


@app.get("/waveyard/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/waveyard/api/me")
def me(user: dict = Depends(require_user)) -> dict:
    return {
        "username": user["userName"],
        "mustChangePassword": db.get_setting(MUST_CHANGE) == "1",
    }


@app.post("/waveyard/api/password")
def change_password(body: PasswordRequest, user: dict = Depends(require_user)) -> dict:
    new = body.newPassword
    if len(new) < config.MIN_PASSWORD_LENGTH:
        raise HTTPException(400, f"password must be at least {config.MIN_PASSWORD_LENGTH} characters")
    if new == body.currentPassword or new == config.ADMIN_INITIAL_PASSWORD:
        raise HTTPException(400, "new password must differ from the current one")
    try:
        navidrome.change_password(user["_token"], user, body.currentPassword, new)
    except navidrome.NavidromeError as exc:
        if "passwordDoesNotMatch" in str(exc):
            raise HTTPException(400, "wrong_current_password")
        raise HTTPException(400, str(exc))
    db.set_setting(MUST_CHANGE, "0")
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


class DebugRequest(BaseModel):
    lines: list[str]


@app.post("/waveyard/api/debug/ios")
def post_debug(body: DebugRequest, _user: dict = Depends(require_user)) -> dict:
    """Temporary: collects iOS playback diagnostics in /data/ios-debug.log (max ~1 MB)."""
    path = config.DATA_DIR / "ios-debug.log"
    if path.exists() and path.stat().st_size > 1_000_000:
        path.unlink()
    with path.open("a", encoding="utf-8") as f:
        for line in body.lines[:50]:
            f.write(line[:500].replace("\n", " ") + "\n")
    return {"ok": True}


@app.get("/waveyard/api/storage")
def get_storage(_user: dict = Depends(require_user)) -> dict:
    return storage.summary()


@app.get("/waveyard/api/imports")
def get_imports(_user: dict = Depends(require_user)) -> dict:
    return {"imports": importer.list_imports(), "storage": storage.summary()}


@app.post("/waveyard/api/imports")
def post_import(body: ImportRequest, _user: dict = Depends(require_user)) -> dict:
    if storage.summary()["full"]:
        raise HTTPException(507, "storage limit reached")
    try:
        return importer.create_import(body.url)
    except sources.UnsupportedLink as exc:
        raise HTTPException(400, str(exc))


@app.post("/waveyard/api/imports/{import_id}/refresh")
def post_refresh(import_id: str, _user: dict = Depends(require_user)) -> dict:
    try:
        return importer.refresh_import(import_id)
    except KeyError:
        raise HTTPException(404, "import not found")


@app.delete("/waveyard/api/imports/{import_id}")
def delete_import(import_id: str, deleteFiles: bool = True, user: dict = Depends(require_user)) -> dict:
    job = importer.get_import(import_id)
    if not job:
        raise HTTPException(404, "import not found")
    if job["status"] in importer.ACTIVE:
        raise HTTPException(409, "import is still running")
    playlist = _navidrome_playlist_for(user["_token"], import_id)
    importer.delete_import(import_id, deleteFiles)
    if playlist:
        navidrome.delete_playlist(user["_token"], playlist["id"])
    return {"ok": True}


@app.get("/waveyard/api/playlists/{playlist_id}")
def playlist_import(playlist_id: str, user: dict = Depends(require_user)) -> dict:
    """Maps a Navidrome playlist id to the Waveyard import it came from (if any)."""
    playlist = navidrome.get_playlist(user["_token"], playlist_id)
    import_id = importer.import_id_from_path((playlist or {}).get("path"))
    job = importer.get_import(import_id) if import_id else None
    return {"import": job}


def _navidrome_playlist_for(token: str, import_id: str) -> dict | None:
    for p in navidrome.list_playlists(token):
        if importer.import_id_from_path(p.get("path")) == import_id:
            return p
    return None
