"""Parse Spotify playlist links, URIs, short links, and bare IDs."""

from __future__ import annotations

import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

BASE62_ID_RE = re.compile(r"^[A-Za-z0-9]{22}$")
URI_RE = re.compile(
    r"^spotify:(?:user:[^:]+:)?(?P<kind>[a-z]+):(?P<id>[A-Za-z0-9]+)$",
    re.IGNORECASE,
)
SHORT_LINK_HOSTS = {"spotify.link", "spoti.fi", "spotify.app.link"}
SPOTIFY_HOSTS = {"open.spotify.com", "play.spotify.com", "spotify.com", "www.spotify.com"}


class InvalidSpotifyLinkError(ValueError):
    """Raised when the provided input is not a valid Spotify playlist link or ID."""


class _SafeShortLinkRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Ensure short-link redirects stay strictly on http/https."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme.lower() not in {"http", "https"}:
            raise urllib.error.URLError(f"Disallowed redirect scheme: {parsed.scheme!r}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_SHORT_LINK_OPENER = urllib.request.build_opener(_SafeShortLinkRedirectHandler)


def _default_resolve_redirect(url: str, timeout: float = 10.0) -> str:
    """Resolve a shortened Spotify link to its destination URL."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise InvalidSpotifyLinkError(f"Disallowed URL scheme in '{url}'.")
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )
        },
        method="GET",
    )
    try:
        with _SHORT_LINK_OPENER.open(req, timeout=timeout) as resp:
            return resp.geturl()
    except urllib.error.URLError as exc:
        raise InvalidSpotifyLinkError(f"Could not resolve short Spotify link '{url}': {exc}") from exc


def parse_playlist_id(
    raw_input: str,
    *,
    resolve_redirect: Callable[[str], str] | None = None,
) -> str:
    """Extract a Spotify playlist ID from a URL, URI, short link, or bare ID.

    Supported formats:
      - https://open.spotify.com/playlist/<id>?si=...
      - https://open.spotify.com/intl-en/playlist/<id>
      - https://open.spotify.com/embed/playlist/<id>
      - https://open.spotify.com/user/<user>/playlist/<id>
      - spotify:playlist:<id>
      - spotify:user:<user>:playlist:<id>
      - https://spotify.link/... or https://spoti.fi/...
      - <22-char base62 playlist id>
    """
    if not raw_input or not raw_input.strip():
        raise InvalidSpotifyLinkError("Empty input. Please provide a Spotify playlist URL, URI, or ID.")

    value = raw_input.strip().strip("\"'<>")

    # 1. Bare 22-character Spotify ID
    if BASE62_ID_RE.match(value):
        return value

    # 2. Spotify URI (spotify:playlist:<id> or spotify:user:<u_id>:playlist:<id>)
    uri_match = URI_RE.match(value)
    if uri_match:
        kind = uri_match.group("kind").lower()
        item_id = uri_match.group("id")
        if kind != "playlist":
            raise InvalidSpotifyLinkError(
                f"Expected a Spotify playlist, but got a '{kind}' URI ({value})."
            )
        if not BASE62_ID_RE.match(item_id):
            raise InvalidSpotifyLinkError(f"Invalid Spotify playlist ID '{item_id}'.")
        return item_id

    # 3. URL (add scheme if user pasted open.spotify.com/playlist/...)
    url_candidate = value
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url_candidate):
        if any(url_candidate.lower().startswith(h + "/") for h in SPOTIFY_HOSTS | SHORT_LINK_HOSTS):
            url_candidate = "https://" + url_candidate

    parsed = urllib.parse.urlparse(url_candidate)
    host = parsed.netloc.lower().split(":")[0]

    if host in SHORT_LINK_HOSTS:
        resolver = resolve_redirect or _default_resolve_redirect
        resolved_url = resolver(url_candidate)
        if resolved_url == url_candidate:
            raise InvalidSpotifyLinkError(f"Short link '{value}' did not redirect to a Spotify playlist.")
        return parse_playlist_id(resolved_url, resolve_redirect=resolve_redirect)

    if host in SPOTIFY_HOSTS:
        segments = [seg for seg in parsed.path.split("/") if seg]
        # Strip optional leading locale (/intl-en) or /embed or /user/<name>
        idx = 0
        while idx < len(segments):
            seg = segments[idx].lower()
            if seg.startswith("intl-") or seg in {"embed", "embed-podcast", "embed-legacy"}:
                idx += 1
            elif seg == "user" and idx + 1 < len(segments):
                idx += 2
            else:
                break

        if idx + 1 < len(segments):
            kind = segments[idx].lower()
            item_id = segments[idx + 1]
            if kind != "playlist":
                raise InvalidSpotifyLinkError(
                    f"Expected a Spotify playlist URL, but got a '{kind}' link ({value})."
                )
            if not BASE62_ID_RE.match(item_id):
                raise InvalidSpotifyLinkError(f"Invalid Spotify playlist ID '{item_id}' in URL.")
            return item_id

    raise InvalidSpotifyLinkError(
        f"Unrecognized Spotify playlist link or ID: '{raw_input}'. "
        "Expected a URL like https://open.spotify.com/playlist/<id> or URI spotify:playlist:<id>."
    )


def canonical_playlist_url(playlist_id: str) -> str:
    """Return the canonical open.spotify.com playlist URL."""
    return f"https://open.spotify.com/playlist/{playlist_id}"


def canonical_track_url(uri_or_id: str) -> tuple[str, str]:
    """Extract (track_id, canonical_url) from a Spotify URI or ID."""
    if not uri_or_id:
        return "", ""
    uri_match = URI_RE.match(uri_or_id)
    if uri_match:
        kind = uri_match.group("kind").lower()
        item_id = uri_match.group("id")
        return item_id, f"https://open.spotify.com/{kind}/{item_id}"
    if BASE62_ID_RE.match(uri_or_id):
        return uri_or_id, f"https://open.spotify.com/track/{uri_or_id}"
    return "", ""
