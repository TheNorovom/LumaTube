import json
import re
import sys
import threading
import unittest
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import youtube_backend
from server import BackendServer


class FormatSelectionTests(unittest.TestCase):
    def setUp(self):
        self.formats = [
            {"ext": "mp4", "vcodec": "avc1.64001f", "acodec": "mp4a.40.2", "height": 360, "tbr": 500, "url": "http://low"},
            {"ext": "mp4", "vcodec": "avc1.640028", "acodec": "mp4a.40.2", "height": 720, "tbr": 1500, "url": "http://mid"},
            {"ext": "mp4", "vcodec": "avc1.640032", "acodec": "mp4a.40.2", "height": 1080, "tbr": 3000, "url": "http://high"},
            {"ext": "webm", "vcodec": "vp9", "acodec": "opus", "height": 720, "url": "http://vp9"},
            {"ext": "mp4", "vcodec": "avc1.640028", "acodec": "none", "height": 720, "url": "http://video-only"},
        ]

    def test_prefers_h264_aac_mp4_not_above_max_height(self):
        stream = youtube_backend.select_stream_format(self.formats, max_height=720)
        self.assertEqual(stream["url"], "http://mid")
        self.assertEqual(stream["ext"], "mp4")

    def test_falls_back_to_best_combined_format(self):
        stream = youtube_backend.select_stream_format(self.formats, max_height=360)
        self.assertEqual(stream["url"], "http://low")

    def test_rejects_when_no_combined_h264_aac(self):
        with self.assertRaises(youtube_backend.BackendError):
            youtube_backend.select_stream_format([self.formats[3], self.formats[4]])

    def test_entry_mapping_builds_watch_url(self):
        video = youtube_backend._entry_to_video({"id": "abc", "title": "T", "uploader": "C", "url": "abc"})
        self.assertEqual(video["url"], "https://www.youtube.com/watch?v=abc")
        self.assertEqual(video["channel"], "C")


class UpstreamHandler(BaseHTTPRequestHandler):
    DATA = bytes(range(256)) * 4

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        range_header = self.headers.get("Range")
        data = self.DATA
        if range_header:
            match = re.match(r"bytes=(\d+)-(\d+)?", range_header)
            start = int(match.group(1))
            end = int(match.group(2)) if match.group(2) else len(data) - 1
            chunk = data[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", "bytes {0}-{1}/{2}".format(start, end, len(data)))
            self.send_header("Content-Length", str(len(chunk)))
        else:
            chunk = data
            self.send_response(200)
            self.send_header("Content-Length", str(len(chunk)))
        self.send_header("Content-Type", "video/mp4")
        self.end_headers()
        self.wfile.write(chunk)


class BackendServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream = ThreadingHTTPServer(("127.0.0.1", 0), UpstreamHandler)
        cls.upstream_thread = threading.Thread(target=cls.upstream.serve_forever, daemon=True)
        cls.upstream_thread.start()
        upstream_url = "http://127.0.0.1:{0}/video".format(cls.upstream.server_address[1])

        def fake_search(query, limit):
            return [{"id": "1", "title": query, "channel": "C", "url": "http://watch/1", "duration": 61}]

        def fake_resolve(url):
            return {"url": upstream_url, "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "height": 360}

        cls.token = "secret-token"
        cls.backend = BackendServer(("127.0.0.1", 0), cls.token, search_func=fake_search, resolve_func=fake_resolve)
        cls.backend_thread = threading.Thread(target=cls.backend.serve_forever, daemon=True)
        cls.backend_thread.start()
        cls.base = "http://127.0.0.1:{0}".format(cls.backend.server_address[1])

    @classmethod
    def tearDownClass(cls):
        cls.backend.shutdown()
        cls.backend.server_close()
        cls.upstream.shutdown()
        cls.upstream.server_close()

    def _get(self, path, token=None, headers=None):
        request = urllib.request.Request(self.base + path)
        if token is not None:
            request.add_header("X-Api-Token", token)
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        return urllib.request.urlopen(request, timeout=10)

    def test_health_is_open(self):
        with self._get("/api/health") as response:
            self.assertEqual(response.status, 200)
            self.assertTrue(json.loads(response.read().decode())["ok"])

    def test_search_requires_token(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/api/search?q=test")
        self.assertEqual(ctx.exception.code, 401)

    def test_search_with_header_token(self):
        with self._get("/api/search?q=test", token=self.token) as response:
            payload = json.loads(response.read().decode())
            self.assertEqual(payload["results"][0]["title"], "test")

    def test_search_with_query_token(self):
        with self._get("/api/search?q=test&token=" + self.token) as response:
            self.assertEqual(response.status, 200)

    def test_status_requires_valid_token(self):
        with self._get("/api/status", token=self.token) as response:
            self.assertEqual(response.status, 200)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/api/status", token="wrong")
        self.assertEqual(ctx.exception.code, 401)

    def test_stream_proxies_range_requests(self):
        path = "/api/stream?url=http://watch/1&token=" + self.token
        with self._get(path, headers={"Range": "bytes=0-99"}) as response:
            self.assertEqual(response.status, 206)
            body = response.read()
            self.assertEqual(body, UpstreamHandler.DATA[:100])
            self.assertIn("Content-Range", response.headers)
            self.assertEqual(response.headers.get("Content-Type"), "video/mp4")

    def test_stream_full_body_without_range(self):
        path = "/api/stream?url=http://watch/1&token=" + self.token
        with self._get(path) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), UpstreamHandler.DATA)


if __name__ == "__main__":
    unittest.main()
