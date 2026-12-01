"""Link parsing and the two download backends (Spotify via spotDL, YouTube via yt-dlp)."""

import asyncio
import logging
import re
import threading
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import config

log = logging.getLogger("waveyard.sources")

SPOTIFY = "spotify"
YOUTUBE = "youtube"

SPOTIFY_HOSTS = {"open.spotify.com", "play.spotify.com"}
YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
}

OUTPUT_TEMPLATE_SPOTIFY = "{artist}/{album}/{title}.{output-ext}"


class UnsupportedLink(ValueError):
    pass


@dataclass
class Entry:
    source_id: str
    title: str
    payload: object = field(repr=False, default=None)


@dataclass
class Resolved:
    name: str
    entries: list[Entry]


def classify(url: str) -> tuple[str, str]:
    """Returns (source, normalized_url). Only Spotify and YouTube links are accepted."""
    url = url.strip()
    if not re.match(r"^https?://", url):
        url = "https://" + url
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()

    if host in SPOTIFY_HOSTS:
        m = re.search(r"/(playlist|album|track)/([A-Za-z0-9]+)", parsed.path)
        if not m:
            raise UnsupportedLink("Spotify link must point to a playlist, album or track")
        return SPOTIFY, f"https://open.spotify.com/{m.group(1)}/{m.group(2)}"

    if host in YOUTUBE_HOSTS:
        qs = parse_qs(parsed.query)
        if host == "youtu.be":
            vid = parsed.path.strip("/")
            return YOUTUBE, f"https://www.youtube.com/watch?v={vid}"
        lst = (qs.get("list") or [""])[0]
        vid = (qs.get("v") or [""])[0]
        # Auto-generated "Mix"/radio lists (RD...) are endless; treat them as the single video.
        if lst and not lst.startswith("RD"):
            return YOUTUBE, f"https://www.youtube.com/playlist?list={lst}"
        if vid:
            return YOUTUBE, f"https://www.youtube.com/watch?v={vid}"
        raise UnsupportedLink("YouTube link must point to a video or playlist")

    raise UnsupportedLink("Only Spotify and YouTube / YouTube Music links are supported")


# --------------------------------------------------------------------------- Spotify

_spotdl = None
_spotdl_lock = threading.Lock()


def _get_spotdl():
    global _spotdl
    with _spotdl_lock:
        if _spotdl is None:
            from spotdl import Spotdl

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            _spotdl = Spotdl(
                client_id=config.SPOTIFY_CLIENT_ID,
                client_secret=config.SPOTIFY_CLIENT_SECRET,
                no_cache=True,
                headless=True,
                loop=loop,
                downloader_settings={
                    "format": "m4a",
                    "bitrate": "disable",
                    "output": str(_spotify_staging() / OUTPUT_TEMPLATE_SPOTIFY),
                    "threads": 1,
                    "lyrics_providers": [],
                    "overwrite": "skip",
                    "print_errors": False,
                    "simple_tui": True,
                    "log_level": "ERROR",
                },
            )
        return _spotdl


def _spotify_staging() -> Path:
    return config.INCOMING_DIR / "spotify"


def resolve_spotify(url: str) -> Resolved:
    sp = _get_spotdl()
    songs = sp.search([url])[: config.MAX_PLAYLIST_TRACKS]
    name = next((s.list_name for s in songs if getattr(s, "list_name", None)), None)
    if not name and songs:
        name = songs[0].album_name if "/album/" in url else f"{songs[0].artist} - {songs[0].name}"
    entries = [Entry(source_id=s.song_id, title=f"{s.artist} - {s.name}", payload=s) for s in songs]
    return Resolved(name=name or "Spotify import", entries=entries)


def download_spotify(entry: Entry, root: Path) -> Path | None:
    """spotDL downloads into the staging folder; the file is then moved into the account's
    folder with the same Artist/Album/Title.m4a layout."""
    sp = _get_spotdl()
    _song, path = sp.download(entry.payload)
    if not path:
        return None
    staged = Path(path)
    # spotDL sanitizes the whole output path (it turns ".incoming" into "incoming"), so take
    # the Artist/Album/Title part of the template instead of a path relative to the staging dir.
    final = root / Path(*staged.parts[-3:])
    if final.exists():
        staged.unlink(missing_ok=True)
        return final
    final.parent.mkdir(parents=True, exist_ok=True)
    staged.replace(final)
    _prune_empty(staged.parent, staged.parents[2])
    return final


def _prune_empty(folder: Path, stop: Path) -> None:
    while folder != stop and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


# --------------------------------------------------------------------------- YouTube

NOISE = re.compile(
    r"\s*[\(\[]\s*(official\s*(music\s*)?(video|audio|lyric\s*video|visualizer)|"
    r"lyrics?|lyric\s*video|audio|hd|hq|4k|mv|m/v|visualizer|video\s*oficial)\s*[\)\]]",
    re.IGNORECASE,
)


def _clean_meta(info: dict) -> tuple[str, str, str]:
    """Best-effort (artist, title, album) from a YouTube result."""
    title = info.get("track") or info.get("title") or info.get("id")
    artist = info.get("artist") or (info.get("artists") or [None])[0]
    album = info.get("album")
    if not info.get("track"):
        title = NOISE.sub("", title).strip()
        if not artist and " - " in title:
            artist, title = [p.strip() for p in title.split(" - ", 1)]
    if not artist:
        artist = (info.get("uploader") or info.get("channel") or "Unknown Artist")
        artist = re.sub(r"\s*-\s*Topic$", "", artist).strip()
    return artist, title, album or title


def _safe(part: str) -> str:
    part = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", part).strip(" .")
    return part[:120] or "_"


def resolve_youtube(url: str) -> Resolved:
    import yt_dlp

    with yt_dlp.YoutubeDL({"extract_flat": "in_playlist", "quiet": True, "noplaylist": False}) as y:
        info = y.extract_info(url, download=False)
    if info.get("_type") == "playlist":
        raw = [e for e in (info.get("entries") or []) if e and e.get("id")]
        raw = raw[: config.MAX_PLAYLIST_TRACKS]
        entries = [
            Entry(
                source_id=e["id"],
                title=e.get("title") or e["id"],
                payload={
                    "artist": e.get("channel") or e.get("uploader"),
                    "duration": e.get("duration"),
                    "title": e.get("title"),
                },
            )
            for e in raw
        ]
        return Resolved(name=info.get("title") or "YouTube import", entries=entries)
    artist, title, _album = _clean_meta(info)
    hint = {"artist": artist, "duration": info.get("duration"), "title": title}
    return Resolved(
        name=f"{artist} - {title}",
        entries=[Entry(source_id=info["id"], title=title, payload=hint)],
    )


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", NOISE.sub("", text or "")).casefold()
    return "".join(ch for ch in text if ch.isalnum() or ch == " ").strip()


def find_alternative(hint: dict | None, exclude: str) -> str | None:
    """Searches YouTube Music for the same song when the original video is unavailable
    (deleted, private or blocked in this country). Returns a video id or None."""
    if not hint or not hint.get("title"):
        return None
    from rapidfuzz import fuzz
    from ytmusicapi import YTMusic

    title = _norm(hint["title"])
    artist = _norm(re.sub(r"\s*-\s*Topic$", "", hint.get("artist") or ""))
    duration = hint.get("duration")
    query = f"{hint.get('artist') or ''} {hint['title']}".strip()
    try:
        results = YTMusic().search(query, filter="songs", limit=10)
        results += YTMusic().search(query, filter="videos", limit=5)
    except Exception as exc:
        log.warning("YouTube Music search failed for %s: %s", query, exc)
        return None

    best, best_score = None, 0.0
    for r in results:
        vid = r.get("videoId")
        if not vid or vid == exclude:
            continue
        title_score = fuzz.token_set_ratio(title, _norm(r.get("title", "")))
        names = " ".join(a.get("name", "") for a in r.get("artists") or [])
        artist_ok = bool(artist) and fuzz.token_set_ratio(artist, _norm(names)) >= 70
        length = r.get("duration_seconds")
        length_ok = bool(duration and length) and abs(duration - length) <= 10
        # Same title plus either a matching length or a matching artist.
        if title_score < 85 or not (length_ok or artist_ok):
            continue
        score = title_score + (20 if length_ok else 0) + (10 if artist_ok else 0)
        if score > best_score:
            best, best_score = vid, score
    return best


def download_youtube(entry: Entry, root: Path) -> Path | None:
    from yt_dlp.utils import DownloadError

    try:
        return _download_video(entry.source_id, root)
    except DownloadError as exc:
        alternative = find_alternative(entry.payload, exclude=entry.source_id)
        if not alternative:
            raise
        log.info("%s unavailable (%s), using YouTube Music match %s", entry.title, exc, alternative)
        return _download_video(alternative, root)


def _download_video(video_id: str, root: Path) -> Path | None:
    import yt_dlp
    from mutagen.mp4 import MP4

    # Download in one yt-dlp session (format URLs are bound to it) into a hidden staging
    # folder, then tag and move the file to Artist/Album/Title.m4a.
    incoming = config.INCOMING_DIR
    incoming.mkdir(parents=True, exist_ok=True)
    stem = incoming / video_id
    opts = {
        "quiet": True,
        "noprogress": True,
        "noplaylist": True,
        "format": "bestaudio[ext=m4a]/bestaudio",
        "outtmpl": str(stem) + ".%(ext)s",
        "writethumbnail": True,
        "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "m4a"},
            {"key": "FFmpegThumbnailsConvertor", "format": "jpg"},
            {"key": "EmbedThumbnail"},
        ],
        # Square-crop the thumbnail so it looks like a real album cover.
        "postprocessor_args": {
            "thumbnailsconvertor+ffmpeg_o": [
                "-c:v",
                "mjpeg",
                "-vf",
                "crop='if(gt(ih,iw),iw,ih)':'if(gt(iw,ih),ih,iw)'",
            ]
        },
    }
    staged = stem.with_suffix(".m4a")
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=True)
        if not staged.exists():
            return None

        artist, title, album = _clean_meta(info)
        target_dir = root / _safe(artist) / _safe(album)
        target_dir.mkdir(parents=True, exist_ok=True)
        final = target_dir / (_safe(title) + ".m4a")
        if final.exists():
            return final

        tags = MP4(staged)
        tags["\xa9nam"] = [title]
        tags["\xa9ART"] = [artist]
        tags["aART"] = [artist]
        tags["\xa9alb"] = [album]
        year = info.get("release_year") or (info.get("upload_date") or "")[:4]
        if year:
            tags["\xa9day"] = [str(year)]
        tags.save()
        staged.replace(final)
        return final
    finally:
        for leftover in incoming.glob(f"{video_id}.*"):
            leftover.unlink(missing_ok=True)


def resolve(source: str, url: str) -> Resolved:
    return resolve_spotify(url) if source == SPOTIFY else resolve_youtube(url)


def download(source: str, entry: Entry, root: Path) -> Path | None:
    """Downloads one song into the account folder `root`."""
    if source == SPOTIFY:
        return download_spotify(entry, root)
    return download_youtube(entry, root)
