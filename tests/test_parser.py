"""Tests for spotify2text.parser."""

from __future__ import annotations

import unittest

from spotify2text.parser import InvalidSpotifyLinkError, canonical_playlist_url, parse_playlist_id

SAMPLE_ID = "37i9dQZF1DXcBWIGoYBM5M"


class TestParsePlaylistId(unittest.TestCase):
    def test_standard_share_url(self) -> None:
        url = f"https://open.spotify.com/playlist/{SAMPLE_ID}?si=abcdef123456"
        self.assertEqual(parse_playlist_id(url), SAMPLE_ID)

    def test_url_without_scheme(self) -> None:
        url = f"open.spotify.com/playlist/{SAMPLE_ID}"
        self.assertEqual(parse_playlist_id(url), SAMPLE_ID)

    def test_intl_url(self) -> None:
        url = f"https://open.spotify.com/intl-fr/playlist/{SAMPLE_ID}?si=xyz"
        self.assertEqual(parse_playlist_id(url), SAMPLE_ID)

    def test_embed_url(self) -> None:
        url = f"https://open.spotify.com/embed/playlist/{SAMPLE_ID}?utm_source=generator"
        self.assertEqual(parse_playlist_id(url), SAMPLE_ID)

    def test_legacy_user_playlist_url(self) -> None:
        url = f"https://open.spotify.com/user/spotify/playlist/{SAMPLE_ID}"
        self.assertEqual(parse_playlist_id(url), SAMPLE_ID)

    def test_spotify_uri(self) -> None:
        self.assertEqual(parse_playlist_id(f"spotify:playlist:{SAMPLE_ID}"), SAMPLE_ID)
        self.assertEqual(parse_playlist_id(f"spotify:user:alice:playlist:{SAMPLE_ID}"), SAMPLE_ID)

    def test_bare_id_and_quotes(self) -> None:
        self.assertEqual(parse_playlist_id(SAMPLE_ID), SAMPLE_ID)
        self.assertEqual(parse_playlist_id(f'  "{SAMPLE_ID}"  '), SAMPLE_ID)

    def test_short_link_resolution(self) -> None:
        def fake_resolver(short_url: str) -> str:
            self.assertEqual(short_url, "https://spotify.link/abc123")
            return f"https://open.spotify.com/playlist/{SAMPLE_ID}?si=resolved"

        self.assertEqual(
            parse_playlist_id("https://spotify.link/abc123", resolve_redirect=fake_resolver),
            SAMPLE_ID,
        )

    def test_rejects_track_url_and_uri(self) -> None:
        with self.assertRaises(InvalidSpotifyLinkError) as ctx:
            parse_playlist_id(f"https://open.spotify.com/track/{SAMPLE_ID}")
        self.assertIn("track", str(ctx.exception))

        with self.assertRaises(InvalidSpotifyLinkError) as ctx2:
            parse_playlist_id(f"spotify:album:{SAMPLE_ID}")
        self.assertIn("album", str(ctx2.exception))

    def test_rejects_empty_and_garbage(self) -> None:
        for bad in ("", "   ", "https://example.com/playlist/123", "not-a-link", "12345"):
            with self.assertRaises(InvalidSpotifyLinkError):
                parse_playlist_id(bad)

    def test_canonical_url(self) -> None:
        self.assertEqual(
            canonical_playlist_url(SAMPLE_ID),
            f"https://open.spotify.com/playlist/{SAMPLE_ID}",
        )


if __name__ == "__main__":
    unittest.main()
