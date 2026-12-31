"""Command-line interface for spotify2text."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Sequence, TextIO

from . import __version__
from .fetchers import SpotifyFetchError, fetch_playlist
from .formatters import format_playlist
from .parser import InvalidSpotifyLinkError

DEFAULT_EXPORT_DIR = Path("exports")

EXT_TO_FORMAT = {
    ".json": "json",
    ".csv": "csv",
    ".txt": "text",
    ".text": "text",
    ".md": "text",
}

FORMAT_TO_EXT = {
    "text": ".txt",
    "json": ".json",
    "csv": ".csv",
}


def slugify_filename(name: str, fallback: str = "playlist") -> str:
    """Create a filesystem-safe filename stem from a playlist name."""
    cleaned = re.sub(r"[^\w\s-]", "", name, flags=re.UNICODE).strip().lower()
    slug = re.sub(r"[-\s]+", "-", cleaned).strip("-_")
    return slug[:80] if slug else fallback


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="spotify2text",
        description=(
            "Convert a Spotify playlist link, URI, or ID into plain text, JSON, or CSV. "
            "Works zero-setup on public playlists, with optional Spotify Web API credentials "
            "for private playlists or playlists with >100 tracks."
        ),
        epilog=(
            "Examples:\n"
            "  spotify2text https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M\n"
            "  spotify2text <url> -f csv -o playlist.csv\n"
            "  spotify2text <url> -o playlist.json\n"
            "  spotify2text <url> --plain\n"
            '  spotify2text <url> --template "{title} by {artists} ({duration})"\n'
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "url",
        nargs="?",
        help="Spotify playlist URL, URI, short link, or 22-character ID. Omit to paste interactively or pipe via stdin.",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("text", "txt", "plaintext", "json", "csv"),
        default=None,
        help="Output format (default: inferred from -o extension, otherwise 'text').",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Write output to a file (or directory for auto-named file) instead of stdout.",
    )
    parser.add_argument(
        "-s",
        "--save",
        action="store_true",
        help="Save output to the git-ignored exports/ directory using the playlist name.",
    )
    parser.add_argument(
        "--plain",
        action="store_true",
        help="Text mode: omit header and track numbers (outputs 'Artist - Title' per line).",
    )
    parser.add_argument(
        "--no-header",
        action="store_true",
        help="Omit the playlist title header (text) or column header row (csv).",
    )
    parser.add_argument(
        "--urls",
        action="store_true",
        help="Text mode: append each track's Spotify URL.",
    )
    parser.add_argument(
        "--template",
        default=None,
        help=(
            "Text mode: custom line template using placeholders like "
            "{position}, {title}, {artists}, {artist}, {album}, {duration}, {url}, {uri}."
        ),
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="JSON mode: output compact single-line JSON instead of pretty-printed JSON.",
    )
    parser.add_argument(
        "--source",
        choices=("auto", "embed", "api"),
        default="auto",
        help=(
            "Data source: 'auto' uses API if credentials are set (falling back to embed), "
            "'embed' forces zero-setup public embed, 'api' forces Spotify Web API."
        ),
    )
    parser.add_argument(
        "--token",
        default=None,
        help="Spotify OAuth Bearer token (or set SPOTIFY_ACCESS_TOKEN). Supports private & >100-track playlists.",
    )
    parser.add_argument(
        "--client-id",
        default=None,
        help="Spotify Web API Client ID (or set SPOTIFY_CLIENT_ID).",
    )
    parser.add_argument(
        "--client-secret",
        default=None,
        help="Spotify Web API Client Secret (or set SPOTIFY_CLIENT_SECRET).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="HTTP request timeout in seconds (default: 15).",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress non-error informational warnings on stderr.",
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="Launch the local Web UI server instead of running in CLI mode.",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Web UI mode: host interface to bind (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Web UI mode: port to listen on (default: 8765).",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Web UI mode: open the browser automatically on startup.",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    return parser


def _resolve_output_format(explicit_format: str | None, output_arg: str | None) -> str:
    if explicit_format:
        return "text" if explicit_format in {"txt", "plaintext"} else explicit_format
    if output_arg is not None and not output_arg.endswith(("/", "\\")):
        path = Path(output_arg)
        if not path.is_dir():
            inferred = EXT_TO_FORMAT.get(path.suffix.lower())
            if inferred:
                return inferred
    return "text"


def _resolve_output_path(
    output_arg: str | None,
    save: bool,
    playlist_name: str,
    playlist_id: str,
    output_format: str,
) -> Path | None:
    ext = FORMAT_TO_EXT.get(output_format, ".txt")
    filename = f"{slugify_filename(playlist_name, fallback=playlist_id)}{ext}"

    if output_arg is not None:
        path = Path(output_arg)
        if output_arg.endswith(("/", "\\")) or path.is_dir():
            return path / filename
        return path

    if save:
        return DEFAULT_EXPORT_DIR / filename

    return None


def _read_url_from_input(stdin: TextIO, stderr: TextIO) -> str:
    if stdin.isatty():
        stderr.write("Paste Spotify playlist URL, URI, or ID: ")
        stderr.flush()
    line = stdin.readline()
    return line.strip()


def main(
    argv: Sequence[str] | None = None,
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.web:
        from .web import run_server

        return run_server(
            host=args.host,
            port=args.port,
            open_browser=args.open,
        )

    raw_url = args.url
    if not raw_url:
        try:
            raw_url = _read_url_from_input(in_stream, err_stream)
        except KeyboardInterrupt:
            err_stream.write("\nAborted.\n")
            return 130

    if not raw_url:
        err_stream.write("Error: No Spotify playlist URL or ID provided.\n")
        return 2

    def warn(msg: str) -> None:
        if not args.quiet:
            err_stream.write(f"Note: {msg}\n")

    try:
        playlist = fetch_playlist(
            raw_url,
            source=args.source,
            access_token=args.token,
            client_id=args.client_id,
            client_secret=args.client_secret,
            timeout=args.timeout,
            on_warning=warn,
        )
    except (InvalidSpotifyLinkError, SpotifyFetchError, ValueError) as exc:
        err_stream.write(f"Error: {exc}\n")
        return 1

    output_format = _resolve_output_format(args.format, args.output)
    output_path = _resolve_output_path(
        args.output,
        args.save,
        playlist.name,
        playlist.playlist_id,
        output_format,
    )
    rendered = format_playlist(
        playlist,
        output_format,
        include_header=not args.no_header,
        plain=args.plain,
        include_urls=args.urls,
        template=args.template,
        compact=args.compact,
    )

    if output_path is not None:
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(rendered, encoding="utf-8")
        except OSError as exc:
            err_stream.write(f"Error: Could not write to '{output_path}': {exc}\n")
            return 1
        if not args.quiet:
            err_stream.write(
                f"Wrote {len(playlist.tracks)} tracks ({output_format}) to {output_path}\n"
            )
    else:
        out_stream.write(rendered)

    if playlist.truncated and not args.quiet:
        err_stream.write(
            "Note: Spotify's public embed returns at most 100 tracks. "
            "If this playlist has more than 100 tracks, pass Spotify API credentials "
            "(--client-id/--client-secret or --token) to fetch the complete list.\n"
        )

    return 0
