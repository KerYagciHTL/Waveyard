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


def change_password(token: str, user: dict, current: str, new: str) -> None:
    body = {
        "id": user["id"],
        "userName": user["userName"],
        "name": user.get("name") or user["userName"],
        "email": user.get("email") or "",
        "isAdmin": user.get("isAdmin", False),
        "currentPassword": current,
        "password": new,
    }
    with _client() as c:
        r = c.put(f"/api/user/{user['id']}", headers=_auth(token), json=body)
    if r.status_code != 200:
        message = "password change failed"
        try:
            errors = r.json().get("errors") or {}
            if errors:
                message = "; ".join(f"{k}: {v}" for k, v in errors.items())
        except Exception:
            pass
        raise NavidromeError(r.status_code, message)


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
