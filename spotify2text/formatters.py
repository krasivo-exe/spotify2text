"""Format a Spotify Playlist into text, JSON, or CSV."""

from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from .models import Playlist, Track

SUPPORTED_FORMATS = ("text", "json", "csv")

CSV_COLUMNS = (
    "position",
    "title",
    "artists",
    "album",
    "duration_ms",
    "duration",
    "release_date",
    "explicit",
    "track_id",
    "url",
    "uri",
)

DEFAULT_NUMBERED_TEMPLATE = "{position}. {artists} - {title}"
DEFAULT_PLAIN_TEMPLATE = "{artists} - {title}"

# Allow only flat {key} or bounded zero-padded integer formatting like {position:02d}.
# Prevents Python str.format_map attribute traversal and width-padding memory DoS.
_SAFE_TEMPLATE_RE = re.compile(r"\{([a-zA-Z0-9_]+)(?::0?([1-9]|1[0-2])d)?\}")


def _render_safe_template(template: str, variables: dict[str, Any]) -> str:
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        pad_width = match.group(2)
        if key not in variables:
            return match.group(0)
        val = variables[key]
        if pad_width is not None and isinstance(val, int):
            return f"{val:0{int(pad_width)}d}"
        return str(val)

    return _SAFE_TEMPLATE_RE.sub(_replace, template)


def _track_template_vars(track: Track) -> dict[str, Any]:
    return {
        "position": track.position,
        "index": track.position,
        "title": track.title,
        "name": track.title,
        "artists": track.artists_str or "Unknown Artist",
        "artist": track.artists[0] if track.artists else "Unknown Artist",
        "album": track.album,
        "duration": track.duration,
        "duration_ms": "" if track.duration_ms is None else track.duration_ms,
        "release_date": track.release_date,
        "explicit": "explicit" if track.explicit else "",
        "track_id": track.track_id,
        "id": track.track_id,
        "url": track.url,
        "uri": track.uri,
        "added_at": track.added_at,
    }


def format_text(
    playlist: Playlist,
    *,
    include_header: bool = True,
    plain: bool = False,
    include_urls: bool = False,
    template: str | None = None,
) -> str:
    """Format a playlist as human-readable plain text."""
    lines: list[str] = []

    if include_header and not plain:
        meta_parts = [f"{len(playlist.tracks)} tracks"]
        if playlist.owner:
            meta_parts.insert(0, f"by {playlist.owner}")
        header = f"# {playlist.name} ({', '.join(meta_parts)})"
        lines.append(header)
        lines.append(playlist.url)
        lines.append("")

    if template is not None:
        line_template = template
    else:
        line_template = DEFAULT_PLAIN_TEMPLATE if plain else DEFAULT_NUMBERED_TEMPLATE
        if include_urls:
            line_template += " ({url})"

    for track in playlist.tracks:
        rendered = _render_safe_template(line_template, _track_template_vars(track))
        # Clean up empty parentheses if url/duration was missing
        rendered = rendered.replace(" ()", "").rstrip()
        lines.append(rendered)

    return "\n".join(lines) + ("\n" if lines else "")


def format_json(playlist: Playlist, *, compact: bool = False) -> str:
    """Format a playlist as UTF-8 JSON."""
    payload = playlist.to_dict()
    if compact:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def format_csv(playlist: Playlist, *, include_header: bool = True) -> str:
    """Format a playlist as RFC 4180 CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    if include_header:
        writer.writerow(CSV_COLUMNS)

    for track in playlist.tracks:
        writer.writerow(
            [
                track.position,
                track.title,
                track.artists_str,
                track.album,
                "" if track.duration_ms is None else track.duration_ms,
                track.duration,
                track.release_date,
                "" if track.explicit is None else str(track.explicit).lower(),
                track.track_id,
                track.url,
                track.uri,
            ]
        )
    return buf.getvalue()


def format_playlist(
    playlist: Playlist,
    fmt: str = "text",
    *,
    include_header: bool = True,
    plain: bool = False,
    include_urls: bool = False,
    template: str | None = None,
    compact: bool = False,
) -> str:
    """Dispatch playlist formatting to text, json, or csv."""
    normalized = fmt.lower().strip()
    if normalized in {"txt", "text", "plaintext"}:
        return format_text(
            playlist,
            include_header=include_header,
            plain=plain,
            include_urls=include_urls,
            template=template,
        )
    if normalized == "json":
        return format_json(playlist, compact=compact)
    if normalized == "csv":
        return format_csv(playlist, include_header=include_header)
    raise ValueError(f"Unsupported format '{fmt}'. Choose one of: {', '.join(SUPPORTED_FORMATS)}.")
