import os
from pathlib import Path


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


MUSIC_DIR = Path(_env("WAVEYARD_MUSIC_DIR", "/music"))
DATA_DIR = Path(_env("WAVEYARD_DATA_DIR", "/data"))
PLAYLIST_DIR_NAME = _env("WAVEYARD_PLAYLIST_DIR", "_playlists")

# Every account has its own Navidrome library (= its own folder). The first account uses
# Navidrome's default library in MAIN_DIR, every further account gets USERS_DIR/<user id>.
MAIN_DIR = MUSIC_DIR / "main"
USERS_DIR = MUSIC_DIR / "users"
# Downloads land here first and are moved into the owner's folder when complete. No leading
# dot: spotDL strips it from output paths.
INCOMING_DIR = MUSIC_DIR / "incoming"

NAVIDROME_URL = _env("NAVIDROME_URL", "http://navidrome:4533").rstrip("/")

ADMIN_USERNAME = _env("WAVEYARD_USERNAME", "admin")
ADMIN_INITIAL_PASSWORD = _env("WAVEYARD_INITIAL_PASSWORD", "changeme")
# Hidden Navidrome admin the API uses for user and library management. The Waveyard accounts
# are regular Navidrome users, because Navidrome admins always see every library.
SYSTEM_USERNAME = "waveyard-system"

STORAGE_LIMIT_BYTES = int(float(_env("WAVEYARD_STORAGE_LIMIT_GB", "10")) * 1024**3)

SPOTIFY_CLIENT_ID = _env("SPOTIFY_CLIENT_ID", "5f573c9620494bae87890c0f08a60293")
SPOTIFY_CLIENT_SECRET = _env("SPOTIFY_CLIENT_SECRET", "212476d9b0f3472eaa762d90b19b0ba8")

MAX_PLAYLIST_TRACKS = int(_env("WAVEYARD_MAX_PLAYLIST_TRACKS", "1000"))
MIN_PASSWORD_LENGTH = 8
