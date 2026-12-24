"""YouTube search/metadata/stream resolution through yt-dlp.

yt-dlp is imported lazily so format selection and response mapping can be
unit-tested without the dependency installed.
"""


class BackendError(Exception):
    pass


def _ydl():
    try:
        import yt_dlp
    except ImportError as exc:
        raise BackendError("yt-dlp is not installed on the server") from exc
    return yt_dlp


def _options(**extra):
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 30,
    }
    options.update(extra)
    return options


def _entry_to_video(entry):
    video_id = entry.get("id") or ""
    url = entry.get("webpage_url") or entry.get("url") or ""
    if url and not url.startswith("http") and video_id:
        url = "https://www.youtube.com/watch?v=" + video_id
    thumbnails = entry.get("thumbnails") or []
    thumbnail = entry.get("thumbnail") or ""
    if not thumbnail and thumbnails:
        thumbnail = thumbnails[-1].get("url") or ""
    return {
        "id": video_id,
        "title": entry.get("title") or "",
        "channel": entry.get("channel") or entry.get("uploader") or "",
        "url": url,
        "duration": entry.get("duration") or 0,
        "thumbnail": thumbnail,
    }


def search_videos(query, limit=5):
    if not query or not query.strip():
        raise BackendError("empty search query")
    limit = max(1, min(int(limit), 20))
    yt_dlp = _ydl()
    target = "ytsearch{0}:{1}".format(limit, query.strip())
    with yt_dlp.YoutubeDL(_options(extract_flat=True)) as ydl:
        info = ydl.extract_info(target, download=False)
    entries = info.get("entries") or []
    return [_entry_to_video(entry) for entry in entries][:limit]


def get_video_info(url):
    if not url or not url.startswith("http"):
        raise BackendError("invalid video url")
    yt_dlp = _ydl()
    with yt_dlp.YoutubeDL(_options()) as ydl:
        info = ydl.extract_info(url, download=False)
    video = _entry_to_video(info)
    video["formats"] = info.get("formats") or []
    return video


def select_stream_format(formats, max_height=720):
    """Pick a combined H.264+AAC MP4 format for the Lumia hardware decoder."""
    candidates = []
    for fmt in formats:
        vcodec = (fmt.get("vcodec") or "").lower()
        acodec = (fmt.get("acodec") or "").lower()
        if vcodec in ("", "none") or acodec in ("", "none"):
            continue
        if "avc" not in vcodec and "h264" not in vcodec:
            continue
        if "aac" not in acodec and "mp4a" not in acodec:
            continue
        if fmt.get("ext") not in (None, "mp4"):
            continue
        candidates.append(fmt)
    if not candidates:
        raise BackendError("no combined H.264+AAC MP4 format found")

    def rank(fmt):
        height = fmt.get("height") or 0
        fits = 1 if (not height or height <= max_height) else 0
        bitrate = fmt.get("tbr") or fmt.get("abr") or 0
        return (fits, height, bitrate)

    best = max(candidates, key=rank)
    return {
        "url": best.get("url") or "",
        "ext": best.get("ext") or "mp4",
        "vcodec": best.get("vcodec"),
        "acodec": best.get("acodec"),
        "width": best.get("width"),
        "height": best.get("height"),
    }


def resolve_stream(url):
    info = get_video_info(url)
    stream = select_stream_format(info["formats"])
    if not stream["url"]:
        raise BackendError("selected format has no direct URL")
    return stream
