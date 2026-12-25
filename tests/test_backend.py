import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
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
    def setUp(self):
        youtube_backend._VIDEO_INFO_CACHE.clear()
        youtube_backend._VIDEO_INFO_LOCKS.clear()
        youtube_backend._CHANNEL_INFO_CACHE.clear()

    def tearDown(self):
        youtube_backend._VIDEO_INFO_CACHE.clear()
        youtube_backend._VIDEO_INFO_LOCKS.clear()
        youtube_backend._CHANNEL_INFO_CACHE.clear()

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

    def test_quality_none_prefers_combined_direct(self):
        with mock.patch.object(youtube_backend, "get_video_info", return_value={"formats": sample_formats()}):
            stream = youtube_backend.resolve_stream("http://watch", quality=None)
        self.assertEqual(stream["kind"], "direct")
        self.assertEqual(stream["url"], "http://mid")

    def test_quality_240_uses_separate_mux_with_light_audio(self):
        formats = [
            {"ext": "mp4", "vcodec": "avc1.64001f", "acodec": "mp4a.40.2", "height": 360,
             "url": "http://low"},
            {"ext": "mp4", "vcodec": "avc1.6000c8", "acodec": "none", "height": 240,
             "url": "http://v240"},
            {"ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "abr": 128, "url": "http://audio_low"},
            {"ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "abr": 256, "url": "http://audio_high"},
        ]
        with mock.patch.object(youtube_backend, "get_video_info", return_value={"formats": formats}):
            stream = youtube_backend.resolve_stream("http://watch", quality=240)
        self.assertEqual(stream["kind"], "mux")
        self.assertEqual(stream["video_url"], "http://v240")
        self.assertEqual(stream["audio_url"], "http://audio_low")

    def test_quality_240_falls_back_to_lowest_combined(self):
        formats = [fmt for fmt in sample_formats() if fmt["url"] in ("http://low", "http://audio")]
        with mock.patch.object(youtube_backend, "get_video_info", return_value={"formats": formats}):
            stream = youtube_backend.resolve_stream("http://watch", quality=240)
        self.assertEqual(stream["kind"], "direct")
        self.assertEqual(stream["url"], "http://low")

    def test_separate_streams_filter_fps_codec_and_extension(self):
        formats = [
            {"ext": "mp4", "vcodec": "avc1.640028", "acodec": "mp4a.40.2", "height": 360, "url": "http://low"},
            {"ext": "mp4", "vcodec": "avc1.640028", "acodec": "none", "height": 720, "fps": 60, "url": "http://v60"},
            {"ext": "mp4", "vcodec": "avc1.640028", "acodec": "none", "height": 720, "fps": 30, "url": "http://v30"},
            {"ext": "webm", "vcodec": "avc1.640028", "acodec": "none", "height": 720, "fps": 30, "url": "http://webm"},
            {"ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "abr": 128, "url": "http://audio"},
        ]
        with mock.patch.object(youtube_backend, "get_video_info", return_value={"formats": formats}):
            stream = youtube_backend.resolve_stream("http://watch", quality=720)
        self.assertEqual(stream["kind"], "mux")
        self.assertEqual(stream["video_url"], "http://v30")

    def test_channel_videos_url(self):
        self.assertEqual(
            youtube_backend.channel_videos_url("https://www.youtube.com/@handle"),
            "https://www.youtube.com/@handle/videos",
        )
        self.assertEqual(
            youtube_backend.channel_videos_url("https://www.youtube.com/channel/UC123?x=1"),
            "https://www.youtube.com/channel/UC123/videos",
        )
        self.assertEqual(
            youtube_backend.channel_videos_url("https://www.youtube.com/@handle/videos"),
            "https://www.youtube.com/@handle/videos",
        )
        self.assertEqual(
            youtube_backend.channel_videos_url("https://www.youtube.com/@handle/streams"),
            "https://www.youtube.com/@handle/streams",
        )
        self.assertEqual(
            youtube_backend.channel_videos_url("https://www.youtube.com/@handle/shorts"),
            "https://www.youtube.com/@handle/shorts",
        )

    def test_normalize_url(self):
        self.assertEqual(
            youtube_backend._normalize_url("//yt3.ggpht.com/avatar.jpg"),
            "https://yt3.ggpht.com/avatar.jpg",
        )
        self.assertEqual(youtube_backend._normalize_url("https://example.com/a.jpg"), "https://example.com/a.jpg")
        self.assertEqual(youtube_backend._normalize_url(""), "")

    def test_youtube_uses_default_client_selection(self):
        options = youtube_backend._options()
        self.assertNotIn("extractor_args", options)

    def test_best_thumbnail_checks_thumbnails_in_reverse_order(self):
        entry = {
            "thumbnail": "",
            "thumbnails": [
                {"url": "http://example.com/first.jpg"},
                {"url": "not-a-url"},
                {"url": "//yt3.ggpht.com/last.jpg"},
            ],
        }
        self.assertEqual(
            youtube_backend._best_thumbnail(entry),
            "https://yt3.ggpht.com/last.jpg",
        )

    def test_cookiefile_options_and_cli_args(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cookies.txt"
            path.write_bytes(b"test-only-cookie-data")
            with mock.patch.object(youtube_backend, "COOKIES_PATH", path):
                options = youtube_backend._options()
                args = youtube_backend.cookies_cli_args()
            self.assertEqual(options["cookiefile"], str(path))
            self.assertEqual(args, ["--cookies", str(path)])
            path.write_bytes(b"")
            with mock.patch.object(youtube_backend, "COOKIES_PATH", path):
                options = youtube_backend._options()
                args = youtube_backend.cookies_cli_args()
            self.assertNotIn("cookiefile", options)
            self.assertEqual(args, [])

    def test_recommendations_use_trending_with_cookies(self):
        targets = []
        options_seen = []

        class FakeYdl:
            def __init__(self, options):
                options_seen.append(options)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, url, download=False):
                targets.append(url)
                return {"entries": [{"id": "trending", "title": "Trending", "url": "http://watch/trending"}]}

        fake_module = mock.Mock()
        fake_module.YoutubeDL = FakeYdl
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cookies.txt"
            path.write_bytes(b"test-only-cookie-data")
            with mock.patch.object(youtube_backend, "COOKIES_PATH", path), \
                    mock.patch.object(youtube_backend, "_ydl", return_value=fake_module):
                videos = youtube_backend.get_recommendations(15)
        self.assertEqual(targets, ["ytsearch15:trending videos"])
        self.assertEqual(options_seen[0]["cookiefile"], str(path))
        self.assertEqual(options_seen[0]["extract_flat"], "in_playlist")
        self.assertEqual(videos[0]["id"], "trending")

    def test_recommendations_delegate_to_trending(self):
        with mock.patch.object(youtube_backend, "search_videos", return_value=[{"id": "trending"}]) as search:
            videos = youtube_backend.get_recommendations(15)
        search.assert_called_once_with("trending videos", 15)
        self.assertEqual(videos[0]["id"], "trending")

    def test_format_subscribers(self):
        self.assertEqual(youtube_backend.format_subscribers(1200000), "1.2M подписчиков")
        self.assertEqual(youtube_backend.format_subscribers(1500), "1.5K подписчиков")
        self.assertEqual(youtube_backend.format_subscribers(125000), "125K подписчиков")
        self.assertEqual(youtube_backend.format_subscribers(42), "42 подписчиков")
        self.assertEqual(youtube_backend.format_subscribers(None), "")
        self.assertEqual(youtube_backend.format_subscribers(0), "")

    def test_video_info_zero_subscribers_is_empty(self):
        class FakeYdl:
            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, url, download=False):
                return {
                    "id": "zero-subscribers",
                    "title": "Video",
                    "channel_id": "UC123",
                    "channel_follower_count": 0,
                    "formats": [],
                }

        fake_module = mock.Mock()
        fake_module.YoutubeDL = FakeYdl
        with mock.patch.object(youtube_backend, "_ydl", return_value=fake_module), \
                mock.patch.object(youtube_backend, "get_channel_info", return_value={"followers": 0, "subscriber_count": ""}):
            info = youtube_backend.get_video_info("https://www.youtube.com/watch?v=zero-subscribers")
        self.assertEqual(info["subscriber_count"], "")

    def test_channel_base_url(self):
        self.assertEqual(
            youtube_backend.channel_base_url("https://www.youtube.com/@handle/videos"),
            "https://www.youtube.com/@handle",
        )
        self.assertEqual(
            youtube_backend.channel_base_url("https://www.youtube.com/channel/UC123/"),
            "https://www.youtube.com/channel/UC123",
        )

    def test_flatten_channel_entries_selects_video_tab(self):
        entries = [
            {"title": "Home", "entries": [{"id": "home", "title": "Home video"}]},
            {"title": "Videos", "entries": [{"id": "v1", "title": "V1"}, {"id": "v2", "title": "V2"}]},
            {"id": "v3", "title": "V3"},
        ]
        flattened = youtube_backend._flatten_channel_entries(entries)
        self.assertEqual([item["id"] for item in flattened], ["v1", "v2", "v3"])

    def test_get_channel_videos_uses_videos_tab_and_flattens_entries(self):
        targets = []

        class FakeYdl:
            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, url, download=False):
                targets.append(url)
                return {
                    "entries": [{
                        "title": "Videos",
                        "entries": [{"id": "v1", "title": "Video 1", "url": "http://watch/v1"}],
                    }]
                }

        fake_module = mock.Mock()
        fake_module.YoutubeDL = FakeYdl
        with mock.patch.object(youtube_backend, "_ydl", return_value=fake_module):
            videos = youtube_backend.get_channel_videos("https://www.youtube.com/@handle")
        self.assertEqual(targets, ["https://www.youtube.com/@handle/videos"])
        self.assertEqual([video["id"] for video in videos], ["v1"])

    def test_search_videos_uses_requested_fetch_limit_and_flat_playlist(self):
        targets = []
        options_seen = []

        class FakeYdl:
            def __init__(self, options):
                options_seen.append(options)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, url, download=False):
                targets.append(url)
                return {"entries": []}

        fake_module = mock.Mock()
        fake_module.YoutubeDL = FakeYdl
        with mock.patch.object(youtube_backend, "_ydl", return_value=fake_module):
            youtube_backend.search_videos("test", 15)
            youtube_backend.search_videos("test", 30)
        self.assertEqual(targets, ["ytsearch15:test", "ytsearch30:test"])
        self.assertTrue(all(item["extract_flat"] == "in_playlist" for item in options_seen))

    def test_get_video_info_uses_uploader_url_and_normalizes_avatar(self):
        class FakeYdl:
            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, url, download=False):
                return {
                    "id": "v1",
                    "title": "Video",
                    "uploader_url": "https://www.youtube.com/@channel",
                    "author_thumbnail": "//yt3.ggpht.com/avatar.jpg",
                    "formats": [],
                }

        fake_module = mock.Mock()
        fake_module.YoutubeDL = FakeYdl
        with mock.patch.object(youtube_backend, "_ydl", return_value=fake_module):
            info = youtube_backend.get_video_info("https://www.youtube.com/watch?v=v1")
        self.assertEqual(info["channel_url"], "https://www.youtube.com/@channel")
        self.assertEqual(info["channel_thumbnail"], "https://yt3.ggpht.com/avatar.jpg")
        self.assertEqual(info["channel_avatar"], info["channel_thumbnail"])

    def test_video_info_cache_is_shared_with_resolve_stream(self):
        calls = []

        class FakeYdl:
            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, url, download=False):
                calls.append(url)
                return {
                    "id": "cached",
                    "title": "Cached video",
                    "channel_id": "UC123",
                    "channel_follower_count": 125000,
                    "formats": sample_formats(),
                }

        fake_module = mock.Mock()
        fake_module.YoutubeDL = FakeYdl
        with mock.patch.object(youtube_backend, "_ydl", return_value=fake_module):
            first = youtube_backend.get_video_info("https://www.youtube.com/watch?v=cached")
            second = youtube_backend.get_video_info("https://www.youtube.com/watch?v=cached&feature=share")
            stream = youtube_backend.resolve_stream("https://www.youtube.com/watch?v=cached", 360)
        self.assertEqual(len(calls), 1)
        self.assertIs(first, second)
        self.assertEqual(first["channel_url"], "https://www.youtube.com/channel/UC123")
        self.assertEqual(stream["kind"], "direct")

    def test_video_info_subscriber_count_from_metadata(self):
        class FakeYdl:
            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, url, download=False):
                return {
                    "id": "subscriber-video",
                    "title": "Video",
                    "channel_id": "UC123",
                    "channel_follower_count": 125000,
                    "formats": [],
                }

        fake_module = mock.Mock()
        fake_module.YoutubeDL = FakeYdl
        with mock.patch.object(youtube_backend, "_ydl", return_value=fake_module):
            info = youtube_backend.get_video_info("https://www.youtube.com/watch?v=subscriber-video")
        self.assertEqual(info["subscriber_count"], "125K подписчиков")
        self.assertEqual(info["channel_url"], "https://www.youtube.com/channel/UC123")

    def test_video_info_subscriber_count_falls_back_to_channel_info(self):
        class FakeYdl:
            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, url, download=False):
                return {
                    "id": "fallback-subscriber",
                    "title": "Video",
                    "channel_id": "UC123",
                    "formats": [],
                }

        fake_module = mock.Mock()
        fake_module.YoutubeDL = FakeYdl
        with mock.patch.object(youtube_backend, "_ydl", return_value=fake_module), \
                mock.patch.object(youtube_backend, "get_channel_info", return_value={"followers": 125000}) as channel_info:
            info = youtube_backend.get_video_info("https://www.youtube.com/watch?v=fallback-subscriber")
        self.assertEqual(info["subscriber_count"], "125K подписчиков")
        channel_info.assert_called_once_with("https://www.youtube.com/channel/UC123")

    def test_js_runtimes_prefer_node_and_quickjs_over_deno(self):
        paths = {"node": "/usr/bin/node", "qjs": "/usr/bin/qjs", "deno": "/usr/bin/deno"}
        with mock.patch.object(youtube_backend.shutil, "which", side_effect=lambda name: paths.get(name)):
            options = youtube_backend._options()
            cli_args = youtube_backend.js_runtime_cli_args()
        self.assertEqual(
            options["js_runtimes"],
            {
                "node": {"path": "/usr/bin/node"},
                "quickjs": {"path": "/usr/bin/qjs"},
            },
        )
        self.assertNotIn("deno", options["js_runtimes"])
        self.assertEqual(cli_args[0], "--no-js-runtimes")
        self.assertIn("node:/usr/bin/node", cli_args)
        self.assertIn("quickjs:/usr/bin/qjs", cli_args)
        self.assertFalse(any("deno" in item for item in cli_args))

    def test_related_videos_exclude_current_video(self):
        results = [
            {"id": "current", "title": "Current"},
            {"id": "r1", "title": "Related 1"},
            {"id": "r2", "title": "Related 2"},
        ]
        with mock.patch.object(youtube_backend, "search_videos", return_value=results):
            related = youtube_backend.get_related_videos({"id": "current", "title": "Current"}, limit=2)
        self.assertEqual([item["id"] for item in related], ["r1", "r2"])

    def test_format_video_count(self):
        self.assertEqual(youtube_backend.format_video_count(145), "145 видео")
        self.assertEqual(youtube_backend.format_video_count(0), "0 видео")

    def test_headers_to_string(self):
        self.assertEqual(
            youtube_backend.headers_to_string({"User-Agent": "Agent", "X-Test": "yes"}),
            "User-Agent: Agent\r\nX-Test: yes\r\n",
        )

    def test_entry_mapping_builds_jpeg_thumbnail(self):
        video = youtube_backend._entry_to_video({
            "id": "abc", "title": "T", "uploader": "C", "url": "abc",
            "description": "Desc", "thumbnail": "http://webp-thumb",
        })
        self.assertEqual(video["url"], "https://www.youtube.com/watch?v=abc")
        self.assertEqual(video["thumbnail"], "https://i.ytimg.com/vi/abc/hqdefault.jpg")
        self.assertEqual(video["description"], "Desc")

    def test_entry_mapping_falls_back_to_entry_thumbnail_without_id(self):
        video = youtube_backend._entry_to_video({"title": "T", "thumbnail": "http://fallback"})
        self.assertEqual(video["thumbnail"], "http://fallback")


class YtdlpCommandTests(unittest.TestCase):
    def test_yt_dlp_mux_command_uses_quality_and_faststart(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "cache.mp4"
            cookies = Path(tmp) / "cookies.txt"
            cookies.write_bytes(b"test-only-cookie-data")

            def fake_run(command, stdout=None, stderr=None, env=None):
                index = command.index("-o")
                Path(command[index + 1]).write_bytes(b"MP4")
                return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

            with mock.patch.object(backend_server, "COOKIES_PATH", cookies), \
                    mock.patch.object(backend_server.subprocess, "run", side_effect=fake_run) as run:
                backend_server.yt_dlp_mux_to_file("http://watch/1", "720", output)
            command = run.call_args[0][0]
            selector = command[command.index("-f") + 1]
            self.assertIn("height<=720", selector)
            self.assertIn("fps<=30", selector)
            self.assertIn("--merge-output-format", command)
            self.assertIn("ffmpeg:-movflags +faststart", command)
            self.assertEqual(
                command[command.index("-S") + 1],
                "vcodec:h264,res:720,fps:30,acodec:m4a",
            )
            self.assertNotIn("--extractor-args", command)
            self.assertIn("--cookies", command)
            self.assertEqual(command[command.index("--cookies") + 1], str(cookies))
            self.assertEqual(
                run.call_args[1]["env"]["DENO_V8_FLAGS"],
                "--max-old-space-size=512",
            )
            self.assertTrue(output.exists())

    def test_yt_dlp_mux_error_contains_stderr(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "cache.mp4"
            failed = subprocess.CompletedProcess(
                ["yt-dlp"], 1, stdout=b"", stderr=b"bad stream stderr"
            )
            with mock.patch.object(backend_server.subprocess, "run", return_value=failed):
                with self.assertRaises(youtube_backend.BackendError) as ctx:
                    backend_server.yt_dlp_mux_to_file("http://watch/1", "720", output)
            self.assertIn("bad stream stderr", str(ctx.exception))


class VideoInfoCacheTests(unittest.TestCase):
    def test_stream_lock_is_per_url_and_quality(self):
        backend = BackendServer(("127.0.0.1", 0), "token")
        try:
            lock = backend.get_stream_lock("http://watch/1", "360")
            self.assertIs(lock, backend.get_stream_lock("http://watch/1", "360"))
            self.assertIsNot(lock, backend.get_stream_lock("http://watch/1", "720"))
            self.assertIsNot(lock, backend.get_stream_lock("http://watch/2", "360"))
        finally:
            backend.server_close()

    def test_shared_cache_avoids_requests_across_qualities(self):
        calls = []
        info = {"id": "v1", "formats": sample_formats()}

        def fake_info(url):
            calls.append(url)
            return info

        backend = BackendServer(("127.0.0.1", 0), "token", info_func=fake_info)
        try:
            backend.resolve_cached("https://www.youtube.com/watch?v=v1", 360)
            backend.resolve_cached("https://www.youtube.com/watch?v=v1&feature=share", 720)
            self.assertEqual(len(calls), 1)
            cached = backend.video_info("https://www.youtube.com/watch?v=v1")
            cached["formats"].clear()
            self.assertTrue(backend.video_info("https://www.youtube.com/watch?v=v1")["formats"])
        finally:
            backend.server_close()


class ChannelMetadataTests(unittest.TestCase):
    def setUp(self):
        youtube_backend._CHANNEL_INFO_CACHE.clear()
        youtube_backend._VIDEO_INFO_LOCKS.clear()

    def tearDown(self):
        youtube_backend._CHANNEL_INFO_CACHE.clear()
        youtube_backend._VIDEO_INFO_LOCKS.clear()

    def test_channel_info_falls_back_to_root_avatar_and_formats_counters(self):
        root_calls = []
        options_seen = []

        class FakeYdl:
            def __init__(self, options):
                options_seen.append(options)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, url, download=False):
                if url.endswith("/videos"):
                    return {
                        "playlist_count": 340,
                        "entries": [{"id": "v1"}, {"id": "v2"}],
                        "thumbnails": [],
                    }
                root_calls.append(url)
                if len(root_calls) == 1:
                    return {
                        "id": "UC1",
                        "title": "Channel",
                        "channel_follower_count": 125000,
                        "thumbnails": [],
                    }
                return {
                    "thumbnails": [
                        {"url": "http://example.com/old.jpg"},
                        {"url": "//yt3.ggpht.com/avatar.jpg"},
                    ]
                }

        fake_module = mock.Mock()
        fake_module.YoutubeDL = FakeYdl
        with mock.patch.object(youtube_backend, "_ydl", return_value=fake_module):
            info = youtube_backend.get_channel_info("https://www.youtube.com/channel/UC1/videos")
        self.assertEqual(info["thumbnail"], "https://yt3.ggpht.com/avatar.jpg")
        self.assertEqual(info["subscriber_count"], "125K подписчиков")
        self.assertEqual(info["video_count"], "340 видео")
        self.assertEqual(len(root_calls), 2)
        self.assertTrue(any(item.get("playlist_items") == "0" for item in options_seen))

    def test_channel_info_missing_subscribers_is_not_zero(self):
        for follower_count in (None, 0):
            with self.subTest(follower_count=follower_count):
                class FakeYdl:
                    def __init__(self, options):
                        pass

                    def __enter__(self):
                        return self

                    def __exit__(self, exc_type, exc, tb):
                        return False

                    def extract_info(self, url, download=False):
                        if url.endswith("/videos"):
                            return {"entries": [], "playlist_count": 0}
                        return {
                            "id": "UC1",
                            "title": "Channel",
                            "channel_follower_count": follower_count,
                            "thumbnail": "http://avatar",
                        }

                fake_module = mock.Mock()
                fake_module.YoutubeDL = FakeYdl
                with mock.patch.object(youtube_backend, "_ydl", return_value=fake_module):
                    info = youtube_backend._get_channel_info_uncached("https://www.youtube.com/channel/UC1")
                self.assertEqual(info["followers"], 0)
                self.assertEqual(info["subscriber_count"], "")

    def test_channel_info_uses_shared_cache(self):
        with mock.patch.object(
            youtube_backend,
            "_get_channel_info_uncached",
            return_value={"followers": 125000},
        ) as fetch:
            first = youtube_backend.get_channel_info("https://www.youtube.com/channel/UC123")
            second = youtube_backend.get_channel_info("https://www.youtube.com/channel/UC123/videos")
        self.assertEqual(fetch.call_count, 1)
        self.assertIs(first, second)

    def test_comments_include_avatar_and_like_count(self):
        class FakeYdl:
            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, url, download=False):
                return {
                    "comments": [{
                        "id": "c1",
                        "author": "Author",
                        "text": "Text",
                        "author_thumbnail": "//yt3.ggpht.com/comment.jpg",
                        "like_count": "7",
                    }]
                }

        fake_module = mock.Mock()
        fake_module.YoutubeDL = FakeYdl
        with mock.patch.object(youtube_backend, "_ydl", return_value=fake_module):
            comments = youtube_backend.get_comments("https://www.youtube.com/watch?v=v1")
        self.assertEqual(comments[0]["id"], "c1")
        self.assertEqual(comments[0]["author_thumbnail"], "https://yt3.ggpht.com/comment.jpg")
        self.assertEqual(comments[0]["like_count"], 7)


class UpstreamHandler(BaseHTTPRequestHandler):
    DATA = bytes(range(256)) * 4
    last_headers = {}
    last_path = ""

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        UpstreamHandler.last_headers = dict(self.headers.items())
        UpstreamHandler.last_path = self.path
        if self.path == "/thumb" or "default.jpg" in self.path:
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

        def fake_channel_search(query, limit):
            return [{"id": "chan1", "title": query + " channel", "url": "http://channel/1",
                     "thumbnail": cls.upstream_base + "/thumb", "description": "D"}]

        def fake_channel_videos(url, limit):
            return [
                {"id": str(i), "title": "video" + str(i), "channel": "C",
                 "url": "http://watch/" + str(i), "duration": 10}
                for i in range(3)
            ]

        cls.recommendation_calls = []

        def fake_recommendations(limit):
            cls.recommendation_calls.append(limit)
            return [
                {"id": str(i), "title": "recommendation" + str(i), "channel": "C",
                 "url": "http://watch/r" + str(i), "duration": 20}
                for i in range(4)
            ]

        cls.token = "secret-token"
        cls.direct_resolve = staticmethod(fake_resolve)
        cls.original_search = staticmethod(fake_search)
        cls.backend = BackendServer(
            ("127.0.0.1", 0), cls.token,
            search_func=fake_search, resolve_func=fake_resolve,
            channel_search_func=fake_channel_search, channel_videos_func=fake_channel_videos,
            recommendations_func=fake_recommendations,
        )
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

    def _send(self, method, path, data=None):
        request = urllib.request.Request(self.base + path, data=data, method=method)
        request.add_header("X-Api-Token", self.token)
        return urllib.request.urlopen(request, timeout=10)

    def test_info_endpoint_includes_metadata_related_and_comments(self):
        info = {
            "id": "v1", "title": "T", "channel": "C", "channel_url": "http://channel/1",
            "view_count": 123, "like_count": 4, "upload_date": "20240101", "description": "D",
            "formats": [{"ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "height": 360, "url": "http://low"}],
        }
        self.backend._info_cache.clear()
        with mock.patch.object(backend_server, "get_video_info", return_value=info) as get_info, \
                mock.patch.object(backend_server, "get_related_videos", return_value=[{"id": "r1", "title": "R"}]), \
                mock.patch.object(backend_server, "get_comments", return_value=[{"author": "A", "text": "C"}]):
            with self._get("/api/info?url=http://watch/1&token=" + self.token) as response:
                payload = json.loads(response.read().decode())
            with self._get("/api/info?url=http://watch/1&token=" + self.token) as response:
                json.loads(response.read().decode())
        self.assertEqual(payload["view_count"], 123)
        self.assertEqual(payload["like_count"], 4)
        self.assertEqual(payload["channel_url"], "http://channel/1")
        self.assertEqual(payload["related"][0]["id"], "r1")
        self.assertEqual(payload["comments"][0]["author"], "A")
        self.assertEqual(get_info.call_count, 1)

    def test_channel_info_endpoint(self):
        info = {"id": "c1", "title": "Channel", "url": "http://channel/1",
                "description": "D", "followers": 100, "subscriber_count": "100 подписчиков",
                "thumbnail": "https://yt3.ggpht.com/a.jpg"}
        self.backend._channel_info_cache.clear()
        with mock.patch.object(backend_server, "get_channel_info", return_value=info) as get_info:
            with self._get("/api/channel/info?url=http://channel/1&token=" + self.token) as response:
                payload = json.loads(response.read().decode())
            with self._get("/api/channel/info?url=http://channel/1&token=" + self.token) as response:
                json.loads(response.read().decode())
        self.assertEqual(payload["followers"], 100)
        self.assertEqual(payload["subscriber_count"], "100 подписчиков")
        self.assertEqual(payload["thumbnail"], "https://yt3.ggpht.com/a.jpg")
        self.assertEqual(get_info.call_count, 1)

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

    def test_account_cookies_status_save_and_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cookies.txt"
            with mock.patch.object(backend_server, "COOKIES_PATH", path):
                with self._get("/api/account/status?token=" + self.token) as response:
                    payload = json.loads(response.read().decode())
                self.assertFalse(payload["authenticated"])
                body = b"# Netscape HTTP Cookie File\n# test-only\n"
                with self._send("POST", "/api/account/cookies?token=" + self.token, body) as response:
                    payload = json.loads(response.read().decode())
                self.assertTrue(payload["authenticated"])
                self.assertTrue(path.exists())
                if os.name != "nt":
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                with self._get("/api/account/status?token=" + self.token) as response:
                    payload = json.loads(response.read().decode())
                self.assertTrue(payload["authenticated"])
                with self._send("DELETE", "/api/account/cookies?token=" + self.token) as response:
                    payload = json.loads(response.read().decode())
                self.assertFalse(payload["authenticated"])
                self.assertFalse(path.exists())

    def test_recommendations_pagination_and_cache(self):
        with self._get("/api/recommendations?offset=0&limit=2&token=" + self.token) as response:
            first = json.loads(response.read().decode())
        with self._get("/api/recommendations?offset=2&limit=2&token=" + self.token) as response:
            second = json.loads(response.read().decode())
        self.assertEqual(len(first["results"]), 2)
        self.assertTrue(first["has_more"])
        self.assertEqual(len(second["results"]), 2)
        self.assertFalse(second["has_more"])
        self.assertEqual(len(self.recommendation_calls), 1)
        self.assertEqual(self.recommendation_calls[0], 2)

    def test_search_pagination_uses_cache(self):
        calls = []

        def fake(query, limit):
            calls.append(query)
            return [
                {"id": str(i), "title": "item" + str(i), "channel": "C",
                 "url": "http://watch/" + str(i), "duration": 1}
                for i in range(5)
            ]

        self.backend.search_func = fake
        try:
            with self._get("/api/search?q=paged&offset=0&limit=2&token=" + self.token) as response:
                first = json.loads(response.read().decode())
            with self._get("/api/search?q=paged&offset=2&limit=2&token=" + self.token) as response:
                second = json.loads(response.read().decode())
            with self._get("/api/search?q=paged&offset=4&limit=2&token=" + self.token) as response:
                third = json.loads(response.read().decode())
            self.assertEqual([item["title"] for item in first["results"]], ["item0", "item1"])
            self.assertTrue(first["has_more"])
            self.assertEqual([item["title"] for item in second["results"]], ["item2", "item3"])
            self.assertTrue(second["has_more"])
            self.assertEqual([item["title"] for item in third["results"]], ["item4"])
            self.assertFalse(third["has_more"])
            self.assertEqual(len(calls), 1)
        finally:
            self.backend.search_func = self.original_search

    def test_channel_search(self):
        with self._get("/api/search?q=chan&type=channel&token=" + self.token) as response:
            payload = json.loads(response.read().decode())
            self.assertEqual(payload["results"][0]["id"], "chan1")
            self.assertEqual(payload["results"][0]["url"], "http://channel/1")

    def test_channel_videos_pagination(self):
        with self._get("/api/channel?url=http://channel/1&offset=0&limit=2&token=" + self.token) as response:
            first = json.loads(response.read().decode())
        with self._get("/api/channel?url=http://channel/1&offset=2&limit=2&token=" + self.token) as response:
            second = json.loads(response.read().decode())
        self.assertEqual(len(first["results"]), 2)
        self.assertTrue(first["has_more"])
        self.assertEqual(len(second["results"]), 1)
        self.assertFalse(second["has_more"])

    def test_thumbnail_proxy(self):
        path = "/api/thumb?url=" + self.upstream_base + "/thumb&token=" + self.token
        with self._get(path) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("Content-Type"), "image/jpeg")
            self.assertEqual(response.read(), b"JPEGDATA")

    def test_thumbnail_square_crop(self):
        path = "/api/thumb?url=" + self.upstream_base + "/thumb&square=1&token=" + self.token
        with mock.patch.object(backend_server, "resize_thumbnail_square", return_value=b"SQUARE"):
            with self._get(path) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers.get("Content-Type"), "image/jpeg")
                self.assertEqual(response.headers.get("Content-Length"), str(len(b"SQUARE")))
                self.assertEqual(response.read(), b"SQUARE")
        with mock.patch.object(backend_server, "resize_thumbnail_square", return_value=None):
            with self._get(path) as response:
                self.assertEqual(response.read(), b"JPEGDATA")

    def test_thumbnail_low_size_uses_mqdefault(self):
        path = ("/api/thumb?url=" + self.upstream_base + "/vi/abc/hqdefault.jpg"
                "&size=low&token=" + self.token)
        with self._get(path) as response:
            self.assertEqual(response.status, 200)
        self.assertIn("mqdefault.jpg", UpstreamHandler.last_path)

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

    def test_mux_stream_cached_file_with_range(self):
        self.backend.resolve_func = lambda url, quality: {
            "kind": "mux", "video_url": "http://v", "audio_url": "http://a",
            "video_headers": {}, "audio_headers": {},
        }
        calls = []

        def fake_mux(watch_url, quality, output_path):
            calls.append((watch_url, quality))
            Path(output_path).write_bytes(b"MUXDATA")

        try:
            with tempfile.TemporaryDirectory() as tmp:
                cache_dir = Path(tmp)
                old_file = cache_dir / "old.mp4"
                old_file.write_bytes(b"old")
                old_time = time.time() - 3600
                os.utime(old_file, (old_time, old_time))
                with mock.patch.object(backend_server, "CACHE_DIR", cache_dir), \
                        mock.patch.object(backend_server, "yt_dlp_mux_to_file", side_effect=fake_mux):
                    path = "/api/stream?url=http://watch/1&quality=720&token=" + self.token
                    with self._get(path) as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.headers.get("Content-Type"), "video/mp4")
                        self.assertEqual(response.headers.get("Content-Length"), str(len(b"MUXDATA")))
                        self.assertEqual(response.headers.get("Accept-Ranges"), "bytes")
                        self.assertEqual(response.read(), b"MUXDATA")
                    with self._get(path, headers={"Range": "bytes=0-2"}) as response:
                        self.assertEqual(response.status, 206)
                        self.assertEqual(response.read(), b"MUX")
                        self.assertEqual(response.headers.get("Content-Range"), "bytes 0-2/7")
                    self.assertEqual(len(calls), 1)
                    self.assertFalse(old_file.exists())
        finally:
            self.backend.resolve_func = self.direct_resolve

    def test_mux_error_is_reported(self):
        self.backend.resolve_func = lambda url, quality: {
            "kind": "mux", "video_url": "http://v", "audio_url": "http://a",
            "video_headers": {}, "audio_headers": {},
        }
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with mock.patch.object(backend_server, "CACHE_DIR", Path(tmp)), \
                        mock.patch.object(backend_server, "yt_dlp_mux_to_file",
                                          side_effect=youtube_backend.BackendError("bad stream")):
                    path = "/api/stream?url=http://watch/2&quality=720&token=" + self.token
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        self._get(path)
                    self.assertEqual(ctx.exception.code, 502)
                    self.assertIn("bad stream", ctx.exception.read().decode())
        finally:
            self.backend.resolve_func = self.direct_resolve


class TokenTests(unittest.TestCase):
    def test_generates_and_reuses_token_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config" / "token.txt"
            with mock.patch.object(backend_server, "TOKEN_PATH", path):
                token, source = backend_server.resolve_token("", "")
                self.assertEqual(source, "generated")
                self.assertEqual(len(token), 64)
                self.assertTrue(path.exists())
                again, second_source = backend_server.resolve_token("", "")
                self.assertEqual(second_source, "file")
                self.assertEqual(again, token)

    def test_cli_and_env_take_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "token.txt"
            with mock.patch.object(backend_server, "TOKEN_PATH", path):
                self.assertEqual(
                    backend_server.resolve_token("cli-token", ""),
                    ("cli-token", "cli"),
                )
                self.assertEqual(
                    backend_server.resolve_token("", "env-token"),
                    ("env-token", "env"),
                )
                self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
