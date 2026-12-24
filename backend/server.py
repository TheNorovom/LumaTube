"""Lightweight HTTP API + MP4 streaming proxy for the Lumia client.

Standard library only; yt-dlp is used through youtube_backend and ffmpeg is
used to mux separate video/audio streams without re-encoding.

Authentication: header X-Api-Token or ?token= query parameter. The query
parameter is required for MediaElement, which cannot set custom headers.

Environment / CLI:
    YTF_PROXY_HOST (default 0.0.0.0), YTF_PROXY_PORT (default 8080),
    YTF_PROXY_TOKEN (required).
"""

import argparse
import copy
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import request as urlrequest
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

from youtube_backend import (
    COOKIES_PATH,
    BackendError,
    cookies_cli_args,
    cookies_file_exists,
    get_channel_videos,
    get_channel_info,
    get_comments,
    get_recommendations,
    get_related_videos,
    get_video_info,
    headers_to_string,
    js_runtime_cli_args,
    resolve_stream,
    search_channels,
    search_videos,
    select_stream_format,
)

STREAM_CACHE_TTL = 600
VIDEO_INFO_CACHE_TTL = 15 * 60
RESULT_CACHE_TTL = 300
CHUNK_SIZE = 64 * 1024
MAX_PAGE_RESULTS = 100
SEARCH_PAGE_RESULTS = 60
TOKEN_PATH = Path.home() / ".config" / "lumia-youtube" / "token.txt"
CACHE_DIR = Path("/tmp/lumia-yt-cache")
CACHE_MAX_AGE = 30 * 60
DENO_V8_FLAGS = "--max-old-space-size=512"
os.environ["DENO_V8_FLAGS"] = DENO_V8_FLAGS


def yt_dlp_mux_to_file(watch_url, quality, output_path):
    """Download and mux a Lumia-compatible MP4 with yt-dlp into a cache file."""
    height = str(int(quality)) if quality else "720"
    selector = (
        "bestvideo[vcodec^=avc1][height<={0}][fps<=30]+bestaudio[acodec^=mp4a]"
        "/best[ext=mp4][height<={0}]"
    ).format(height)
    command = [
        "yt-dlp",
        "--no-playlist",
        "--no-warnings",
    ]
    command.extend(js_runtime_cli_args())
    command.extend(cookies_cli_args(COOKIES_PATH))
    command.extend([
        "-S",
        "vcodec:h264,res:{0},fps:30,acodec:m4a".format(height),
        "-f",
        selector,
        "--merge-output-format",
        "mp4",
        "--postprocessor-args",
        "ffmpeg:-movflags +faststart",
        "-o",
        str(output_path),
        watch_url,
    ])
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=dict(os.environ, DENO_V8_FLAGS=DENO_V8_FLAGS),
    )
    if result.returncode != 0:
        error = result.stderr.decode("utf-8", errors="replace").strip()
        raise BackendError("yt-dlp: " + (error or "muxing failed"))
    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        try:
            os.remove(output_path)
        except OSError:
            pass
        raise BackendError("yt-dlp: empty output file")


def resize_thumbnail_square(data):
    """Resize a thumbnail to an exact 176x176 square; fall back to original bytes."""
    try:
        from PIL import Image
        image = Image.open(io.BytesIO(data))
        image = image.resize((176, 176))
        output = io.BytesIO()
        image.save(output, format="JPEG")
        return output.getvalue()
    except Exception:
        pass
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-loglevel", "error",
                "-i", "pipe:0",
                "-vf", "scale=176:176",
                "-f", "image2",
                "-vcodec", "mjpeg",
                "pipe:1",
            ],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if result.returncode == 0 and result.stdout:
            return result.stdout
    except Exception:
        pass
    return None


class BackendServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, token, search_func=search_videos, resolve_func=None,
                 channel_search_func=search_channels, channel_videos_func=get_channel_videos,
                 recommendations_func=get_recommendations, info_func=None):
        super().__init__(address, RequestHandler)
        self.token = token
        self.search_func = search_func
        self.resolve_func = resolve_func
        self.channel_search_func = channel_search_func
        self.channel_videos_func = channel_videos_func
        self.recommendations_func = recommendations_func
        self.info_func = info_func
        self._stream_cache = {}
        self._results_cache = {}
        self._info_cache = {}
        self._video_info_cache = {}
        self._channel_info_cache = {}
        self._mux_locks = {}
        self._stream_locks = {}
        self._cache_lock = threading.Lock()
        self._mux_locks_lock = threading.Lock()
        self._stream_locks_lock = threading.Lock()
        self._account_lock = threading.Lock()

    def get_mux_lock(self, key):
        with self._mux_locks_lock:
            if key not in self._mux_locks:
                self._mux_locks[key] = threading.Lock()
            return self._mux_locks[key]

    def get_stream_lock(self, url, quality):
        key = (url, quality)
        with self._stream_locks_lock:
            if key not in self._stream_locks:
                self._stream_locks[key] = threading.Lock()
            return self._stream_locks[key]

    def _video_cache_key(self, url):
        parsed = urlparse(url)
        video_id = parse_qs(parsed.query).get("v", [""])[0]
        if not video_id and parsed.netloc.lower().endswith("youtu.be"):
            video_id = parsed.path.strip("/").split("/")[0]
        return video_id or hashlib.sha1(url.encode("utf-8")).hexdigest()

    def video_info(self, url):
        key = self._video_cache_key(url)
        now = time.time()
        with self._cache_lock:
            entry = self._video_info_cache.get(key)
            if entry and entry[1] > now:
                return copy.deepcopy(entry[0])
        info_func = self.info_func or get_video_info
        info = info_func(url)
        with self._cache_lock:
            self._video_info_cache[key] = (info, now + VIDEO_INFO_CACHE_TTL)
        return copy.deepcopy(info)

    def info_cached(self, url):
        now = time.time()
        with self._cache_lock:
            entry = self._info_cache.get(url)
            if entry and entry[1] > now:
                return entry[0]
        info = dict(self.video_info(url))
        formats = info.pop("formats", [])
        stream = select_stream_format(formats)
        stream.pop("url", None)
        stream.pop("headers", None)
        info["stream"] = stream
        info["related"] = get_related_videos(info)
        info["comments"] = get_comments(url)
        with self._cache_lock:
            self._info_cache[url] = (info, now + RESULT_CACHE_TTL)
        return info

    def channel_info_cached(self, url):
        now = time.time()
        with self._cache_lock:
            entry = self._channel_info_cache.get(url)
            if entry and entry[1] > now:
                return entry[0]
        info = get_channel_info(url)
        with self._cache_lock:
            self._channel_info_cache[url] = (info, now + RESULT_CACHE_TTL)
        return info

    def resolve_cached(self, url, quality):
        key = (url, quality)
        now = time.time()
        with self._cache_lock:
            entry = self._stream_cache.get(key)
            if entry and entry[1] > now:
                return entry[0]
        if self.resolve_func is not None:
            stream = self.resolve_func(url, quality)
        else:
            info = self.video_info(url)
            stream = resolve_stream(url, quality, info=info)
        with self._cache_lock:
            self._stream_cache[key] = (stream, now + STREAM_CACHE_TTL)
        return stream

    def paged(self, key, fetch_func, offset, limit, max_results=None):
        now = time.time()
        required = offset + limit
        if max_results is not None:
            required = min(required, max_results)
        with self._cache_lock:
            entry = self._results_cache.get(key)
            if entry and entry[1] > now:
                results = entry[0]
                complete_results = entry[2] if len(entry) > 2 else False
                if len(results) < required and not complete_results:
                    results = fetch_func(required)
                    complete_results = len(results) > required
                    self._results_cache[key] = (results, now + RESULT_CACHE_TTL, complete_results)
            else:
                results = fetch_func(required)
                complete_results = len(results) > required
                self._results_cache[key] = (results, now + RESULT_CACHE_TTL, complete_results)
        if complete_results or max_results is None:
            has_more = len(results) > offset + limit
        else:
            has_more = len(results) >= required and offset + limit < max_results
        return {
            "results": results[offset:offset + limit],
            "has_more": has_more,
        }


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "LumiaYouTubeBackend/3.0"

    def log_message(self, fmt, *args):
        pass

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self, query):
        token = self.headers.get("X-Api-Token") or query.get("token", [""])[0]
        return hmac.compare_digest(token, self.server.token)

    def _paging(self, query):
        offset = int(query.get("offset", ["0"])[0])
        limit = int(query.get("limit", ["15"])[0])
        if offset < 0 or limit < 1 or limit > 50:
            raise ValueError("invalid offset/limit")
        return offset, limit

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/health":
            self._send_json(200, {"ok": True})
            return
        if not self._authorized(query):
            self._send_json(401, {"error": "invalid token"})
            return
        try:
            if parsed.path == "/api/status":
                self._send_json(200, {"ok": True, "service": "lumia-youtube-backend"})
            elif parsed.path == "/api/account/status":
                self._send_json(200, {
                    "authenticated": cookies_file_exists(COOKIES_PATH),
                    "cookies_path": str(COOKIES_PATH),
                })
            elif parsed.path == "/api/recommendations":
                offset, limit = self._paging(query)
                payload = self.server.paged(
                    ("recommendations",),
                    lambda fetch_limit: self.server.recommendations_func(fetch_limit),
                    offset,
                    limit,
                    SEARCH_PAGE_RESULTS,
                )
                self._send_json(200, payload)
            elif parsed.path == "/api/search":
                query_text = query.get("q", [""])[0]
                search_type = query.get("type", ["video"])[0]
                offset, limit = self._paging(query)
                if search_type == "channel":
                    payload = self.server.paged(
                        ("channel_search", query_text),
                        lambda fetch_limit: self.server.channel_search_func(query_text, fetch_limit),
                        offset,
                        limit,
                        MAX_PAGE_RESULTS,
                    )
                else:
                    payload = self.server.paged(
                        ("video_search", query_text),
                        lambda fetch_limit: self.server.search_func(query_text, fetch_limit),
                        offset,
                        limit,
                        SEARCH_PAGE_RESULTS,
                    )
                self._send_json(200, payload)
            elif parsed.path == "/api/channel":
                url = query.get("url", [""])[0]
                offset, limit = self._paging(query)
                payload = self.server.paged(
                    ("channel_videos", url),
                    lambda fetch_limit: self.server.channel_videos_func(url, fetch_limit),
                    offset,
                    limit,
                    MAX_PAGE_RESULTS,
                )
                self._send_json(200, payload)
            elif parsed.path == "/api/info":
                url = query.get("url", [""])[0]
                self._send_json(200, self.server.info_cached(url))
            elif parsed.path == "/api/channel/info":
                url = query.get("url", [""])[0]
                self._send_json(200, self.server.channel_info_cached(url))
            elif parsed.path == "/api/thumb":
                self._proxy_thumbnail(
                    query.get("url", [""])[0],
                    query.get("size", [""])[0],
                    query.get("square", [""])[0],
                )
            elif parsed.path == "/api/stream":
                self._proxy_stream(query.get("url", [""])[0], query.get("quality", [None])[0])
            else:
                self._send_json(404, {"error": "not found"})
        except BackendError as exc:
            self._send_json(502, {"error": str(exc)})
        except (ValueError, KeyError) as exc:
            self._send_json(400, {"error": str(exc)})

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/account/cookies":
            self._send_json(404, {"error": "not found"})
            return
        if not self._authorized(parse_qs(parsed.query)):
            self._send_json(401, {"error": "invalid token"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "invalid content length"})
            return
        if length <= 0 or length > 1024 * 1024:
            self._send_json(400, {"error": "invalid cookies size"})
            return
        data = self.rfile.read(length)
        if not data.strip():
            self._send_json(400, {"error": "empty cookies"})
            return
        temporary = COOKIES_PATH.with_name(COOKIES_PATH.name + ".tmp")
        try:
            with self.server._account_lock:
                COOKIES_PATH.parent.mkdir(parents=True, exist_ok=True)
                try:
                    temporary.write_bytes(data)
                    temporary.chmod(0o600)
                    temporary.replace(COOKIES_PATH)
                finally:
                    if temporary.exists():
                        temporary.unlink()
            self._send_json(200, {
                "authenticated": True,
                "cookies_path": str(COOKIES_PATH),
            })
        except OSError:
            self._send_json(500, {"error": "could not save cookies"})

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/account/cookies":
            self._send_json(404, {"error": "not found"})
            return
        if not self._authorized(parse_qs(parsed.query)):
            self._send_json(401, {"error": "invalid token"})
            return
        try:
            with self.server._account_lock:
                try:
                    COOKIES_PATH.unlink()
                except FileNotFoundError:
                    pass
            self._send_json(200, {
                "authenticated": False,
                "cookies_path": str(COOKIES_PATH),
            })
        except OSError:
            self._send_json(500, {"error": "could not remove cookies"})

    def _open_upstream(self, url, headers):
        request = urlrequest.Request(url, headers=headers)
        return urlrequest.urlopen(request, timeout=60)

    def _proxy_thumbnail(self, url, size, square):
        if url.startswith("//"):
            url = "https:" + url
        if size == "low":
            url = url.replace("hqdefault.jpg", "mqdefault.jpg")
        if not url.startswith(("http://", "https://")):
            self._send_json(400, {"error": "invalid thumbnail url"})
            return
        try:
            upstream = self._open_upstream(url, {"User-Agent": "Mozilla/5.0"})
        except (HTTPError, URLError) as exc:
            self._send_json(502, {"error": "thumbnail unavailable: " + str(exc)})
            return
        content_type = upstream.headers.get("Content-Type")
        if not content_type:
            content_type = "image/webp" if url.lower().endswith(".webp") else "image/jpeg"
        data = upstream.read()
        upstream.close()
        if square == "1":
            cropped = resize_thumbnail_square(data)
            if cropped:
                data = cropped
                content_type = "image/jpeg"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _proxy_stream(self, url, quality):
        if not url:
            self._send_json(400, {"error": "missing url"})
            return
        lock = self.server.get_stream_lock(url, quality)
        with lock:
            try:
                stream = self.server.resolve_cached(url, quality)
                cache_file = None
                if stream.get("kind") == "mux":
                    cache_file = self._mux_cache_file(url, quality, stream)
            except BackendError as exc:
                self._send_json(502, {"error": str(exc)})
                return
        if cache_file is not None:
            self._serve_file(cache_file)
        else:
            self._proxy_direct(stream)

    def _cache_key(self, url, quality):
        parsed = urlparse(url)
        video_id = parse_qs(parsed.query).get("v", [""])[0]
        if not video_id:
            video_id = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", video_id)
        return "{0}_{1}".format(safe, quality or "default")

    def _ensure_cache_dir(self):
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cutoff = time.time() - CACHE_MAX_AGE
        for path in CACHE_DIR.glob("*.mp4*"):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
            except OSError:
                pass

    def _mux_cache_file(self, url, quality, stream):
        self._ensure_cache_dir()
        key = self._cache_key(url, quality)
        output = CACHE_DIR / (key + ".mp4")
        lock = self.server.get_mux_lock(key)
        with lock:
            if output.exists() and time.time() - output.stat().st_mtime < CACHE_MAX_AGE:
                return output
            temporary = output.with_suffix(".part")
            yt_dlp_mux_to_file(url, quality or "720", temporary)
            temporary.rename(output)
            if not output.exists() or output.stat().st_size == 0:
                raise BackendError("ffmpeg: empty output file")
            return output

    def _serve_file(self, path):
        file_size = path.stat().st_size
        start = 0
        end = file_size - 1
        status = 200
        range_header = self.headers.get("Range")
        if range_header:
            match = re.match(r"bytes=(\d+)-(\d*)", range_header)
            if match:
                start = int(match.group(1))
                if match.group(2):
                    end = min(int(match.group(2)), end)
                if start >= file_size or start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", "bytes */{0}".format(file_size))
                    self.end_headers()
                    return
                status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", "bytes {0}-{1}/{2}".format(start, end, file_size))
        self.end_headers()
        with open(path, "rb") as source:
            source.seek(start)
            remaining = length
            while remaining > 0:
                chunk = source.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def _proxy_direct(self, stream):
        headers = dict(stream.get("headers") or {})
        headers.setdefault("User-Agent", "Mozilla/5.0")
        range_header = self.headers.get("Range")
        if range_header:
            headers["Range"] = range_header
        try:
            upstream = self._open_upstream(stream["url"], headers)
        except HTTPError as exc:
            status = exc.code if exc.code in (400, 404, 416) else 502
            self._send_json(status, {"error": "upstream: " + str(exc)})
            return
        except URLError as exc:
            self._send_json(502, {"error": "upstream unavailable: " + str(exc.reason)})
            return
        self.send_response(upstream.getcode())
        for name in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
            value = upstream.headers.get(name)
            if value:
                self.send_header(name, value)
        if not upstream.headers.get("Content-Type"):
            self.send_header("Content-Type", "video/mp4")
        self.end_headers()
        while True:
            chunk = upstream.read(CHUNK_SIZE)
            if not chunk:
                break
            self.wfile.write(chunk)
        upstream.close()


def resolve_token(cli_token, env_token=None):
    """Resolve token from CLI, environment, token file or generate a new one."""
    if cli_token:
        return cli_token, "cli"
    if env_token is None:
        env_token = os.environ.get("YTF_PROXY_TOKEN", "")
    if env_token:
        return env_token, "env"
    if TOKEN_PATH.exists():
        token = TOKEN_PATH.read_text(encoding="utf-8").strip()
        if token:
            return token, "file"
    token = secrets.token_hex(32)
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_PATH.write_text(token, encoding="utf-8")
    try:
        TOKEN_PATH.chmod(0o600)
    except OSError:
        pass
    return token, "generated"


def main():
    parser = argparse.ArgumentParser(description="Lumia YouTube backend proxy")
    parser.add_argument("--host", default=os.environ.get("YTF_PROXY_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("YTF_PROXY_PORT", "8080")))
    parser.add_argument("--token", default=os.environ.get("YTF_PROXY_TOKEN", ""))
    args = parser.parse_args()
    token, source = resolve_token(args.token)
    if source in ("file", "generated"):
        print("Token file: {0}".format(TOKEN_PATH))
        print("Token: {0}".format(token))
    elif source == "env":
        print("Using token from YTF_PROXY_TOKEN")
    server = BackendServer((args.host, args.port), token)
    print("Listening on http://{0}:{1}".format(args.host, args.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
