"""Zero-dependency local Web UI and JSON API server for spotify2text."""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Sequence
from urllib.parse import urlparse

from . import __version__
from .cli import DEFAULT_EXPORT_DIR, FORMAT_TO_EXT, slugify_filename
from .config import get_credentials_status, load_credentials, save_dotenv_credentials
from .fetchers import PlaylistNotFoundError, SpotifyAuthError, SpotifyFetchError, fetch_playlist
from .formatters import format_playlist
from .models import Playlist
from .parser import InvalidSpotifyLinkError

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_BODY_BYTES = 1_000_000  # 1 MB safety limit for POST requests
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
CSP_POLICY = (
    "default-src 'self'; "
    "style-src 'self' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'"
)


class WebAppServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying app configuration for easy testing."""

    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        *,
        export_dir: Path = DEFAULT_EXPORT_DIR,
        env_dir: Path | None = None,
        fetcher: Callable[..., Playlist] = fetch_playlist,
    ) -> None:
        self.export_dir = export_dir
        self.env_dir = env_dir if env_dir is not None else Path.cwd()
        self.fetcher = fetcher
        super().__init__(server_address, Spotify2TextRequestHandler)


class Spotify2TextRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler serving static assets and JSON endpoints."""

    server: WebAppServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep console output clean; override or log concisely
        sys.stderr.write(f"[web] {self.address_string()} - {format % args}\n")

    def _send_bytes(
        self,
        payload: bytes,
        *,
        status: int = HTTPStatus.OK,
        content_type: str = "application/octet-stream",
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP_POLICY)
        self.end_headers()
        self.wfile.write(payload)

    def _is_loopback_bound(self) -> bool:
        bound_host = str(self.server.server_address[0]).lower()
        return bound_host in LOOPBACK_HOSTS

    def _check_host_header(self) -> bool:
        """Guard against DNS rebinding when bound to loopback."""
        if not self._is_loopback_bound():
            return True
        host_header = (self.headers.get("Host") or "").strip().lower()
        if not host_header:
            return True
        # Strip optional :port while preserving bracketed IPv6 like [::1]:8765
        if host_header.startswith("["):
            host_only = host_header.split("]", 1)[0] + "]"
        else:
            host_only = host_header.split(":", 1)[0]
        if host_only not in LOOPBACK_HOSTS:
            self._send_json(
                {"error": "Forbidden: invalid Host header for loopback server."},
                status=HTTPStatus.FORBIDDEN,
            )
            return False
        return True

    def _check_csrf_and_origin(self) -> bool:
        """Enforce JSON Content-Type and same-origin headers on state-changing POSTs."""
        if not self._check_host_header():
            return False

        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            self._send_json(
                {"error": "Content-Type must be application/json."},
                status=HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            )
            return False

        host_header = (self.headers.get("Host") or "").strip().lower()
        origin = (self.headers.get("Origin") or "").strip()
        if origin:
            parsed_origin = urlparse(origin)
            if parsed_origin.scheme not in {"http", "https"} or parsed_origin.netloc.lower() != host_header:
                self._send_json(
                    {"error": "Forbidden: cross-origin POST request rejected."},
                    status=HTTPStatus.FORBIDDEN,
                )
                return False

        referer = (self.headers.get("Referer") or "").strip()
        if referer and not origin:
            parsed_ref = urlparse(referer)
            if parsed_ref.scheme not in {"http", "https"} or parsed_ref.netloc.lower() != host_header:
                self._send_json(
                    {"error": "Forbidden: cross-origin Referer rejected."},
                    status=HTTPStatus.FORBIDDEN,
                )
                return False

        return True

    def _send_json(self, data: dict[str, Any], *, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send_bytes(raw, status=status, content_type="application/json; charset=utf-8")

    def _read_json_body(self) -> dict[str, Any] | None:
        length_header = self.headers.get("Content-Length", "0")
        try:
            length = int(length_header)
        except ValueError:
            self._send_json({"error": "Invalid Content-Length header."}, status=HTTPStatus.BAD_REQUEST)
            return None

        if length < 0 or length > MAX_BODY_BYTES:
            self._send_json(
                {"error": "Request body too large."},
                status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            )
            return None

        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send_json({"error": f"Invalid JSON body: {exc}"}, status=HTTPStatus.BAD_REQUEST)
            return None

        if not isinstance(parsed, dict):
            self._send_json({"error": "JSON body must be an object."}, status=HTTPStatus.BAD_REQUEST)
            return None
        return parsed

    def _serve_static(self, rel_path: str) -> None:
        candidate = (STATIC_DIR / rel_path).resolve()
        try:
            candidate.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self._send_json({"error": "Forbidden"}, status=HTTPStatus.FORBIDDEN)
            return

        if not candidate.is_file():
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
            return

        content_type, _ = mimetypes.guess_type(str(candidate))
        if not content_type:
            content_type = "application/octet-stream"
        if content_type.startswith(("text/", "application/javascript")):
            content_type += "; charset=utf-8"

        self._send_bytes(candidate.read_bytes(), content_type=content_type)

    def do_GET(self) -> None:  # noqa: N802
        if not self._check_host_header():
            return

        path = self.path.split("?", 1)[0]

        if path in {"/", "/index.html"}:
            self._serve_static("index.html")
            return

        if path.startswith("/static/"):
            self._serve_static(path[len("/static/") :])
            return

        if path == "/api/status":
            status_info = get_credentials_status(cwd=self.server.env_dir)
            self._send_json(
                {
                    "version": __version__,
                    **status_info,
                    "export_dir": str(self.server.export_dir),
                }
            )
            return

        self._send_json({"error": f"Unknown endpoint: {path}"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        if not self._check_csrf_and_origin():
            return

        path = self.path.split("?", 1)[0]

        if path == "/api/convert":
            self._handle_convert()
            return

        if path == "/api/save":
            self._handle_save()
            return

        if path == "/api/settings":
            self._handle_settings()
            return

        self._send_json({"error": f"Unknown endpoint: {path}"}, status=HTTPStatus.NOT_FOUND)

    def _handle_convert(self) -> None:
        body = self._read_json_body()
        if body is None:
            return

        raw_url = str(body.get("url") or "").strip()
        if not raw_url:
            self._send_json(
                {"error": "Please paste a Spotify playlist URL, URI, or ID."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        source = str(body.get("source") or "auto").strip().lower()
        if source not in {"auto", "embed", "api"}:
            self._send_json(
                {"error": "Invalid source. Expected 'auto', 'embed', or 'api'."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        include_header = bool(body.get("include_header", True))
        plain = bool(body.get("plain", False))
        include_urls = bool(body.get("include_urls", False))
        compact = bool(body.get("compact", False))
        template_raw = body.get("template")
        template = str(template_raw) if isinstance(template_raw, str) and template_raw.strip() else None

        warnings: list[str] = []
        try:
            playlist = self.server.fetcher(
                raw_url,
                source=source,
                on_warning=warnings.append,
            )
        except InvalidSpotifyLinkError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return
        except PlaylistNotFoundError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return
        except SpotifyAuthError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.UNAUTHORIZED)
            return
        except SpotifyFetchError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_GATEWAY)
            return

        if playlist.truncated:
            warnings.append(
                "Spotify's public embed returns at most 100 tracks. Add Spotify API credentials "
                "to .env to fetch the complete playlist."
            )

        outputs = {
            "text": format_playlist(
                playlist,
                "text",
                include_header=include_header,
                plain=plain,
                include_urls=include_urls,
                template=template,
            ),
            "json": format_playlist(playlist, "json", compact=compact),
            "csv": format_playlist(playlist, "csv", include_header=include_header),
        }

        self._send_json(
            {
                "playlist": playlist.to_dict(),
                "outputs": outputs,
                "suggested_filename": slugify_filename(playlist.name, fallback=playlist.playlist_id),
                "warnings": warnings,
            }
        )

    def _handle_save(self) -> None:
        body = self._read_json_body()
        if body is None:
            return

        fmt_raw = str(body.get("format") or "text").strip().lower()
        fmt = "text" if fmt_raw in {"txt", "plaintext", "text"} else fmt_raw
        if fmt not in FORMAT_TO_EXT:
            self._send_json(
                {"error": "Unsupported format. Choose text, json, or csv."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        content = body.get("content")
        if not isinstance(content, str):
            self._send_json({"error": "Missing string 'content' field."}, status=HTTPStatus.BAD_REQUEST)
            return

        stem_raw = str(body.get("filename") or "playlist").strip()
        stem = slugify_filename(stem_raw, fallback="playlist")
        ext = FORMAT_TO_EXT[fmt]

        export_dir = self.server.export_dir.resolve()
        export_dir.mkdir(parents=True, exist_ok=True)
        dest = (export_dir / f"{stem}{ext}").resolve()

        # Defense-in-depth path traversal guard
        try:
            dest.relative_to(export_dir)
        except ValueError:
            self._send_json({"error": "Invalid filename."}, status=HTTPStatus.BAD_REQUEST)
            return

        try:
            dest.write_text(content, encoding="utf-8")
        except OSError as exc:
            self._send_json(
                {"error": f"Failed to write file: {exc}"},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )
            return

        display_path = str(self.server.export_dir / f"{stem}{ext}")
        self._send_json(
            {
                "saved_path": display_path,
                "filename": f"{stem}{ext}",
                "bytes": len(content.encode("utf-8")),
            }
        )

    def _handle_settings(self) -> None:
        body = self._read_json_body()
        if body is None:
            return

        clear = bool(body.get("clear", False))
        client_id = body.get("client_id")
        client_secret = body.get("client_secret")
        access_token = body.get("access_token")

        for field_name, val in (
            ("client_id", client_id),
            ("client_secret", client_secret),
            ("access_token", access_token),
        ):
            if val is not None and not isinstance(val, str):
                self._send_json(
                    {"error": f"Field '{field_name}' must be a string."},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return

        env_path = self.server.env_dir / ".env"
        try:
            save_dotenv_credentials(
                env_path,
                client_id=client_id,
                client_secret=client_secret,
                access_token=access_token,
                clear=clear,
            )
        except OSError as exc:
            self._send_json(
                {"error": f"Could not write .env settings: {exc}"},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )
            return

        status_info = get_credentials_status(cwd=self.server.env_dir)
        self._send_json(
            {
                "ok": True,
                "message": "Cleared Spotify API credentials from .env."
                if clear
                else "Saved Spotify API credentials to git-ignored .env.",
                **status_info,
            }
        )


def run_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = False,
    export_dir: Path = DEFAULT_EXPORT_DIR,
) -> int:
    """Start the local spotify2text Web UI server until interrupted."""
    server = WebAppServer((host, port), export_dir=export_dir)
    actual_host, actual_port = server.server_address[:2]
    url = f"http://{actual_host}:{actual_port}"

    creds = load_credentials()
    mode_label = (
        "Spotify Web API enabled (>100 tracks & full metadata)"
        if creds.has_credentials
        else "Zero-setup public embed mode (up to 100 tracks)"
    )

    print(f"spotify2text v{__version__} Web UI running at {url}")
    print(f"Mode: {mode_label}")
    print(f"Exports folder: {export_dir}/ (git-ignored)")
    print("Press Ctrl+C to stop.")

    if open_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down spotify2text Web UI.")
    finally:
        server.server_close()

    return 0


def build_web_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="spotify2text-web",
        description="Launch the local spotify2text Web UI.",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host interface to bind (default: 127.0.0.1).",
    )
    parser.add_argument(
        "-p",
        "--port",
        type=int,
        default=8765,
        help="Port to listen on (default: 8765).",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Open the Web UI automatically in your default browser.",
    )
    parser.add_argument(
        "--export-dir",
        type=Path,
        default=DEFAULT_EXPORT_DIR,
        help="Directory where saved exports are written (default: exports).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_web_parser().parse_args(argv)
    return run_server(
        host=args.host,
        port=args.port,
        open_browser=args.open,
        export_dir=args.export_dir,
    )


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
