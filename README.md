# Waveyard

**Your own Spotify-like music server, self-hosted in Docker.**
Import your Spotify and YouTube playlists, stream them with crossfade on your PC and phone, and keep your library inside a size limit you choose.

Waveyard does not reinvent the wheel. It combines proven open-source projects and adds the missing pieces:

| Part | What it does |
|------|--------------|
| [Navidrome](https://github.com/navidrome/navidrome) | Music server: library, playlists, streaming, Subsonic API for mobile apps |
| [Feishin](https://github.com/jeffvli/feishin) (web) | The player in your browser: Spotify-like UI, queue, crossfade, lyrics |
| Waveyard API | Imports playlists via [spotDL](https://github.com/spotDL/spotify-downloader) and [yt-dlp](https://github.com/yt-dlp/yt-dlp), enforces the storage limit, handles the first-login password change |
| Waveyard UI | A few additions built into Feishin: **Import page**, **storage meter**, **"Refresh" button** on imported playlists, **forced password change** |

## Features

- **One address, one login.** Player, import and mobile apps all live under one domain and use the same single account.
- **Forced password change** on first login. You configure a temporary password, the app makes you replace it.
- **Import from Spotify** (playlists, albums, tracks) and **YouTube / YouTube Music** (videos, playlists). Paste a link, done.
- **Cover art included.** Spotify imports get the official artwork, YouTube imports get the thumbnail cropped to a square.
- **Snapshot playlists with a "Refresh" button.** An import is a snapshot. Click *Refresh* on the playlist to pull in new songs from the original.
- **Storage limit** (default 10 GB) with a live meter in the sidebar. Imports stop cleanly when the limit is reached.
- **Crossfade and gapless playback**, smooth queue, media keys / lock-screen controls (Media Session API).
- **Works on desktop and mobile browsers**, and with any Subsonic app (Symfonium, Tempo, Amperfy, play:Sub, Substreamer, ...) for offline listening.
- English and German UI for the Waveyard parts, plus all of Feishin's languages.

## Screens

- **Sidebar:** `Import` entry + storage bar (`3.2 GB of 10 GB used`)
- **Import page:** paste a link, follow progress per playlist, refresh or delete imports
- **Playlist page:** `Refresh` button next to Play/Shuffle for imported playlists

## Quick start

Requirements: a Linux host with Docker and Docker Compose v2. About 2 GB RAM during the first build.

```bash
git clone https://github.com/KerYagciHTL/Waveyard.git
cd Waveyard
cp .env.example .env
nano .env            # at least set WAVEYARD_PUBLIC_URL, WAVEYARD_USERNAME, WAVEYARD_INITIAL_PASSWORD
docker compose up -d --build
```

The first build takes a few minutes, because the Feishin web player is built from source with the Waveyard additions.

Then open `WAVEYARD_PUBLIC_URL` (or `http://<server-ip>:4533` if you set `WAVEYARD_BIND=0.0.0.0`), log in with your username and the initial password, and choose your own password.

### Configuration (`.env`)

| Variable | Default | Meaning |
|----------|---------|---------|
| `WAVEYARD_PUBLIC_URL` | *(required)* | Public URL of your Waveyard, e.g. `https://music.example.com` |
| `WAVEYARD_USERNAME` | `admin` | The single account |
| `WAVEYARD_INITIAL_PASSWORD` | `changeme` | Temporary password, must be changed at first login |
| `WAVEYARD_STORAGE_LIMIT_GB` | `10` | Library size limit shown in the app and enforced on import |
| `WAVEYARD_MUSIC_DIR` | `./data/music` | Music library on the host |
| `WAVEYARD_DATA_DIR` | `./data` | Navidrome database and Waveyard state |
| `WAVEYARD_BIND` / `WAVEYARD_PORT` | `127.0.0.1` / `4533` | Where the web UI listens |
| `WAVEYARD_SERVER_NAME` | `Waveyard` | Name shown on the login screen |
| `WAVEYARD_LANGUAGE` | `en` | Default UI language (`de`, `fr`, ...) |
| `PUID` / `PGID` | `1000` | Owner of the music and data folders |
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | *(empty)* | Optional own [Spotify API app](https://developer.spotify.com/dashboard), recommended if you import a lot |
| `NAVIDROME_VERSION` / `FEISHIN_VERSION` | pinned | Upstream versions |

The account is created automatically on the very first start. Changing `WAVEYARD_USERNAME` or `WAVEYARD_INITIAL_PASSWORD` later has no effect.

### Optional: a hard size limit

The app limit stops imports, but nothing stops you from copying files into the music folder by hand. If you want the limit to be physical, put the library on a fixed-size volume:

```bash
sudo ./scripts/create-volume.sh /srv/waveyard/music.img /srv/waveyard/music 10752M 1000:1000
# then in .env: WAVEYARD_MUSIC_DIR=/srv/waveyard/music
```

The script creates an ext4 image of that size, mounts it and adds it to `/etc/fstab`. Make the image a bit larger than `WAVEYARD_STORAGE_LIMIT_GB`, because the filesystem needs some space itself.

## HTTPS / reverse proxy

Waveyard serves plain HTTP on one port. Put it behind whatever you already use. Everything (UI, `/rest` for mobile apps, `/api`, `/waveyard/api`) goes through that one port, so a single proxy rule is enough.

**Cloudflare Tunnel** (`/etc/cloudflared/config.yml`):

```yaml
ingress:
  - hostname: music.example.com
    service: http://127.0.0.1:4533
  - service: http_status:404
```

**Caddy:**

```
music.example.com {
    reverse_proxy 127.0.0.1:4533
}
```

**nginx:** a normal `proxy_pass http://127.0.0.1:4533;` with `proxy_buffering off;` for smooth streaming.

## Using it

### On a PC

Open your URL in any modern browser. Chrome and Edge let you *install* it as an app (address bar → install icon).

Crossfade is on by default (5 s). Change it under **Settings → Playback**.

### On a phone

- **Browser:** open the URL and use *Add to Home Screen*. Lock-screen controls work through the Media Session API.
- **Native apps (offline listening):** any Subsonic/OpenSubsonic client works. Server address = your URL, same username and password.
  - Android: [Symfonium](https://symfonium.app) (crossfade, offline), [Tempo](https://github.com/CappielloAntonio/tempo) (free)
  - iOS: [Amperfy](https://github.com/BLeeEZ/amperfy) (free), [play:Sub](https://michaelsapps.dev/playsub/), [Substreamer](https://substreamerapp.com)

### Importing

1. Click **Import** in the sidebar.
2. Paste a link:
   - `https://open.spotify.com/playlist/...` (also `/album/...` and `/track/...`)
   - `https://www.youtube.com/playlist?list=...`, `https://music.youtube.com/playlist?list=...`
   - `https://www.youtube.com/watch?v=...`, `https://youtu.be/...`
3. Watch the progress. The playlist appears in the sidebar after the first songs, and fills up as downloads finish.

Songs are stored as `Artist/Album/Title.m4a` with tags and cover art. A song that is in several playlists is only downloaded once.

**Refresh:** open an imported playlist and click **Refresh**, or use the refresh icon on the Import page. Waveyard re-reads the source, downloads new songs and updates the playlist to match the source again.

**Delete:** the trash icon on the Import page removes the playlist and every downloaded song that no other import uses, which frees up storage.

How it works: each import becomes an `.m3u` file in `<music>/_playlists/`, which Navidrome picks up as a normal playlist.

## Architecture

```
            browser / mobile app
                     │  https://music.example.com
                     ▼
        ┌──────────── web (nginx) ─────────────┐
        │  /              Feishin + Waveyard UI │
        │  /api /auth /rest  ──► navidrome:4533 │
        │  /waveyard/api     ──► api:8000       │
        └───────────────────────────────────────┘
   navidrome ── reads ──► music volume ◄── writes ── api (spotDL, yt-dlp, ffmpeg)
```

- `web/`: Dockerfile that clones Feishin at a pinned tag, copies `web/overlay/` on top, applies `web/patches/waveyard.patch` (a small patch that mounts the new components), builds it and serves it with nginx.
- `api/`: FastAPI service. It authenticates every request against Navidrome with the user's own session token, so there is no second login and no second password store.
- Navidrome's own web UI is not exposed. Waveyard is the only web UI.

### Updating

```bash
git pull
docker compose up -d --build
```

To move to a newer Feishin, set `FEISHIN_VERSION` and rebuild. If the patch does not apply anymore, the build fails early, and the patch is short enough to fix by hand.

## Development

```bash
# API
cd api && pip install -r requirements.txt
WAVEYARD_MUSIC_DIR=/tmp/music WAVEYARD_DATA_DIR=/tmp/wy NAVIDROME_URL=http://localhost:4533 \
  uvicorn waveyard.main:app --reload

# UI: work inside a Feishin checkout
git clone --branch v1.17.0 https://github.com/jeffvli/feishin && cd feishin
cp -r ../web/overlay/. . && git apply ../web/patches/waveyard.patch
pnpm install --ignore-scripts && npx vite dev --config web.vite.config.ts   # or: pnpm run build:web
# when done: git diff > ../web/patches/waveyard.patch, copy src/renderer/features/waveyard back to web/overlay
```

## Legal note

Waveyard is a tool for managing your own music library. Downloading copyrighted music may not be permitted where you live and may break the terms of service of Spotify or YouTube. You are responsible for what you import. Please support the artists you listen to.

## License

GPL-3.0, because the UI builds on [Feishin](https://github.com/jeffvli/feishin) (GPL-3.0). Navidrome is GPL-3.0, spotDL is MIT, yt-dlp is Unlicense.
