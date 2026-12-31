"""spotify2text: Convert Spotify playlist links to text, JSON, or CSV."""

from .config import SpotifyCredentials, default_user_config_path, load_credentials
from .fetchers import (
    PlaylistNotFoundError,
    SpotifyAuthError,
    SpotifyFetchError,
    fetch_playlist,
    fetch_playlist_api,
    fetch_playlist_embed,
)
from .formatters import SUPPORTED_FORMATS, format_csv, format_json, format_playlist, format_text
from .models import Playlist, Track, format_duration
from .parser import InvalidSpotifyLinkError, canonical_playlist_url, parse_playlist_id

__version__ = "0.2.0"

__all__ = [
    "__version__",
    "InvalidSpotifyLinkError",
    "Playlist",
    "PlaylistNotFoundError",
    "SUPPORTED_FORMATS",
    "SpotifyAuthError",
    "SpotifyCredentials",
    "SpotifyFetchError",
    "Track",
    "canonical_playlist_url",
    "default_user_config_path",
    "fetch_playlist",
    "fetch_playlist_api",
    "fetch_playlist_embed",
    "format_csv",
    "format_duration",
    "format_json",
    "format_playlist",
    "format_text",
    "load_credentials",
    "parse_playlist_id",
]
