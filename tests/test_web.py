"""Tests for spotify2text.web local Web UI and JSON API."""

from __future__ import annotations

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any

from spotify2text import __version__
from spotify2text.fetchers import PlaylistNotFoundError
from spotify2text.models import Playlist, Track
from spotify2text.parser import InvalidSpotifyLinkError
from spotify2text.web import WebAppServer


def _sample_playlist() -> Playlist:
    return Playlist(
        playlist_id="67aGGBTJ6cCpXWBVPm0kmg",
        name="Test Punk Setlist",
        owner="Tester",
        url="https://open.spotify.com/playlist/67aGGBTJ6cCpXWBVPm0kmg",
        source="embed",
        tracks=[
            Track(
                position=1,
                title="Holiday in Cambodia",
                artists=["Dead Kennedys"],
                album="Fresh Fruit",
                duration_ms=224866,
                release_date="1980-09-02",
                explicit=False,
                track_id="6capuHDLxgoUUjDD0UhAgN",
                uri="spotify:track:6capuHDLxgoUUjDD0UhAgN",
                url="https://open.spotify.com/track/6capuHDLxgoUUjDD0UhAgN",
            )
        ],
    )


class TestWebServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.export_dir = Path(self.tmp_dir.name) / "exports"
        self.env_dir = Path(self.tmp_dir.name) / "env"
        self.env_dir.mkdir()

        def fake_fetcher(url: str, **_kwargs: Any) -> Playlist:
            if "notfound" in url:
                raise PlaylistNotFoundError("Playlist not found")
            if "badurl" in url:
                raise InvalidSpotifyLinkError("Invalid Spotify link")
            return _sample_playlist()

        self.server = WebAppServer(
            ("127.0.0.1", 0),
            export_dir=self.export_dir,
            env_dir=self.env_dir,
            fetcher=fake_fetcher,
        )
        self.host, self.port = self.server.server_address[:2]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.tmp_dir.cleanup()

    def _request(
        self,
        path: str,
        *,
        method: str = "GET",
        payload: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
        raw_body: bytes | None = None,
    ) -> tuple[int, dict[str, str], str]:
        data = raw_body
        headers: dict[str, str] = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if extra_headers:
            headers.update(extra_headers)

        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            conn.request(method, path, body=data, headers=headers)
            resp = conn.getresponse()
            body = resp.read().decode("utf-8")
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, resp_headers, body
        finally:
            conn.close()

    def test_static_assets_served(self) -> None:
        status, headers, html_body = self._request("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("content-type", ""))
        self.assertEqual(headers.get("x-frame-options"), "DENY")
        self.assertIn("default-src 'self'", headers.get("content-security-policy", ""))
        self.assertIn("spotify2text", html_body)

        status_css, headers_css, _ = self._request("/static/style.css")
        self.assertEqual(status_css, 200)
        self.assertIn("text/css", headers_css.get("content-type", ""))

        status_js, _, js_body = self._request("/static/app.js")
        self.assertEqual(status_js, 200)
        self.assertIn("/api/convert", js_body)

    def test_csrf_origin_content_type_and_host_rebinding_blocked(self) -> None:
        # 1. Non-JSON Content-Type rejected (blocks simple cross-origin form/text/plain CSRF)
        status_ct, _, _ = self._request(
            "/api/settings",
            method="POST",
            raw_body=b'{"clear": true}',
            extra_headers={"Content-Type": "text/plain"},
        )
        self.assertEqual(status_ct, 415)

        # 2. Cross-origin Origin header rejected
        status_origin, _, _ = self._request(
            "/api/settings",
            method="POST",
            payload={"clear": True},
            extra_headers={"Origin": "https://evil.example"},
        )
        self.assertEqual(status_origin, 403)

        # 3. Cross-origin Referer without Origin rejected
        status_ref, _, _ = self._request(
            "/api/save",
            method="POST",
            payload={"filename": "x", "format": "text", "content": "hi"},
            extra_headers={"Referer": "https://evil.example/page"},
        )
        self.assertEqual(status_ref, 403)

        # 4. DNS rebinding Host header rejected on loopback server
        status_host, _, _ = self._request(
            "/api/status",
            method="GET",
            extra_headers={"Host": "rebind.evil.example:8765"},
        )
        self.assertEqual(status_host, 403)

    def test_api_status_never_leaks_secrets(self) -> None:
        (self.env_dir / ".env").write_text(
            "SPOTIFY_CLIENT_ID=id_1234567890ab\nSPOTIFY_CLIENT_SECRET=top_secret_val\n",
            encoding="utf-8",
        )
        status, _, body = self._request("/api/status")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["version"], __version__)
        self.assertTrue(data["has_api_credentials"])
        self.assertTrue(data["has_client_secret"])
        self.assertNotIn("client_secret", data)
        self.assertNotIn("access_token", data)
        self.assertNotIn("top_secret_val", body)

    def test_api_convert_success_and_errors(self) -> None:
        status, _, body = self._request(
            "/api/convert",
            method="POST",
            payload={"url": "https://open.spotify.com/playlist/67aGGBTJ6cCpXWBVPm0kmg"},
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["playlist"]["name"], "Test Punk Setlist")
        self.assertEqual(data["suggested_filename"], "test-punk-setlist")
        self.assertIn("1. Dead Kennedys - Holiday in Cambodia", data["outputs"]["text"])
        self.assertIn("Holiday in Cambodia", data["outputs"]["csv"])
        self.assertEqual(json.loads(data["outputs"]["json"])["fetched_tracks"], 1)

        # Missing URL -> 400
        status_empty, _, _ = self._request("/api/convert", method="POST", payload={"url": ""})
        self.assertEqual(status_empty, 400)

        # Invalid link -> 400
        status_bad, _, _ = self._request("/api/convert", method="POST", payload={"url": "badurl"})
        self.assertEqual(status_bad, 400)

        # Not found -> 404
        status_nf, _, _ = self._request("/api/convert", method="POST", payload={"url": "notfound"})
        self.assertEqual(status_nf, 404)

    def test_api_save_writes_file_and_blocks_traversal(self) -> None:
        status, _, body = self._request(
            "/api/save",
            method="POST",
            payload={
                "filename": "../../Evil Playlist!!",
                "format": "plaintext",
                "content": "Dead Kennedys - Holiday in Cambodia\n",
            },
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["filename"], "evil-playlist.txt")
        saved_file = self.export_dir / "evil-playlist.txt"
        self.assertTrue(saved_file.is_file())
        self.assertEqual(saved_file.read_text(encoding="utf-8"), "Dead Kennedys - Holiday in Cambodia\n")

    def test_api_settings_saves_and_clears_without_leaking_secrets(self) -> None:
        status, _, body = self._request(
            "/api/settings",
            method="POST",
            payload={
                "client_id": "abcd12345678wxyz",
                "client_secret": "very_secret_spotify_key",
            },
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(data["ok"])
        self.assertTrue(data["has_api_credentials"])
        self.assertEqual(data["client_id_masked"], "abcd••••wxyz")
        self.assertNotIn("very_secret_spotify_key", body)

        env_file = self.env_dir / ".env"
        self.assertTrue(env_file.is_file())
        self.assertIn("SPOTIFY_CLIENT_SECRET=very_secret_spotify_key", env_file.read_text(encoding="utf-8"))

        status_clear, _, clear_body = self._request(
            "/api/settings",
            method="POST",
            payload={"clear": True},
        )
        self.assertEqual(status_clear, 200)
        self.assertNotIn("SPOTIFY_CLIENT_SECRET", env_file.read_text(encoding="utf-8"))
        self.assertTrue(json.loads(clear_body)["ok"])


if __name__ == "__main__":
    unittest.main()
