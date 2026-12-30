"""Core data models for spotify2text."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


def format_duration(duration_ms: int | None) -> str:
    """Format duration in milliseconds as M:SS or H:MM:SS."""
    if duration_ms is None or duration_ms < 0:
        return ""
    total_seconds = duration_ms // 1000
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


@dataclass(slots=True)
class Track:
    """A single track or episode in a Spotify playlist."""

    position: int
    title: str
    artists: list[str] = field(default_factory=list)
    album: str = ""
    duration_ms: int | None = None
    release_date: str = ""
    explicit: bool | None = None
    track_id: str = ""
    uri: str = ""
    url: str = ""
    added_at: str = ""

    @property
    def artists_str(self) -> str:
        """Comma-separated artist names."""
        return ", ".join(self.artists)

    @property
    def duration(self) -> str:
        """Human-readable duration string (M:SS or H:MM:SS)."""
        return format_duration(self.duration_ms)

    def to_dict(self) -> dict[str, Any]:
        """Convert to a JSON-serializable dictionary."""
        data = asdict(self)
        data["artists_str"] = self.artists_str
        data["duration"] = self.duration
        return data


@dataclass(slots=True)
class Playlist:
    """A Spotify playlist with metadata and ordered tracks."""

    playlist_id: str
    name: str
    url: str
    tracks: list[Track] = field(default_factory=list)
    owner: str = ""
    description: str = ""
    source: str = "embed"
    total_tracks: int | None = None
    truncated: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Convert to a JSON-serializable dictionary."""
        return {
            "id": self.playlist_id,
            "name": self.name,
            "owner": self.owner,
            "description": self.description,
            "url": self.url,
            "source": self.source,
            "total_tracks": self.total_tracks if self.total_tracks is not None else len(self.tracks),
            "fetched_tracks": len(self.tracks),
            "truncated": self.truncated,
            "tracks": [track.to_dict() for track in self.tracks],
        }
