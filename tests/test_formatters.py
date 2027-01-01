"""Tests for spotify2text.formatters."""

from __future__ import annotations

import csv
import io
import json
import unittest

from spotify2text.formatters import format_csv, format_json, format_playlist, format_text
from spotify2text.models import Playlist, Track


def _sample_playlist() -> Playlist:
    return Playlist(
        playlist_id="37i9dQZF1DXcBWIGoYBM5M",
        name="Roadtrip Mix",
        owner="Taylor",
        url="https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
        source="embed",
        tracks=[
            Track(
                position=1,
                title='Hello, "World"',
                artists=["Artist A", "Artist B"],
                album="Album 1",
                duration_ms=215000,
                release_date="2023-06-01",
                explicit=False,
                track_id="1111111111111111111111",
                uri="spotify:track:1111111111111111111111",
                url="https://open.spotify.com/track/1111111111111111111111",
            ),
            Track(
                position=2,
                title="Café Nights",
                artists=["DJ Éclair"],
                duration_ms=None,
                explicit=None,
            ),
        ],
    )


class TestFormatters(unittest.TestCase):
    def test_format_text_default(self) -> None:
        out = format_text(_sample_playlist())
        lines = out.splitlines()
        self.assertEqual(lines[0], "# Roadtrip Mix (by Taylor, 2 tracks)")
        self.assertEqual(lines[1], "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
        self.assertEqual(lines[2], "")
        self.assertEqual(lines[3], '1. Artist A, Artist B - Hello, "World"')
        self.assertEqual(lines[4], "2. DJ Éclair - Café Nights")

    def test_format_text_plain_and_urls_and_template(self) -> None:
        pl = _sample_playlist()
        plain = format_text(pl, plain=True)
        self.assertEqual(
            plain,
            'Artist A, Artist B - Hello, "World"\nDJ Éclair - Café Nights\n',
        )

        with_urls = format_text(pl, include_header=False, include_urls=True)
        self.assertIn("(https://open.spotify.com/track/1111111111111111111111)", with_urls)
        self.assertNotIn("()", with_urls)

        custom = format_text(pl, include_header=False, template="{title} [{duration}] {unknown}")
        self.assertEqual(
            custom.splitlines()[0],
            'Hello, "World" [3:35] {unknown}',
        )

        padded = format_text(pl, include_header=False, template="{position:02d}. {title}")
        self.assertEqual(padded.splitlines()[0], '01. Hello, "World"')

    def test_template_blocks_attribute_traversal_and_huge_padding(self) -> None:
        pl = _sample_playlist()
        evil = format_text(
            pl,
            include_header=False,
            template="{position.__class__} {title:999999999} {position:02d}",
        )
        first_line = evil.splitlines()[0]
        self.assertIn("{position.__class__}", first_line)
        self.assertIn("{title:999999999}", first_line)
        self.assertTrue(first_line.endswith("01"))

    def test_format_json_pretty_and_compact(self) -> None:
        pl = _sample_playlist()
        pretty = format_json(pl)
        parsed = json.loads(pretty)
        self.assertEqual(parsed["name"], "Roadtrip Mix")
        self.assertEqual(parsed["fetched_tracks"], 2)
        self.assertEqual(parsed["tracks"][0]["duration"], "3:35")
        self.assertIn("Café Nights", pretty)

        compact = format_json(pl, compact=True)
        self.assertEqual(len(compact.splitlines()), 1)
        self.assertEqual(json.loads(compact), parsed)

    def test_format_csv_escaping_and_no_header(self) -> None:
        pl = _sample_playlist()
        csv_out = format_csv(pl)
        rows = list(csv.reader(io.StringIO(csv_out)))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0][0:4], ["position", "title", "artists", "album"])
        self.assertEqual(rows[1][1], 'Hello, "World"')
        self.assertEqual(rows[1][2], "Artist A, Artist B")
        self.assertEqual(rows[1][5], "3:35")
        self.assertEqual(rows[1][7], "false")
        self.assertEqual(rows[2][4], "")
        self.assertEqual(rows[2][7], "")

        no_header = format_csv(pl, include_header=False)
        self.assertEqual(len(list(csv.reader(io.StringIO(no_header)))), 2)

    def test_format_dispatch_rejects_unknown(self) -> None:
        with self.assertRaises(ValueError):
            format_playlist(_sample_playlist(), "xml")


if __name__ == "__main__":
    unittest.main()
