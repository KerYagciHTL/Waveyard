# Waveyard

**Your own Spotify-like music server, self-hosted in Docker.**
Import your Spotify and YouTube playlists, stream them with crossfade on your PC and phone, share the server with friends or family, and keep every library inside a size limit you choose.

Waveyard does not reinvent the wheel. It combines proven open-source projects and adds the missing pieces:

| Part | What it does |
|------|--------------|
| [Navidrome](https://github.com/navidrome/navidrome) | Music server: library, playlists, streaming, Subsonic API for mobile apps |
| [Feishin](https://github.com/jeffvli/feishin) (web) | The player in your browser: Spotify-like UI, queue, crossfade, lyrics |
| Waveyard API | Imports playlists via [spotDL](https://github.com/spotDL/spotify-downloader) and [yt-dlp](https://github.com/yt-dlp/yt-dlp), manages accounts, enforces the storage limits, handles the first-login password change |
| Waveyard UI | A few additions built into Feishin: **Import page**, **Users page**, **storage meter**, **"Refresh" button** on imported playlists, **forced password change** |

## Features

- **One address for everything.** Player, import and mobile apps all live under one domain and use the same login.
- **Multiple accounts.** The admin adds and deletes users and gives each one a storage limit. Every account has its own library and playlists and sees nothing of the others.
- **Forced password change** on first login. Every new account starts with a temporary password that has to be replaced.
- **Import from Spotify** (playlists, albums, tracks) and **YouTube / YouTube Music** (videos, playlists). Paste a link, done.
- **Cover art included.** Spotify imports get the official artwork, YouTube imports get the thumbnail cropped to a square.
- **Snapshot playlists with a "Refresh" button.** An import is a snapshot. Click *Refresh* on the playlist to pull in new songs from the original.
- **Storage limits** (default 10 GB in total, split between the accounts) with a live meter in the sidebar. Imports stop cleanly when an account's limit is reached.
- **Crossfade and gapless playback**, smooth queue, media keys / lock-screen controls (Media Session API).
- **Works on desktop and mobile browsers**, and with any Subsonic app (Symfonium, Tempo, Amperfy, play:Sub, Substreamer, ...) for offline listening.
- English and German UI for the Waveyard parts, plus all of Feishin's languages.

## Screens

- **Sidebar:** `Import` entry, `Users` entry for the admin, storage bar (`3.2 GB of 10 GB used`)
- **Import page:** paste a link, follow progress per playlist, refresh or delete imports
- **Users page (admin):** add and delete users, set their storage limits, reset passwords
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
| `WAVEYARD_USERNAME` | `admin` | The admin account, created on the first start |
| `WAVEYARD_INITIAL_PASSWORD` | `changeme` | Temporary admin password, must be changed at first login |
| `WAVEYARD_STORAGE_LIMIT_GB` | `10` | Total storage. The admin splits it between the accounts |
| `WAVEYARD_MUSIC_DIR` | `./data/music` | Music library on the host |
| `WAVEYARD_DATA_DIR` | `./data` | Navidrome database and Waveyard state |
| `WAVEYARD_BIND` / `WAVEYARD_PORT` | `127.0.0.1` / `4533` | Where the web UI listens |
| `WAVEYARD_SERVER_NAME` | `Waveyard` | Name shown on the login screen |
| `WAVEYARD_LANGUAGE` | `en` | Default UI language (`de`, `fr`, ...) |
| `PUID` / `PGID` | `1000` | Owner of the music and data folders |
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | *(empty)* | Optional own [Spotify API app](https://developer.spotify.com/dashboard), recommended if you import a lot |
| `NAVIDROME_VERSION` / `FEISHIN_VERSION` | pinned | Upstream versions |

The admin account is created automatically on the very first start and gets the whole storage. Changing `WAVEYARD_USERNAME` or `WAVEYARD_INITIAL_PASSWORD` later has no effect. Further accounts are added in the app (see [Users](#users)).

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

Crossfade is on by default (5 s, equal power). Change it with the playback settings button in the player bar, next to the volume slider. The crossfade settings are stored on the server, so every browser you log in with uses the same ones.

### On a phone

**Recommended: a native app.** Waveyard runs a standard Subsonic/OpenSubsonic API, so any Subsonic app is simply another front end for the same server: same library, same playlists, same login. Native apps get proper lock-screen controls, crossfade and offline listening.

| Field in the app | Value |
|---|---|
| Server address | your URL, e.g. `https://music.example.com` (no port, no `/rest`) |
| Username / password | your Waveyard login |
| Server type (if asked) | Navidrome or OpenSubsonic |

| Platform | App | Crossfade | Notes |
|---|---|---|---|
| iPhone / iPad | [Tonalo](https://tonalo.app/) | yes, up to 12 s | iOS 17+ |
| iPhone / iPad | [Cassette](https://getcassette.app/) | yes | iOS 18+ |
| iPhone / iPad | [Amperfy](https://github.com/BLeeEZ/amperfy) | no | free and open source, gapless |
| Android | [Symfonium](https://symfonium.app) | yes | |
| Android | [Tempo](https://github.com/CappielloAntonio/tempo) | | free and open source |

Importing, refreshing playlists and the storage meter are Waveyard features, so they live in the web app. Everything you import shows up in the native apps on their next sync.

**Browser:** opening the URL on a phone works too (*Add to Home Screen* for an app-like icon). Limits on iPhone, all set by iOS for web pages:

- No crossfade. iOS does not let web pages change the volume of an audio element, and it suspends Web Audio when the screen locks. Waveyard therefore switches iPhones to gapless playback and plain `<audio>` automatically, so music keeps playing on the lock screen.
- After a track change the lock-screen card can show "paused" at 0:00 while the next song plays. The music and the skip buttons work, only the display is wrong. Use a native app if that bothers you.

### Users

The admin sees **Users** in the sidebar. There you can:

- **Add a user:** username, a temporary password and a storage limit. Share the address, username and password with them. At the first login they choose their own password.
- **Change a limit:** type the new size in GB and click *Save*. All limits together can be at most `WAVEYARD_STORAGE_LIMIT_GB`. To give someone more, lower another limit first, your own included.
- **Reset a password:** the user has to choose a new one at the next login.
- **Delete a user:** removes the account, its playlists and every song it downloaded.

Every account has its own music library. If two people import the same song, it is stored twice and counts for both. Users cannot see each other's songs or playlists, in the web app or in mobile apps.

### Importing

1. Click **Import** in the sidebar.
2. Paste a link:
   - `https://open.spotify.com/playlist/...` (also `/album/...` and `/track/...`)
   - `https://www.youtube.com/playlist?list=...`, `https://music.youtube.com/playlist?list=...`
   - `https://www.youtube.com/watch?v=...`, `https://youtu.be/...`
3. Watch the progress. The playlist appears in the sidebar after the first songs, and fills up as downloads finish.

Timing: songs download one after another, usually a few seconds each. Navidrome notices new files within about 5 to 15 seconds, and the playlist file is updated after every 10 songs and at the end. Native apps show new songs after their next library sync (often pull-to-refresh).

If a YouTube video is deleted or blocked in your country, Waveyard searches YouTube Music for the same song (title plus matching length or artist) and uses that instead.

Songs are stored as `Artist/Album/Title.m4a` with tags and cover art, in the folder of the account that imported them. A song that is in several playlists of the same account is only downloaded once.

**Refresh:** open an imported playlist and click **Refresh**, or use the refresh icon on the Import page. Waveyard re-reads the source, downloads new songs and updates the playlist to match the source again.

**Delete:** the trash icon on the Import page removes the playlist and every downloaded song that no other import of yours uses, which frees up storage.

How it works: each import becomes an `.m3u` file in the account's `_playlists/` folder, which Navidrome picks up as a normal playlist.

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
- Accounts: every account is a regular Navidrome user with its own library. The admin's music lives in `<music>/main`, every other account's in `<music>/users/<id>`. Navidrome admins always see all libraries, so the API creates a hidden Navidrome admin (`waveyard-system`, random password kept in the API's data folder) for creating users and libraries, and the Waveyard admin is an admin only inside Waveyard.
- Navidrome's own web UI is not exposed. Waveyard is the only web UI.

### Updating

```bash
git pull
docker compose up -d --build
```

Coming from a single-user version: the update moves the existing library into `<music>/main` on the first start. The next time the existing account logs in, it becomes the Waveyard admin with the whole storage. Songs, favorites and playlists are kept.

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
