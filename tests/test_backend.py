import io
import json
import re
import sys
import threading
import unittest
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import youtube_backend
import server as backend_server
from server import BackendServer


def sample_formats():
    return [
        {"ext": "mp4", "vcodec": "avc1.64001f", "acodec": "mp4a.40.2", "height": 360, "tbr": 500,
         "url": "http://low", "http_headers": {"User-Agent": "Agent360"}},
        {"ext": "mp4", "vcodec": "avc1.640028", "acodec": "mp4a.40.2", "height": 720, "tbr": 1500,
         "url": "http://mid", "http_headers": {"User-Agent": "Agent720"}},
        {"ext": "mp4", "vcodec": "avc1.640032", "acodec": "mp4a.40.2", "height": 1080, "tbr": 3000,
         "url": "http://high"},
        {"ext": "mp4", "vcodec": "avc1.640028", "acodec": "none", "height": 720, "tbr": 2000,
         "url": "http://v720", "http_headers": {"User-Agent": "VAgent"}},
        {"ext": "mp4", "vcodec": "avc1.640032", "acodec": "none", "height": 1080, "tbr": 4000,
         "url": "http://v1080"},
        {"ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "abr": 128,
         "url": "http://audio", "http_headers": {"User-Agent": "AAgent"}},
        {"ext": "webm", "vcodec": "vp9", "acodec": "opus", "height": 720, "url": "http://vp9"},
    ]


class FormatSelectionTests(unittest.TestCase):
    def test_combined_selection_prefers_max_height(self):
        stream = youtube_backend.select_stream_format(sample_formats(), max_height=720)
        self.assertEqual(stream["kind"], "direct")
        self.assertEqual(stream["url"], "http://mid")
        self.assertEqual(stream["headers"], {"User-Agent": "Agent720"})

    def test_rejects_when_no_combined_h264_aac(self):
        formats = [fmt for fmt in sample_formats() if fmt["url"] in ("http://vp9", "http://v720")]
        with self.assertRaises(youtube_backend.BackendError):
            youtube_backend.select_stream_format(formats)

    def test_exact_quality_uses_combined_direct(self):
        with mock.patch.object(youtube_backend, "get_video_info", return_value={"formats": sample_formats()}):
            stream = youtube_backend.resolve_stream("http://watch", quality=720)
        self.assertEqual(stream["kind"], "direct")
        self.assertEqual(stream["url"], "http://mid")

    def test_missing_combined_quality_uses_separate_mux(self):
        formats = [fmt for fmt in sample_formats() if fmt["url"] != "http://mid"]
        with mock.patch.object(youtube_backend, "get_video_info", return_value={"formats": formats}):
            stream = youtube_backend.resolve_stream("http://watch", quality=720)
        self.assertEqual(stream["kind"], "mux")
        self.assertEqual(stream["video_url"], "http://v720")
        self.assertEqual(stream["audio_url"], "http://audio")
        self.assertEqual(stream["video_headers"], {"User-Agent": "VAgent"})
        self.assertEqual(stream["audio_headers"], {"User-Agent": "AAgent"})

    def test_falls_back_to_combined_when_no_separate(self):
        formats = [fmt for fmt in sample_formats() if fmt["url"] in ("http://low", "http://audio")]
        with mock.patch.object(youtube_backend, "get_video_info", return_value={"formats": formats}):
            stream = youtube_backend.resolve_stream("http://watch", quality=720)
        self.assertEqual(stream["kind"], "direct")
        self.assertEqual(stream["url"], "http://low")

    def test_headers_to_string(self):
        self.assertEqual(
            youtube_backend.headers_to_string({"User-Agent": "Agent", "X-Test": "yes"}),
            "User-Agent: Agent\r\nX-Test: yes\r\n",
        )

    def test_entry_mapping_includes_description_and_thumbnail(self):
        video = youtube_backend._entry_to_video({
            "id": "abc", "title": "T", "uploader": "C", "url": "abc",
            "description": "Desc", "thumbnail": "http://thumb",
        })
        self.assertEqual(video["url"], "https://www.youtube.com/watch?v=abc")
        self.assertEqual(video["description"], "Desc")
        self.assertEqual(video["thumbnail"], "http://thumb")


class UpstreamHandler(BaseHTTPRequestHandler):
    DATA = bytes(range(256)) * 4
    last_headers = {}

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        UpstreamHandler.last_headers = dict(self.headers.items())
        if self.path == "/thumb":
            body = b"JPEGDATA"
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        data = self.DATA
        range_header = self.headers.get("Range")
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


class FakeProcess:
    def __init__(self, data=b"MUXDATA", error=b""):
        self.stdout = io.BytesIO(data)
        self.stderr = io.BytesIO(error)

    def wait(self):
        return 0


class BackendServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream = ThreadingHTTPServer(("127.0.0.1", 0), UpstreamHandler)
        cls.upstream_thread = threading.Thread(target=cls.upstream.serve_forever, daemon=True)
        cls.upstream_thread.start()
        cls.upstream_base = "http://127.0.0.1:{0}".format(cls.upstream.server_address[1])

        def fake_search(query, limit):
            return [{"id": "1", "title": query, "channel": "C", "url": "http://watch/1",
                     "duration": 61, "thumbnail": cls.upstream_base + "/thumb"}]

        def fake_resolve(url, quality):
            return {"kind": "direct", "url": cls.upstream_base + "/video",
                    "headers": {"User-Agent": "TestAgent", "X-YT": "yes"}, "ext": "mp4", "height": 360}

        cls.token = "secret-token"
        cls.direct_resolve = staticmethod(fake_resolve)
        cls.backend = BackendServer(("127.0.0.1", 0), cls.token,
                                    search_func=fake_search, resolve_func=fake_resolve)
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

    def test_thumbnail_proxy(self):
        path = "/api/thumb?url=" + self.upstream_base + "/thumb&token=" + self.token
        with self._get(path) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("Content-Type"), "image/jpeg")
            self.assertEqual(response.read(), b"JPEGDATA")

    def test_stream_forwards_yt_dlp_headers_and_range(self):
        path = "/api/stream?url=http://watch/1&quality=360&token=" + self.token
        with self._get(path, headers={"Range": "bytes=0-99"}) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.read(), UpstreamHandler.DATA[:100])
            sent_headers = {key.lower(): value for key, value in UpstreamHandler.last_headers.items()}
            self.assertEqual(sent_headers.get("user-agent"), "TestAgent")
            self.assertEqual(sent_headers.get("x-yt"), "yes", UpstreamHandler.last_headers)
            self.assertEqual(sent_headers.get("range"), "bytes=0-99")

    def test_stream_full_body_without_range(self):
        path = "/api/stream?url=http://watch/1&quality=360&token=" + self.token
        with self._get(path) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), UpstreamHandler.DATA)

    def test_mux_stream(self):
        self.backend.resolve_func = lambda url, quality: {
            "kind": "mux", "video_url": "http://v", "audio_url": "http://a",
            "video_headers": {}, "audio_headers": {},
        }
        try:
            with mock.patch.object(backend_server, "mux_mp4", return_value=FakeProcess()):
                path = "/api/stream?url=http://watch/1&quality=720&token=" + self.token
                with self._get(path) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers.get("Content-Type"), "video/mp4")
                    self.assertEqual(response.read(), b"MUXDATA")
        finally:
            self.backend.resolve_func = self.direct_resolve

    def test_mux_error_is_reported(self):
        self.backend.resolve_func = lambda url, quality: {
            "kind": "mux", "video_url": "http://v", "audio_url": "http://a",
            "video_headers": {}, "audio_headers": {},
        }
        try:
            with mock.patch.object(backend_server, "mux_mp4",
                                   return_value=FakeProcess(data=b"", error=b"bad stream")):
                path = "/api/stream?url=http://watch/2&quality=720&token=" + self.token
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    self._get(path)
                self.assertEqual(ctx.exception.code, 502)
                self.assertIn("bad stream", ctx.exception.read().decode())
        finally:
            self.backend.resolve_func = self.direct_resolve


if __name__ == "__main__":
    unittest.main()
