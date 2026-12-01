"""Minimal client for the Navidrome native API (the same API the web player uses)."""

import base64
import json
import logging
import time

import httpx

from . import config

log = logging.getLogger("waveyard.navidrome")

HEADER = "x-nd-authorization"


class NavidromeError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _client() -> httpx.Client:
    return httpx.Client(base_url=config.NAVIDROME_URL, timeout=20)


def _auth(token: str) -> dict:
    return {HEADER: f"Bearer {token}"}


def token_claims(token: str) -> dict:
    """Read (not verify) the JWT payload. Verification happens by asking Navidrome."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:
        return {}


def wait_until_ready(timeout: float = 120) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with _client() as c:
                if c.get("/ping").status_code == 200:
                    return True
        except httpx.HTTPError:
            pass
        time.sleep(2)
    return False


def create_first_admin(username: str, password: str) -> bool:
    """Creates the initial admin. Navidrome only allows this while no user exists."""
    with _client() as c:
        r = c.post("/auth/createAdmin", json={"username": username, "password": password})
    if r.status_code == 200:
        log.info("created initial user %s", username)
        return True
    log.info("initial user not created (status %s): a user already exists", r.status_code)
    return False


def current_user(token: str) -> dict:
    uid = token_claims(token).get("uid")
    if not uid:
        raise NavidromeError(401, "invalid token")
    with _client() as c:
        r = c.get(f"/api/user/{uid}", headers=_auth(token))
    if r.status_code != 200:
        raise NavidromeError(401, "not authenticated")
    return r.json()


def get_playlist(token: str, playlist_id: str) -> dict | None:
    with _client() as c:
        r = c.get(f"/api/playlist/{playlist_id}", headers=_auth(token))
    return r.json() if r.status_code == 200 else None


def list_playlists(token: str) -> list[dict]:
    with _client() as c:
        r = c.get("/api/playlist", params={"_start": 0, "_end": 1000}, headers=_auth(token))
    return r.json() if r.status_code == 200 else []


def delete_playlist(token: str, playlist_id: str) -> None:
    with _client() as c:
        c.delete(f"/api/playlist/{playlist_id}", headers=_auth(token))


def login(username: str, password: str) -> str | None:
    """Returns a session token, or None when the credentials are wrong."""
    with _client() as c:
        r = c.post("/auth/login", json={"username": username, "password": password})
    return r.json().get("token") if r.status_code == 200 else None


def _error(r: httpx.Response, fallback: str) -> NavidromeError:
    message = fallback
    try:
        errors = r.json().get("errors") or {}
        if errors:
            message = "; ".join(f"{k}: {v}" for k, v in errors.items())
    except Exception:
        if r.text:
            message = r.text.strip()[:200]
    return NavidromeError(r.status_code, message)


def request(token: str, method: str, path: str, **kwargs) -> httpx.Response:
    with _client() as c:
        return c.request(method, path, headers=_auth(token), **kwargs)


def create_user(token: str, username: str, password: str, is_admin: bool = False) -> str:
    body = {"userName": username, "name": username, "email": "", "password": password, "isAdmin": is_admin}
    r = request(token, "POST", "/api/user", json=body)
    if r.status_code != 200:
        raise _error(r, "could not create user")
    return r.json()["id"]


def update_user(token: str, user: dict, **changes) -> None:
    """Admin update of another user (no current password needed)."""
    body = {
        "id": user["id"],
        "userName": user["userName"],
        "name": user.get("name") or user["userName"],
        "email": user.get("email") or "",
        "isAdmin": user.get("isAdmin", False),
        **changes,
    }
    r = request(token, "PUT", f"/api/user/{user['id']}", json=body)
    if r.status_code != 200:
        raise _error(r, "could not update user")


def get_user(token: str, user_id: str) -> dict | None:
    r = request(token, "GET", f"/api/user/{user_id}")
    return r.json() if r.status_code == 200 else None


def delete_user(token: str, user_id: str) -> None:
    r = request(token, "DELETE", f"/api/user/{user_id}")
    if r.status_code not in (200, 404):
        raise _error(r, "could not delete user")


def create_library(token: str, name: str, path: str) -> int:
    body = {"name": name, "path": path, "defaultNewUsers": False}
    r = request(token, "POST", "/api/library", json=body)
    if r.status_code != 200:
        raise _error(r, "could not create library")
    return int(r.json()["id"])


def delete_library(token: str, library_id: int) -> None:
    r = request(token, "DELETE", f"/api/library/{library_id}")
    if r.status_code not in (200, 404):
        raise _error(r, "could not delete library")


def set_user_libraries(token: str, user_id: str, library_ids: list[int]) -> None:
    r = request(token, "PUT", f"/api/user/{user_id}/library", json={"libraryIds": library_ids})
    if r.status_code != 200:
        raise _error(r, "could not assign library")


def set_playlist_owner(token: str, playlist_id: str, owner_id: str) -> None:
    r = request(token, "PUT", f"/api/playlist/{playlist_id}", json={"ownerId": owner_id})
    if r.status_code != 200:
        raise _error(r, "could not change playlist owner")
