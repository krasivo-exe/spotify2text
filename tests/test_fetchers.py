"""Tests for spotify2text.fetchers."""

from __future__ import annotations

import json
import unittest
from typing import Any

from spotify2text.fetchers import (
    PlaylistNotFoundError,
    SpotifyAuthError,
    SpotifyFetchError,
    fetch_playlist,
    fetch_playlist_api,
    fetch_playlist_embed,
    parse_embed_html,
)

SAMPLE_ID = "37i9dQZF1DXcBWIGoYBM5M"


def _make_embed_html(entity: dict[str, Any] | None) -> str:
    payload = {"props": {"pageProps": {"state": {"data": {"entity": entity}}}}}
    return (
        "<!doctype html><html><head></head><body>"
        f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script>'
        "</body></html>"
    )


class TestEmbedFetcher(unittest.TestCase):
    def test_parse_modern_embed_schema(self) -> None:
        html_doc = _make_embed_html(
            {
                "name": "Chill Vibes &amp; Lo-Fi",
                "subtitle": "Alex",
                "trackList": [
                    {
                        "title": "Midnight City",
                        "subtitle": "M83",
                        "duration": 243960,
                        "uri": "spotify:track:1eyzqe2QqGZUmfcPZtrIyt",
                        "isExplicit": False,
                    },
                    {
                        "title": "Get Lucky",
                        "subtitle": "Daft Punk,\u00a0Pharrell Williams,\u00a0Nile Rodgers",
                        "duration": 248413,
                        "uri": "spotify:track:2Foc5Q5nqNiosCNqttzHof",
                        "isExplicit": False,
                    },
                ],
            }
        )

        playlist = parse_embed_html(html_doc, SAMPLE_ID)
        self.assertEqual(playlist.name, "Chill Vibes & Lo-Fi")
        self.assertEqual(playlist.owner, "Alex")
        self.assertEqual(playlist.source, "embed")
        self.assertFalse(playlist.truncated)
        self.assertEqual(len(playlist.tracks), 2)

        t1, t2 = playlist.tracks
        self.assertEqual(t1.position, 1)
        self.assertEqual(t1.title, "Midnight City")
        self.assertEqual(t1.artists, ["M83"])
        self.assertEqual(t1.duration, "4:03")
        self.assertEqual(t1.track_id, "1eyzqe2QqGZUmfcPZtrIyt")
        self.assertEqual(t1.url, "https://open.spotify.com/track/1eyzqe2QqGZUmfcPZtrIyt")

        self.assertEqual(t2.artists, ["Daft Punk", "Pharrell Williams", "Nile Rodgers"])

    def test_parse_alt_embed_schema_and_truncation(self) -> None:
        tracks = [
            {
                "name": f"Song {i}",
                "artists": [{"name": f"Artist {i}"}],
                "album": {"name": f"Album {i}", "releaseDate": "2025-05-01"},
                "durationMs": 180000,
                "uri": f"spotify:track:{'A' * 20}{i:02d}",
                "explicit": True,
            }
            for i in range(100)
        ]
        html_doc = _make_embed_html({"title": "Big Playlist", "trackList": tracks})
        playlist = parse_embed_html(html_doc, SAMPLE_ID)

        self.assertEqual(playlist.name, "Big Playlist")
        self.assertEqual(len(playlist.tracks), 100)
        self.assertTrue(playlist.truncated)
        self.assertEqual(playlist.tracks[0].album, "Album 0")
        self.assertEqual(playlist.tracks[0].release_date, "2025-05-01")
        self.assertTrue(playlist.tracks[0].explicit)

    def test_embed_404_and_missing_script(self) -> None:
        def fake_404(*_args: Any) -> tuple[int, str]:
            return 404, "Not found"

        with self.assertRaises(PlaylistNotFoundError):
            fetch_playlist_embed(SAMPLE_ID, http_request=fake_404)

        with self.assertRaises(SpotifyFetchError):
            parse_embed_html("<html><body>No data</body></html>", SAMPLE_ID)

        with self.assertRaises(PlaylistNotFoundError):
            parse_embed_html(_make_embed_html(None), SAMPLE_ID)


class TestApiFetcher(unittest.TestCase):
    def test_api_pagination_with_client_credentials_and_items_endpoint(self) -> None:
        calls: list[tuple[str, str]] = []

        def fake_http(
            url: str,
            headers: dict[str, str],
            data: bytes | None,
            method: str,
            timeout: float,
        ) -> tuple[int, str]:
            calls.append((method, url))
            if url == "https://accounts.spotify.com/api/token":
                self.assertEqual(method, "POST")
                return 200, json.dumps({"access_token": "tok_123", "token_type": "Bearer"})

            self.assertEqual(headers.get("Authorization"), "Bearer tok_123")
            if "/v1/playlists/" in url and "/items" not in url and "/tracks" not in url:
                return 200, json.dumps(
                    {
                        "id": SAMPLE_ID,
                        "name": "API Playlist",
                        "description": "Full list",
                        "owner": {"display_name": "DJ Bot"},
                        "external_urls": {"spotify": f"https://open.spotify.com/playlist/{SAMPLE_ID}"},
                    }
                )
            if url.endswith("/items?limit=100"):
                return 200, json.dumps(
                    {
                        "total": 2,
                        "next": f"https://api.spotify.com/v1/playlists/{SAMPLE_ID}/items?offset=1&limit=100",
                        "items": [
                            {
                                "added_at": "2026-01-01T00:00:00Z",
                                "item": {
                                    "type": "track",
                                    "id": "4iV5W9uYEdYUVa79Axb7Rh",
                                    "uri": "spotify:track:4iV5W9uYEdYUVa79Axb7Rh",
                                    "name": "First Track",
                                    "duration_ms": 205000,
                                    "explicit": True,
                                    "artists": [{"name": "Band A"}, {"name": "Feat B"}],
                                    "album": {"name": "Debut", "release_date": "2024-03-10"},
                                    "external_urls": {
                                        "spotify": "https://open.spotify.com/track/4iV5W9uYEdYUVa79Axb7Rh"
                                    },
                                },
                            },
                            {"item": None},  # unavailable track skipped
                        ],
                    }
                )
            if "offset=1" in url:
                return 200, json.dumps(
                    {
                        "total": 2,
                        "next": None,
                        "items": [
                            {
                                "item": {
                                    "type": "episode",
                                    "id": "512ojhOuo1ktJprKbVcKyQ",
                                    "uri": "spotify:episode:512ojhOuo1ktJprKbVcKyQ",
                                    "name": "Bonus Episode",
                                    "duration_ms": 3665000,
                                    "explicit": False,
                                    "release_date": "2026-02-01",
                                    "show": {"name": "Tech Pod", "publisher": "Pod Network"},
                                }
                            }
                        ],
                    }
                )
            return 500, "unexpected url"

        playlist = fetch_playlist_api(
            SAMPLE_ID,
            client_id="cid",
            client_secret="csec",
            http_request=fake_http,
        )
        self.assertEqual(playlist.name, "API Playlist")
        self.assertEqual(playlist.owner, "DJ Bot")
        self.assertEqual(playlist.source, "api")
        self.assertFalse(playlist.truncated)
        self.assertEqual(len(playlist.tracks), 2)
        self.assertEqual(playlist.tracks[0].artists, ["Band A", "Feat B"])
        self.assertEqual(playlist.tracks[0].album, "Debut")
        self.assertEqual(playlist.tracks[0].release_date, "2024-03-10")
        self.assertEqual(playlist.tracks[1].title, "Bonus Episode")
        self.assertEqual(playlist.tracks[1].artists, ["Pod Network"])
        self.assertEqual(playlist.tracks[1].duration, "1:01:05")

    def test_api_falls_back_from_items_to_tracks_endpoint(self) -> None:
        def fake_http(
            url: str,
            headers: dict[str, str],
            data: bytes | None,
            method: str,
            timeout: float,
        ) -> tuple[int, str]:
            if "/items" in url:
                return 404, json.dumps({"error": {"status": 404, "message": "Not found"}})
            if "/tracks" in url:
                return 200, json.dumps(
                    {
                        "total": 1,
                        "next": None,
                        "items": [
                            {
                                "track": {
                                    "id": "4iV5W9uYEdYUVa79Axb7Rh",
                                    "uri": "spotify:track:4iV5W9uYEdYUVa79Axb7Rh",
                                    "name": "Legacy Track",
                                    "duration_ms": 120000,
                                    "artists": [{"name": "Classic Artist"}],
                                    "album": {"name": "Old Album"},
                                }
                            }
                        ],
                    }
                )
            return 200, json.dumps({"id": SAMPLE_ID, "name": "Legacy PL"})

        playlist = fetch_playlist_api(SAMPLE_ID, access_token="direct_tok", http_request=fake_http)
        self.assertEqual(len(playlist.tracks), 1)
        self.assertEqual(playlist.tracks[0].title, "Legacy Track")

    def test_auto_mode_falls_back_to_embed_on_editorial_404(self) -> None:
        warnings: list[str] = []

        def fake_http(
            url: str,
            headers: dict[str, str],
            data: bytes | None,
            method: str,
            timeout: float,
        ) -> tuple[int, str]:
            if "api.spotify.com" in url:
                return 404, json.dumps({"error": {"status": 404, "message": "Resource not found"}})
            if "open.spotify.com/embed/playlist/" in url:
                return 200, _make_embed_html(
                    {
                        "name": "Today's Top Hits",
                        "subtitle": "Spotify",
                        "trackList": [{"title": "Hit Song", "subtitle": "Pop Star", "duration": 195000}],
                    }
                )
            return 500, "unexpected"

        playlist = fetch_playlist(
            f"https://open.spotify.com/playlist/{SAMPLE_ID}",
            source="auto",
            access_token="user_tok",
            on_warning=warnings.append,
            http_request=fake_http,
        )
        self.assertEqual(playlist.source, "embed")
        self.assertEqual(playlist.name, "Today's Top Hits")
        self.assertEqual(len(warnings), 1)
        self.assertIn("falling back to public embed", warnings[0])

    def test_api_requires_credentials(self) -> None:
        with self.assertRaises(SpotifyAuthError):
            fetch_playlist_api(SAMPLE_ID)

    def test_api_rejects_untrusted_pagination_host(self) -> None:
        def fake_http(
            url: str,
            headers: dict[str, str],
            data: bytes | None,
            method: str,
            timeout: float,
        ) -> tuple[int, str]:
            if "/items" in url:
                return 200, json.dumps(
                    {
                        "total": 2,
                        "next": "https://evil.example/steal-token",
                        "items": [],
                    }
                )
            return 200, json.dumps({"id": SAMPLE_ID, "name": "PL"})

        with self.assertRaises(SpotifyFetchError) as ctx:
            fetch_playlist_api(SAMPLE_ID, access_token="secret_tok", http_request=fake_http)
        self.assertIn("unexpected pagination host", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
