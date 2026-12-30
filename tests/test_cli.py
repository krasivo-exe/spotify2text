"""Tests for spotify2text.cli."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from spotify2text.cli import main
from spotify2text.models import Playlist, Track


def _mock_playlist(truncated: bool = False) -> Playlist:
    return Playlist(
        playlist_id="37i9dQZF1DXcBWIGoYBM5M",
        name="Focus Flow",
        owner="Spotify",
        url="https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
        source="embed",
        truncated=truncated,
        tracks=[
            Track(
                position=1,
                title="Weightless",
                artists=["Marconi Union"],
                duration_ms=480000,
                track_id="6kkwzB6hXLIONkEk9JciA6",
                uri="spotify:track:6kkwzB6hXLIONkEk9JciA6",
                url="https://open.spotify.com/track/6kkwzB6hXLIONkEk9JciA6",
            )
        ],
    )


class TestCli(unittest.TestCase):
    def test_stdout_text_default(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("spotify2text.cli.fetch_playlist", return_value=_mock_playlist()):
            code = main(["https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"], stdout=out, stderr=err)

        self.assertEqual(code, 0)
        self.assertIn("# Focus Flow", out.getvalue())
        self.assertIn("1. Marconi Union - Weightless", out.getvalue())
        self.assertEqual(err.getvalue(), "")

    def test_reads_url_from_piped_stdin_and_outputs_json(self) -> None:
        inp = io.StringIO("spotify:playlist:37i9dQZF1DXcBWIGoYBM5M\n")
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("spotify2text.cli.fetch_playlist", return_value=_mock_playlist()) as mocked:
            code = main(["-f", "json", "--compact"], stdin=inp, stdout=out, stderr=err)

        self.assertEqual(code, 0)
        mocked.assert_called_once()
        data = json.loads(out.getvalue())
        self.assertEqual(data["name"], "Focus Flow")

    def test_infers_csv_from_output_file_and_warns_when_truncated(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "export.csv"
            with mock.patch("spotify2text.cli.fetch_playlist", return_value=_mock_playlist(truncated=True)):
                code = main(
                    ["37i9dQZF1DXcBWIGoYBM5M", "-o", str(dest)],
                    stdout=out,
                    stderr=err,
                )

            self.assertEqual(code, 0)
            self.assertEqual(out.getvalue(), "")
            content = dest.read_text(encoding="utf-8")
            self.assertTrue(content.startswith("position,title,artists,"))
            self.assertIn("Weightless", content)
            self.assertIn("at most 100 tracks", err.getvalue())

    def test_save_flag_and_plaintext_alias(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            export_dir = Path(tmp) / "exports"
            with (
                mock.patch("spotify2text.cli.fetch_playlist", return_value=_mock_playlist()),
                mock.patch("spotify2text.cli.DEFAULT_EXPORT_DIR", export_dir),
            ):
                code = main(
                    ["37i9dQZF1DXcBWIGoYBM5M", "-f", "plaintext", "--save"],
                    stdout=out,
                    stderr=err,
                )

            self.assertEqual(code, 0)
            saved = export_dir / "focus-flow.txt"
            self.assertTrue(saved.is_file())
            self.assertIn("1. Marconi Union - Weightless", saved.read_text(encoding="utf-8"))
            self.assertIn("focus-flow.txt", err.getvalue())

    def test_output_directory_auto_names_file(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            target_dir = str(Path(tmp) / "out") + "/"
            with mock.patch("spotify2text.cli.fetch_playlist", return_value=_mock_playlist()):
                code = main(
                    ["37i9dQZF1DXcBWIGoYBM5M", "-f", "json", "-o", target_dir],
                    stdout=out,
                    stderr=err,
                )

            self.assertEqual(code, 0)
            saved = Path(tmp) / "out" / "focus-flow.json"
            self.assertTrue(saved.is_file())
            self.assertEqual(json.loads(saved.read_text(encoding="utf-8"))["name"], "Focus Flow")

    def test_missing_url_returns_exit_2(self) -> None:
        inp, out, err = io.StringIO(""), io.StringIO(), io.StringIO()
        code = main([], stdin=inp, stdout=out, stderr=err)
        self.assertEqual(code, 2)
        self.assertIn("No Spotify playlist URL", err.getvalue())

    def test_invalid_url_returns_exit_1(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        code = main(["https://example.com/not-spotify"], stdout=out, stderr=err)
        self.assertEqual(code, 1)
        self.assertIn("Error:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
