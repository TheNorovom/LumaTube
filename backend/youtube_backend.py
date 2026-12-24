"""YouTube search/metadata/stream resolution through yt-dlp.

yt-dlp is imported lazily so format selection and response mapping can be
unit-tested without the dependency installed.
"""

from urllib.parse import quote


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
    if video_id:
        thumbnail = "https://i.ytimg.com/vi/{0}/hqdefault.jpg".format(video_id)
    else:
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
        "description": entry.get("description") or "",
    }


def search_videos(query, limit=5):
    if not query or not query.strip():
        raise BackendError("empty search query")
    limit = max(1, min(int(limit), 100))
    yt_dlp = _ydl()
    target = "ytsearch{0}:{1}".format(limit, query.strip())
    with yt_dlp.YoutubeDL(_options(extract_flat=True)) as ydl:
        info = ydl.extract_info(target, download=False)
    entries = info.get("entries") or []
    return [_entry_to_video(entry) for entry in entries if entry][:limit]


def search_channels(query, limit=100):
    if not query or not query.strip():
        raise BackendError("empty search query")
    limit = max(1, min(int(limit), 100))
    yt_dlp = _ydl()
    url = "https://www.youtube.com/results?search_query={0}&sp=EgIQAg%3D%3D".format(
        quote(query.strip())
    )
    with yt_dlp.YoutubeDL(_options(extract_flat=True)) as ydl:
        info = ydl.extract_info(url, download=False)
    results = []
    for entry in info.get("entries") or []:
        if not entry:
            continue
        channel_id = entry.get("id") or ""
        channel_url = entry.get("webpage_url") or entry.get("url") or ""
        if channel_url and not channel_url.startswith("http") and channel_id:
            channel_url = "https://www.youtube.com/channel/" + channel_id
        thumbnails = entry.get("thumbnails") or []
        thumbnail = entry.get("thumbnail") or ""
        if not thumbnail and thumbnails:
            thumbnail = thumbnails[-1].get("url") or ""
        results.append({
            "id": channel_id,
            "title": entry.get("title") or "",
            "url": channel_url,
            "thumbnail": thumbnail,
            "description": entry.get("description") or "",
        })
    return results[:limit]


def get_channel_videos(url, limit=100):
    if not url or not url.startswith("http"):
        raise BackendError("invalid channel url")
    limit = max(1, min(int(limit), 100))
    target = url.rstrip("/")
    if not target.endswith("/videos"):
        target += "/videos"
    yt_dlp = _ydl()
    with yt_dlp.YoutubeDL(_options(extract_flat=True)) as ydl:
        info = ydl.extract_info(target, download=False)
    entries = info.get("entries") or []
    return [_entry_to_video(entry) for entry in entries if entry][:limit]


def get_recommendations(limit=100):
    return search_videos("trending videos", limit)


def get_video_info(url):
    if not url or not url.startswith("http"):
        raise BackendError("invalid video url")
    yt_dlp = _ydl()
    with yt_dlp.YoutubeDL(_options()) as ydl:
        info = ydl.extract_info(url, download=False)
    video = _entry_to_video(info)
    video["formats"] = info.get("formats") or []
    return video


def _is_avc(fmt):
    vcodec = (fmt.get("vcodec") or "").lower()
    return "avc" in vcodec or "h264" in vcodec


def _is_aac(fmt):
    acodec = (fmt.get("acodec") or "").lower()
    return "aac" in acodec or "mp4a" in acodec


def _is_combined_avc_aac(fmt):
    vcodec = (fmt.get("vcodec") or "").lower()
    acodec = (fmt.get("acodec") or "").lower()
    if vcodec in ("", "none") or acodec in ("", "none"):
        return False
    if not _is_avc(fmt) or not _is_aac(fmt):
        return False
    return fmt.get("ext") in (None, "mp4") and bool(fmt.get("url"))


def headers_to_string(headers):
    return "".join("{0}: {1}\r\n".format(key, value) for key, value in (headers or {}).items())


def _direct_format(fmt):
    return {
        "kind": "direct",
        "url": fmt.get("url") or "",
        "headers": fmt.get("http_headers") or {},
        "ext": fmt.get("ext") or "mp4",
        "vcodec": fmt.get("vcodec"),
        "acodec": fmt.get("acodec"),
        "width": fmt.get("width"),
        "height": fmt.get("height"),
    }


def _mux_result(separate, max_height):
    return {
        "kind": "mux",
        "video_url": separate["video"]["url"],
        "audio_url": separate["audio"]["url"],
        "video_headers": separate["video"].get("http_headers") or {},
        "audio_headers": separate["audio"].get("http_headers") or {},
        "height": max_height,
    }


def _rank(fmt, max_height):
    height = fmt.get("height") or 0
    fits = 1 if (not height or height <= max_height) else 0
    bitrate = fmt.get("tbr") or fmt.get("abr") or 0
    return (fits, height, bitrate)


def select_stream_format(formats, max_height=720):
    """Best combined H.264+AAC MP4 format, preferring max_height or lower."""
    candidates = [fmt for fmt in formats if _is_combined_avc_aac(fmt)]
    if not candidates:
        raise BackendError("no combined H.264+AAC MP4 format found")
    return _direct_format(max(candidates, key=lambda fmt: _rank(fmt, max_height)))


def select_separate_streams(formats, max_height):
    """Best video-only avc1 and audio-only AAC not above max_height."""
    videos = [
        fmt for fmt in formats
        if _is_avc(fmt)
        and (fmt.get("acodec") or "none") in ("", "none")
        and fmt.get("url")
        and (not fmt.get("height") or fmt.get("height") <= max_height)
    ]
    audios = [
        fmt for fmt in formats
        if _is_aac(fmt)
        and (fmt.get("vcodec") or "none") in ("", "none")
        and fmt.get("url")
    ]
    if not videos or not audios:
        return None
    video = max(videos, key=lambda fmt: (fmt.get("height") or 0, fmt.get("tbr") or 0))
    if max_height <= 240:
        audio = min(audios, key=lambda fmt: fmt.get("abr") or fmt.get("tbr") or 0)
    else:
        audio = max(audios, key=lambda fmt: fmt.get("abr") or fmt.get("tbr") or 0)
    return {"video": video, "audio": audio}


def resolve_stream(url, quality=None):
    info = get_video_info(url)
    formats = info["formats"]
    combined = [fmt for fmt in formats if _is_combined_avc_aac(fmt)]

    if quality is None:
        if combined:
            return _direct_format(max(combined, key=lambda fmt: _rank(fmt, 720)))
        separate = select_separate_streams(formats, 720)
        if separate:
            return _mux_result(separate, 720)
        raise BackendError("no playable H.264+AAC streams found")

    max_height = int(quality)
    exact = [fmt for fmt in combined if (fmt.get("height") or 0) == max_height]
    if exact:
        return _direct_format(max(exact, key=lambda fmt: fmt.get("tbr") or 0))

    separate = select_separate_streams(formats, max_height)
    if separate:
        return _mux_result(separate, max_height)

    fitting = [
        fmt for fmt in combined
        if not fmt.get("height") or fmt.get("height") <= max_height
    ]
    if fitting:
        return _direct_format(max(fitting, key=lambda fmt: _rank(fmt, max_height)))
    if combined:
        return _direct_format(min(combined, key=lambda fmt: fmt.get("height") or 99999))
    raise BackendError("no playable H.264+AAC streams found")
