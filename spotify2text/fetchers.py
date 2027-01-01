"""Fetch Spotify playlist data via zero-setup embed page or Spotify Web API."""

from __future__ import annotations

import base64
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from .config import load_credentials
from .models import Playlist, Track
from .parser import canonical_playlist_url, canonical_track_url, parse_playlist_id

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

NEXT_DATA_RE = re.compile(
    r'<script\b[^>]*\bid=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)

EMBED_TRACK_LIMIT = 100
MAX_HTTP_RESPONSE_BYTES = 10 * 1024 * 1024  # 10 MB safety cap


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Restrict HTTP redirects strictly to http/https schemes."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme.lower() not in {"http", "https"}:
            raise urllib.error.URLError(f"Blocked redirect to disallowed scheme: {parsed.scheme!r}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_SAFE_OPENER = urllib.request.build_opener(_SafeRedirectHandler)


class SpotifyFetchError(RuntimeError):
    """Base error raised when fetching playlist data from Spotify fails."""


class PlaylistNotFoundError(SpotifyFetchError):
    """Raised when a playlist does not exist or is not accessible."""


class SpotifyAuthError(SpotifyFetchError):
    """Raised when Spotify API authentication fails or credentials are missing."""


HttpRequestFn = Callable[[str, dict[str, str], bytes | None, str, float], tuple[int, str]]


def _default_http_request(
    url: str,
    headers: dict[str, str],
    data: bytes | None = None,
    method: str = "GET",
    timeout: float = 15.0,
) -> tuple[int, str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise SpotifyFetchError(f"Disallowed URL scheme: {parsed.scheme!r}")

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _SAFE_OPENER.open(req, timeout=timeout) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            raw = resp.read(MAX_HTTP_RESPONSE_BYTES + 1)
            if len(raw) > MAX_HTTP_RESPONSE_BYTES:
                raise SpotifyFetchError(
                    f"Spotify response exceeded {MAX_HTTP_RESPONSE_BYTES // (1024 * 1024)} MB safety limit."
                )
            return resp.status, raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read(65536).decode("utf-8", errors="replace")
        except Exception:
            pass
        return exc.code, body
    except urllib.error.URLError as exc:
        raise SpotifyFetchError(f"Network error contacting Spotify ({url}): {exc.reason}") from exc


def _clean_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    # Replace non-breaking spaces and collapse stray whitespace
    return html.unescape(value).replace("\u00a0", " ").strip()


def _parse_artists_from_embed_item(item: dict[str, Any]) -> list[str]:
    """Extract artist names from either embed track schema variant."""
    artists_raw = item.get("artists")
    if isinstance(artists_raw, list) and artists_raw:
        names: list[str] = []
        for artist in artists_raw:
            if isinstance(artist, dict):
                name = _clean_text(artist.get("name"))
                if name:
                    names.append(name)
            elif isinstance(artist, str):
                name = _clean_text(artist)
                if name:
                    names.append(name)
        if names:
            return names

    subtitle = _clean_text(item.get("subtitle"))
    if subtitle:
        # Embed subtitle separates multiple artists with ", " (sometimes with \xa0 already normalized)
        return [part.strip() for part in subtitle.split(",") if part.strip()]

    return []


def parse_embed_html(page_html: str, playlist_id: str) -> Playlist:
    """Parse a Spotify embed playlist HTML page into a Playlist object."""
    match = NEXT_DATA_RE.search(page_html)
    if not match:
        raise SpotifyFetchError(
            "Could not locate playlist data (__NEXT_DATA__) in Spotify embed response. "
            "The playlist may be private or Spotify may have changed its embed page format."
        )

    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise SpotifyFetchError(f"Failed to parse Spotify embed JSON payload: {exc}") from exc

    entity = (
        payload.get("props", {})
        .get("pageProps", {})
        .get("state", {})
        .get("data", {})
        .get("entity")
    )
    if not isinstance(entity, dict):
        raise PlaylistNotFoundError(
            f"Playlist '{playlist_id}' was not found or is private. "
            "For private playlists, pass a Spotify OAuth token via --token or SPOTIFY_ACCESS_TOKEN."
        )

    name = _clean_text(entity.get("name") or entity.get("title")) or f"Playlist {playlist_id}"
    owner = _clean_text(entity.get("subtitle"))
    description = _clean_text(entity.get("description"))

    raw_tracks = entity.get("trackList")
    if not isinstance(raw_tracks, list):
        raw_tracks = []

    tracks: list[Track] = []
    for idx, item in enumerate(raw_tracks, start=1):
        if not isinstance(item, dict):
            continue
        title = _clean_text(item.get("title") or item.get("name"))
        if not title:
            continue

        artists = _parse_artists_from_embed_item(item)

        album_name = ""
        release_date = ""
        album_obj = item.get("album")
        if isinstance(album_obj, dict):
            album_name = _clean_text(album_obj.get("name"))
            release_date = _clean_text(album_obj.get("releaseDate") or album_obj.get("release_date"))
        elif isinstance(album_obj, str):
            album_name = _clean_text(album_obj)

        duration_raw = item.get("duration")
        if duration_raw is None:
            duration_raw = item.get("durationMs")
        duration_ms = int(duration_raw) if isinstance(duration_raw, (int, float)) else None

        explicit_raw = item.get("isExplicit")
        if explicit_raw is None:
            explicit_raw = item.get("explicit")
        explicit = bool(explicit_raw) if isinstance(explicit_raw, bool) else None

        uri = _clean_text(item.get("uri"))
        track_id, track_url = canonical_track_url(uri or _clean_text(item.get("id")))

        tracks.append(
            Track(
                position=idx,
                title=title,
                artists=artists,
                album=album_name,
                duration_ms=duration_ms,
                release_date=release_date,
                explicit=explicit,
                track_id=track_id,
                uri=uri,
                url=track_url,
            )
        )

    # Spotify embed caps trackList at 100 tracks
    reported_total = entity.get("totalCount")
    total_tracks = int(reported_total) if isinstance(reported_total, int) else None
    truncated = len(tracks) >= EMBED_TRACK_LIMIT or (
        total_tracks is not None and total_tracks > len(tracks)
    )

    return Playlist(
        playlist_id=playlist_id,
        name=name,
        url=canonical_playlist_url(playlist_id),
        tracks=tracks,
        owner=owner,
        description=description,
        source="embed",
        total_tracks=total_tracks if total_tracks is not None else len(tracks),
        truncated=truncated,
    )


def fetch_playlist_embed(
    playlist_id: str,
    *,
    timeout: float = 15.0,
    http_request: HttpRequestFn | None = None,
) -> Playlist:
    """Fetch a public Spotify playlist via Spotify's public embed endpoint (no API key needed)."""
    requester = http_request or _default_http_request
    embed_url = f"https://open.spotify.com/embed/playlist/{playlist_id}"
    status, body = requester(
        embed_url,
        {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
        None,
        "GET",
        timeout,
    )

    if status == 404:
        raise PlaylistNotFoundError(
            f"Playlist '{playlist_id}' not found (HTTP 404). Check the link or verify the playlist is public."
        )
    if status != 200:
        raise SpotifyFetchError(f"Spotify embed page returned HTTP {status} for playlist '{playlist_id}'.")

    return parse_embed_html(body, playlist_id)


def get_client_credentials_token(
    client_id: str,
    client_secret: str,
    *,
    timeout: float = 15.0,
    http_request: HttpRequestFn | None = None,
) -> str:
    """Obtain an app-only Bearer token using Spotify's Client Credentials flow."""
    requester = http_request or _default_http_request
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    body_bytes = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode("utf-8")

    status, body = requester(
        "https://accounts.spotify.com/api/token",
        {
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": DEFAULT_USER_AGENT,
        },
        body_bytes,
        "POST",
        timeout,
    )

    if status != 200:
        raise SpotifyAuthError(f"Failed to obtain Spotify API token (HTTP {status}): {body[:200]}")

    try:
        token_data = json.loads(body)
    except json.JSONDecodeError as exc:
        raise SpotifyAuthError(f"Invalid JSON from Spotify token endpoint: {exc}") from exc

    token = token_data.get("access_token")
    if not token:
        raise SpotifyAuthError("Spotify token response did not include 'access_token'.")
    return str(token)


def _api_get_json(
    url: str,
    access_token: str,
    *,
    timeout: float,
    requester: HttpRequestFn,
) -> tuple[int, dict[str, Any]]:
    status, body = requester(
        url,
        {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
            "User-Agent": DEFAULT_USER_AGENT,
        },
        None,
        "GET",
        timeout,
    )
    if not body.strip():
        return status, {}
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return status, {"raw": body}
    return status, parsed if isinstance(parsed, dict) else {"data": parsed}


def _parse_api_track_entry(entry: dict[str, Any], position: int) -> Track | None:
    """Convert a Spotify Web API playlist item/track wrapper into a Track."""
    # Supports both newer /items ('item') and legacy /tracks ('track') payload keys
    media = entry.get("item") or entry.get("track")
    if not isinstance(media, dict):
        return None

    title = _clean_text(media.get("name"))
    if not title:
        return None

    media_type = str(media.get("type") or "track").lower()

    artists: list[str] = []
    if media_type == "episode":
        show = media.get("show") or {}
        if isinstance(show, dict):
            publisher = _clean_text(show.get("publisher")) or _clean_text(show.get("name"))
            if publisher:
                artists = [publisher]
        album_name = _clean_text(show.get("name")) if isinstance(show, dict) else ""
        release_date = _clean_text(media.get("release_date"))
    else:
        for artist in media.get("artists") or []:
            if isinstance(artist, dict):
                name = _clean_text(artist.get("name"))
                if name:
                    artists.append(name)
        album = media.get("album") or {}
        album_name = _clean_text(album.get("name")) if isinstance(album, dict) else ""
        release_date = _clean_text(album.get("release_date")) if isinstance(album, dict) else ""

    duration_raw = media.get("duration_ms")
    duration_ms = int(duration_raw) if isinstance(duration_raw, (int, float)) else None

    explicit_raw = media.get("explicit")
    explicit = bool(explicit_raw) if isinstance(explicit_raw, bool) else None

    uri = _clean_text(media.get("uri"))
    track_id = _clean_text(media.get("id"))
    ext_url = ""
    ext_urls = media.get("external_urls")
    if isinstance(ext_urls, dict):
        ext_url = _clean_text(ext_urls.get("spotify"))

    if not track_id or not ext_url:
        parsed_id, parsed_url = canonical_track_url(uri or track_id)
        track_id = track_id or parsed_id
        ext_url = ext_url or parsed_url

    return Track(
        position=position,
        title=title,
        artists=artists,
        album=album_name,
        duration_ms=duration_ms,
        release_date=release_date,
        explicit=explicit,
        track_id=track_id,
        uri=uri,
        url=ext_url,
        added_at=_clean_text(entry.get("added_at")),
    )


def fetch_playlist_api(
    playlist_id: str,
    *,
    access_token: str | None = None,
    client_id: str | None = None,
    client_secret: str | None = None,
    timeout: float = 15.0,
    http_request: HttpRequestFn | None = None,
) -> Playlist:
    """Fetch a Spotify playlist (including >100 tracks and private playlists) via Web API."""
    requester = http_request or _default_http_request

    token = access_token
    if not token:
        if client_id and client_secret:
            token = get_client_credentials_token(
                client_id, client_secret, timeout=timeout, http_request=requester
            )
        else:
            raise SpotifyAuthError(
                "Spotify Web API requires either an access token (--token / SPOTIFY_ACCESS_TOKEN) "
                "or client credentials (--client-id & --client-secret / SPOTIFY_CLIENT_ID & SPOTIFY_CLIENT_SECRET)."
            )

    meta_url = f"https://api.spotify.com/v1/playlists/{playlist_id}?fields=id,name,description,owner(display_name,id),external_urls,tracks(total),items(total)"
    status, meta = _api_get_json(meta_url, token, timeout=timeout, requester=requester)

    if status == 401:
        raise SpotifyAuthError("Spotify API rejected the token (HTTP 401 Unauthorized).")
    if status == 403:
        raise PlaylistNotFoundError(
            f"Access forbidden for playlist '{playlist_id}' (HTTP 403). "
            "Private playlists require a user OAuth token; Spotify editorial playlists may be restricted on the Web API."
        )
    if status == 404:
        raise PlaylistNotFoundError(
            f"Playlist '{playlist_id}' not found on Spotify Web API (HTTP 404)."
        )
    if status != 200:
        err_msg = (meta.get("error") or {}).get("message") if isinstance(meta.get("error"), dict) else ""
        raise SpotifyFetchError(f"Spotify API returned HTTP {status}: {err_msg or meta}")

    name = _clean_text(meta.get("name")) or f"Playlist {playlist_id}"
    description = _clean_text(meta.get("description"))
    owner_obj = meta.get("owner") if isinstance(meta.get("owner"), dict) else {}
    owner = _clean_text(owner_obj.get("display_name") or owner_obj.get("id"))
    ext_urls = meta.get("external_urls") if isinstance(meta.get("external_urls"), dict) else {}
    playlist_url = _clean_text(ext_urls.get("spotify")) or canonical_playlist_url(playlist_id)

    # Paginate through /items (2026 Spotify Web API endpoint) with fallback to /tracks
    next_url: str | None = f"https://api.spotify.com/v1/playlists/{playlist_id}/items?limit=100"
    fallback_tried = False
    tracks: list[Track] = []
    total_tracks: int | None = None

    while next_url:
        page_status, page = _api_get_json(next_url, token, timeout=timeout, requester=requester)
        if page_status in (400, 404) and not fallback_tried and "/items" in next_url:
            fallback_tried = True
            next_url = f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks?limit=100"
            continue
        if page_status == 401:
            raise SpotifyAuthError("Spotify API token expired or unauthorized (HTTP 401).")
        if page_status == 403:
            raise PlaylistNotFoundError(
                f"Access forbidden when listing tracks for playlist '{playlist_id}' (HTTP 403)."
            )
        if page_status != 200:
            err_msg = (page.get("error") or {}).get("message") if isinstance(page.get("error"), dict) else ""
            raise SpotifyFetchError(f"Spotify API tracks request returned HTTP {page_status}: {err_msg or page}")

        if total_tracks is None and isinstance(page.get("total"), int):
            total_tracks = page["total"]

        for entry in page.get("items") or []:
            if not isinstance(entry, dict):
                continue
            track = _parse_api_track_entry(entry, position=len(tracks) + 1)
            if track is not None:
                tracks.append(track)

        next_raw = page.get("next")
        if isinstance(next_raw, str) and next_raw:
            parsed_next = urllib.parse.urlparse(next_raw)
            if parsed_next.scheme.lower() != "https" or parsed_next.netloc.lower() != "api.spotify.com":
                raise SpotifyFetchError(
                    f"Refusing to send Spotify Bearer token to unexpected pagination host: {next_raw}"
                )
            next_url = next_raw
        else:
            next_url = None

    return Playlist(
        playlist_id=playlist_id,
        name=name,
        url=playlist_url,
        tracks=tracks,
        owner=owner,
        description=description,
        source="api",
        total_tracks=total_tracks if total_tracks is not None else len(tracks),
        truncated=False,
    )


def fetch_playlist(
    url_or_id: str,
    *,
    source: str = "auto",
    access_token: str | None = None,
    client_id: str | None = None,
    client_secret: str | None = None,
    timeout: float = 15.0,
    on_warning: Callable[[str], None] | None = None,
    http_request: HttpRequestFn | None = None,
    resolve_redirect: Callable[[str], str] | None = None,
) -> Playlist:
    """Fetch a Spotify playlist from any valid URL, URI, short link, or ID.

    Modes for `source`:
      - "auto": Uses Spotify Web API when credentials are present (falling back to
                zero-setup embed on 403/404 restrictions), otherwise uses embed.
      - "embed": Always uses zero-setup public embed page (no API keys required).
      - "api": Always uses Spotify Web API (requires token or client ID & secret).
    """
    if source not in {"auto", "embed", "api"}:
        raise ValueError(f"Invalid source '{source}'. Expected 'auto', 'embed', or 'api'.")

    playlist_id = parse_playlist_id(url_or_id, resolve_redirect=resolve_redirect)

    creds = load_credentials(
        access_token=access_token,
        client_id=client_id,
        client_secret=client_secret,
    )
    resolved_token = creds.access_token
    resolved_client_id = creds.client_id
    resolved_client_secret = creds.client_secret
    has_api_creds = creds.has_credentials

    if source == "embed":
        return fetch_playlist_embed(playlist_id, timeout=timeout, http_request=http_request)

    if source == "api":
        return fetch_playlist_api(
            playlist_id,
            access_token=resolved_token,
            client_id=resolved_client_id,
            client_secret=resolved_client_secret,
            timeout=timeout,
            http_request=http_request,
        )

    # source == "auto"
    if has_api_creds:
        try:
            return fetch_playlist_api(
                playlist_id,
                access_token=resolved_token,
                client_id=resolved_client_id,
                client_secret=resolved_client_secret,
                timeout=timeout,
                http_request=http_request,
            )
        except PlaylistNotFoundError as exc:
            if on_warning:
                on_warning(f"Spotify Web API could not read playlist ({exc}); falling back to public embed.")
            return fetch_playlist_embed(playlist_id, timeout=timeout, http_request=http_request)

    return fetch_playlist_embed(playlist_id, timeout=timeout, http_request=http_request)
