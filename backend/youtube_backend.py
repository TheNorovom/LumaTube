"""YouTube search/metadata/stream resolution through yt-dlp.

yt-dlp is imported lazily so format selection and response mapping can be
unit-tested without the dependency installed.
"""

import shutil
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse


class BackendError(Exception):
    pass


VIDEO_INFO_CACHE_TTL = 15 * 60
_VIDEO_INFO_CACHE = {}
_VIDEO_INFO_CACHE_LOCK = threading.Lock()
_VIDEO_INFO_LOCKS = {}
_CHANNEL_INFO_CACHE = {}
CHANNEL_INFO_CACHE_TTL = 300
COOKIES_PATH = Path.home() / ".config" / "lumia-youtube" / "cookies.txt"


def _ydl():
    try:
        import yt_dlp
    except ImportError as exc:
        raise BackendError("yt-dlp is not installed on the server") from exc
    return yt_dlp


def _available_js_runtimes():
    runtimes = {}
    node = shutil.which("node")
    if node:
        runtimes["node"] = {"path": node}
    quickjs = shutil.which("qjs")
    if quickjs:
        runtimes["quickjs"] = {"path": quickjs}
    return runtimes


def js_runtime_cli_args():
    runtimes = _available_js_runtimes()
    if not runtimes:
        return []
    args = ["--no-js-runtimes"]
    for name, config in runtimes.items():
        args.extend(["--js-runtimes", "{0}:{1}".format(name, config["path"])])
    return args


def cookies_file_exists(path=None):
    path = path or COOKIES_PATH
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def cookies_cli_args(path=None):
    path = path or COOKIES_PATH
    return ["--cookies", str(path)] if cookies_file_exists(path) else []


def _video_info_key(url):
    parsed = urlparse(url)
    video_id = parse_qs(parsed.query).get("v", [""])[0]
    if not video_id and parsed.netloc.lower().endswith("youtu.be"):
        video_id = parsed.path.strip("/").split("/")[0]
    return video_id or url


def _video_info_lock(key):
    with _VIDEO_INFO_CACHE_LOCK:
        if key not in _VIDEO_INFO_LOCKS:
            _VIDEO_INFO_LOCKS[key] = threading.Lock()
        return _VIDEO_INFO_LOCKS[key]


def _options(**extra):
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 30,
    }
    runtimes = _available_js_runtimes()
    if runtimes:
        options["js_runtimes"] = runtimes
    if cookies_file_exists():
        options["cookiefile"] = str(COOKIES_PATH)
    options.update(extra)
    return options


def _normalize_url(url):
    if not url:
        return ""
    if url.startswith("//"):
        return "https:" + url
    return url


def _valid_thumbnail(url):
    normalized = _normalize_url(url)
    return normalized if normalized.startswith(("http://", "https://")) else ""


def _best_thumbnail(entry):
    direct = _valid_thumbnail(entry.get("thumbnail") or entry.get("avatar") or "")
    if direct:
        return direct
    for item in reversed(entry.get("thumbnails") or []):
        candidate = _valid_thumbnail(item.get("url") or "")
        if candidate:
            return candidate
    return ""


def _channel_url(info):
    channel_id = info.get("channel_id") or ""
    if channel_id:
        return "https://www.youtube.com/channel/" + channel_id
    return info.get("channel_url") or info.get("uploader_url") or ""


def _channel_avatar(info):
    direct = info.get("channel_avatar") or info.get("channel_thumbnail") or info.get("author_thumbnail") or ""
    if _valid_thumbnail(direct):
        return _valid_thumbnail(direct)
    return _best_thumbnail({
        "thumbnail": direct,
        "thumbnails": info.get("channel_thumbnails") or [],
    })


def _entry_to_video(entry):
    video_id = entry.get("id") or ""
    url = entry.get("webpage_url") or entry.get("url") or ""
    if url and not url.startswith("http") and video_id:
        url = "https://www.youtube.com/watch?v=" + video_id
    if video_id:
        thumbnail = "https://i.ytimg.com/vi/{0}/hqdefault.jpg".format(video_id)
    else:
        thumbnail = _best_thumbnail(entry)
    return {
        "id": video_id,
        "title": entry.get("title") or "",
        "channel": entry.get("channel") or entry.get("uploader") or "",
        "url": url,
        "duration": entry.get("duration") or 0,
        "thumbnail": thumbnail,
        "description": entry.get("description") or "",
        "view_count": entry.get("view_count") or 0,
        "upload_date": entry.get("upload_date") or "",
        "channel_id": entry.get("channel_id") or "",
        "channel_url": _channel_url(entry),
        "channel_avatar": _channel_avatar(entry),
    }


def search_videos(query, limit=5):
    if not query or not query.strip():
        raise BackendError("empty search query")
    limit = max(1, min(int(limit), 60))
    yt_dlp = _ydl()
    target = "ytsearch{0}:{1}".format(limit, query.strip())
    with yt_dlp.YoutubeDL(_options(extract_flat="in_playlist")) as ydl:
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
        thumbnail = _best_thumbnail(entry)
        followers = entry.get("channel_follower_count") or entry.get("follower_count") or 0
        video_count = entry.get("playlist_count") or 0
        results.append({
            "id": channel_id,
            "title": entry.get("title") or "",
            "url": channel_url,
            "thumbnail": thumbnail,
            "description": entry.get("description") or "",
            "followers": followers,
            "subscriber_count": format_subscribers(followers) if followers else "",
            "video_count": format_video_count(video_count) if video_count else "",
            "playlist_count": video_count,
        })
    return results[:limit]


def channel_base_url(url):
    if not url or not url.startswith("http"):
        raise BackendError("invalid channel url")
    base = url.split("?")[0].rstrip("/")
    if base.endswith("/videos"):
        base = base[:-len("/videos")]
    return base


def channel_videos_url(url):
    base = channel_base_url(url)
    if base.endswith(("/videos", "/streams", "/shorts")):
        return base
    return base.rstrip("/") + "/videos"


def _flatten_channel_entries(entries):
    entries = [entry for entry in entries or [] if entry]
    nested_tabs = [entry for entry in entries if entry.get("entries")]
    selected_tab = None
    if nested_tabs:
        selected_tab = next(
            (
                tab
                for tab in nested_tabs
                if "video" in (tab.get("title") or tab.get("id") or "").lower()
            ),
            nested_tabs[0],
        )
    flattened = []
    for entry in entries:
        nested = entry.get("entries")
        if nested:
            if entry is selected_tab:
                flattened.extend(_flatten_channel_entries(nested))
        else:
            flattened.append(entry)
    return flattened


def get_channel_videos(url, limit=100):
    limit = max(1, min(int(limit), 100))
    target = channel_videos_url(url)
    yt_dlp = _ydl()
    with yt_dlp.YoutubeDL(_options(extract_flat=True)) as ydl:
        info = ydl.extract_info(target, download=False)
    entries = _flatten_channel_entries(info.get("entries") or [])
    return [_entry_to_video(entry) for entry in entries if entry][:limit]


def _flatten_nested_entries(entries):
    flattened = []
    for entry in entries or []:
        if not entry:
            continue
        nested = entry.get("entries")
        if nested:
            flattened.extend(_flatten_nested_entries(nested))
        else:
            flattened.append(entry)
    return flattened


def get_recommendations(limit=100):
    if not cookies_file_exists():
        return search_videos("trending videos", limit)
    limit = max(1, min(int(limit), 60))
    targets = (
        "https://www.youtube.com/feed/recommended",
        "https://www.youtube.com/",
        "https://www.youtube.com/feed/subscriptions",
    )
    for target in targets:
        try:
            yt_dlp = _ydl()
            with yt_dlp.YoutubeDL(_options(extract_flat="in_playlist", noplaylist=False)) as ydl:
                info = ydl.extract_info(target, download=False)
            entries = _flatten_nested_entries(info.get("entries") or [])
            videos = [_entry_to_video(entry) for entry in entries]
            videos = [video for video in videos if video.get("id") or video.get("url")]
            if videos:
                return videos[:limit]
        except Exception:
            continue
    return search_videos("trending videos", limit)


def get_video_info(url):
    if not url or not url.startswith("http"):
        raise BackendError("invalid video url")
    key = _video_info_key(url)
    now = time.time()
    with _VIDEO_INFO_CACHE_LOCK:
        entry = _VIDEO_INFO_CACHE.get(key)
        if entry and entry[1] > now:
            return entry[0]
    lock = _video_info_lock(key)
    with lock:
        with _VIDEO_INFO_CACHE_LOCK:
            entry = _VIDEO_INFO_CACHE.get(key)
            if entry and entry[1] > time.time():
                return entry[0]
        yt_dlp = _ydl()
        with yt_dlp.YoutubeDL(_options()) as ydl:
            info = ydl.extract_info(url, download=False)
        video = _entry_to_video(info)
        video["channel_url"] = _channel_url(info)
        video["channel_thumbnail"] = _channel_avatar(info)
        video["channel_avatar"] = video["channel_thumbnail"]
        video["view_count"] = info.get("view_count") or 0
        video["like_count"] = info.get("like_count") or 0
        video["upload_date"] = info.get("upload_date") or ""
        video["formats"] = info.get("formats") or []
        followers = info.get("channel_follower_count")
        if followers is None:
            followers = 0
            if video["channel_url"]:
                try:
                    channel_info = get_channel_info(video["channel_url"])
                    followers = channel_info.get("followers") or channel_info.get("channel_follower_count") or 0
                except Exception:
                    followers = 0
        video["subscriber_count"] = _format_subscribers(followers)
        with _VIDEO_INFO_CACHE_LOCK:
            _VIDEO_INFO_CACHE[key] = (video, time.time() + VIDEO_INFO_CACHE_TTL)
        return video


def _format_subscribers(count):
    count = int(count or 0)

    def compact(value):
        text = "{0:.1f}".format(value)
        return text[:-2] if text.endswith(".0") else text

    if count >= 1000000:
        return "{0}M подписчиков".format(compact(count / 1000000))
    if count >= 1000:
        return "{0}K подписчиков".format(compact(count / 1000))
    return "{0} подписчиков".format(count)


def format_subscribers(count):
    return _format_subscribers(count)


def format_video_count(count):
    return "{0} видео".format(int(count or 0))


def _get_channel_info_uncached(url):
    if not url or not url.startswith("http"):
        raise BackendError("invalid channel url")
    base_url = channel_base_url(url)
    yt_dlp = _ydl()
    with yt_dlp.YoutubeDL(_options(playlist_items="0")) as ydl:
        info = ydl.extract_info(base_url, download=False)
    thumbnail = _best_thumbnail(info)
    followers = info.get("channel_follower_count") or info.get("follower_count") or 0
    videos_info = {}
    video_count = 0
    try:
        with yt_dlp.YoutubeDL(_options(extract_flat=True)) as videos_ydl:
            videos_info = videos_ydl.extract_info(channel_videos_url(url), download=False)
        if not thumbnail:
            thumbnail = _best_thumbnail(videos_info)
        video_count = videos_info.get("playlist_count") or len(
            _flatten_channel_entries(videos_info.get("entries") or [])
        ) or 0
    except Exception:
        videos_info = {}
        video_count = 0
    if not thumbnail:
        try:
            with yt_dlp.YoutubeDL(_options(playlist_items="0")) as root_ydl:
                root_info = root_ydl.extract_info(base_url, download=False)
            thumbnail = _best_thumbnail(root_info)
            for key in (
                "title", "description", "channel_follower_count", "follower_count",
                "channel_id", "id", "webpage_url", "channel_url",
            ):
                if not info.get(key) and root_info.get(key):
                    info[key] = root_info[key]
            followers = followers or root_info.get("channel_follower_count") or root_info.get("follower_count") or 0
        except Exception:
            pass
    followers = followers or videos_info.get("channel_follower_count") or videos_info.get("follower_count") or 0
    video_count = video_count or info.get("playlist_count") or 0
    return {
        "id": info.get("channel_id") or info.get("id") or videos_info.get("channel_id") or videos_info.get("id") or "",
        "title": info.get("title") or info.get("channel") or info.get("uploader") or videos_info.get("title") or "",
        "url": info.get("webpage_url") or info.get("channel_url") or base_url,
        "description": info.get("description") or videos_info.get("description") or "",
        "followers": followers,
        "subscriber_count": _format_subscribers(followers),
        "thumbnail": thumbnail,
        "avatar": thumbnail,
        "video_count": format_video_count(video_count),
        "playlist_count": video_count,
    }


def get_channel_info(url):
    if not url or not url.startswith("http"):
        raise BackendError("invalid channel url")
    key = "channel:" + channel_base_url(url)
    now = time.time()
    with _VIDEO_INFO_CACHE_LOCK:
        entry = _CHANNEL_INFO_CACHE.get(key)
        if entry and entry[1] > now:
            return entry[0]
    lock = _video_info_lock(key)
    with lock:
        with _VIDEO_INFO_CACHE_LOCK:
            entry = _CHANNEL_INFO_CACHE.get(key)
            if entry and entry[1] > time.time():
                return entry[0]
        info = _get_channel_info_uncached(url)
        with _VIDEO_INFO_CACHE_LOCK:
            _CHANNEL_INFO_CACHE[key] = (info, time.time() + CHANNEL_INFO_CACHE_TTL)
        return info


def get_related_videos(info, limit=10):
    query = info.get("title") or ""
    if not query:
        return []
    video_id = info.get("id") or ""
    related = search_videos(query, limit + 1)
    filtered = [item for item in related if item.get("id") != video_id]
    if not filtered:
        filtered = search_videos("related videos", limit)
    return filtered[:limit]


def get_comments(url, limit=15):
    yt_dlp = _ydl()
    options = _options(getcomments=True, max_comments=["15", "15", "0", "0"])
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)
    comments = []
    for comment in (info.get("comments") or [])[:limit]:
        author = comment.get("author") or comment.get("user") or ""
        text = comment.get("text") or ""
        try:
            like_count = int(comment.get("like_count") or 0)
        except (TypeError, ValueError):
            like_count = 0
        comments.append({
            "id": comment.get("id") or comment.get("comment_id") or "",
            "author": author,
            "text": text,
            "author_thumbnail": _valid_thumbnail(comment.get("author_thumbnail") or ""),
            "like_count": like_count,
        })
    return comments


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
        if (fmt.get("vcodec") or "").lower().startswith("avc1")
        and fmt.get("ext") == "mp4"
        and (fmt.get("fps") or 30) <= 30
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


def resolve_stream(url, quality=None, info=None):
    if info is None:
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
