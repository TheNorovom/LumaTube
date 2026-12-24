"""Lightweight HTTP API + MP4 streaming proxy for the Lumia client.

Standard library only; yt-dlp is used through youtube_backend.

Authentication: header X-Api-Token or ?token= query parameter. The query
parameter is required for MediaElement, which cannot set custom headers.

Environment / CLI:
    YTF_PROXY_HOST (default 0.0.0.0), YTF_PROXY_PORT (default 8080),
    YTF_PROXY_TOKEN (required).
"""

import argparse
import hmac
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import request as urlrequest
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

from youtube_backend import BackendError, get_video_info, resolve_stream, search_videos, select_stream_format

STREAM_CACHE_TTL = 600
CHUNK_SIZE = 64 * 1024


class BackendServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, token, search_func=search_videos, resolve_func=resolve_stream):
        super().__init__(address, RequestHandler)
        self.token = token
        self.search_func = search_func
        self.resolve_func = resolve_func
        self._stream_cache = {}
        self._cache_lock = threading.Lock()

    def resolve_cached(self, url):
        now = time.time()
        with self._cache_lock:
            entry = self._stream_cache.get(url)
            if entry and entry[1] > now:
                return entry[0]
        stream = self.resolve_func(url)
        direct = stream["url"]
        with self._cache_lock:
            self._stream_cache[url] = (direct, now + STREAM_CACHE_TTL)
        return direct


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "LumiaYouTubeBackend/1.0"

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
            elif parsed.path == "/api/search":
                query_text = query.get("q", [""])[0]
                limit = int(query.get("limit", ["5"])[0])
                results = self.server.search_func(query_text, limit)
                self._send_json(200, {"results": results})
            elif parsed.path == "/api/info":
                url = query.get("url", [""])[0]
                info = get_video_info(url)
                stream = select_stream_format(info["formats"])
                stream.pop("url", None)
                info.pop("formats", None)
                info["stream"] = stream
                self._send_json(200, info)
            elif parsed.path == "/api/stream":
                self._proxy_stream(query.get("url", [""])[0])
            else:
                self._send_json(404, {"error": "not found"})
        except BackendError as exc:
            self._send_json(502, {"error": str(exc)})
        except (ValueError, KeyError) as exc:
            self._send_json(400, {"error": str(exc)})

    def _proxy_stream(self, url):
        if not url:
            self._send_json(400, {"error": "missing url"})
            return
        direct = self.server.resolve_cached(url)
        headers = {"User-Agent": "Mozilla/5.0"}
        range_header = self.headers.get("Range")
        if range_header:
            headers["Range"] = range_header
        request = urlrequest.Request(direct, headers=headers)
        try:
            upstream = urlrequest.urlopen(request, timeout=60)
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


def main():
    parser = argparse.ArgumentParser(description="Lumia YouTube backend proxy")
    parser.add_argument("--host", default=os.environ.get("YTF_PROXY_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("YTF_PROXY_PORT", "8080")))
    parser.add_argument("--token", default=os.environ.get("YTF_PROXY_TOKEN", ""))
    args = parser.parse_args()
    if not args.token:
        raise SystemExit("Set YTF_PROXY_TOKEN or pass --token; refusing to start without auth")
    server = BackendServer((args.host, args.port), args.token)
    print("Listening on http://{0}:{1}".format(args.host, args.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
