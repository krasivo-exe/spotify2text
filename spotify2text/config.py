"""Zero-dependency configuration and credential loading for spotify2text.

Resolution priority (highest to lowest):
  1. Explicit function arguments / CLI flags
  2. Process environment variables (SPOTIFY_ACCESS_TOKEN, SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET)
  3. Local `.env` file in the current working directory
  4. Local `.spotify2text.json` in the current working directory
  5. User config file `~/.config/spotify2text/config.json` (or `$XDG_CONFIG_HOME/spotify2text/config.json`)
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

ENV_ACCESS_TOKEN = "SPOTIFY_ACCESS_TOKEN"
ENV_CLIENT_ID = "SPOTIFY_CLIENT_ID"
ENV_CLIENT_SECRET = "SPOTIFY_CLIENT_SECRET"


@dataclass(frozen=True, slots=True)
class SpotifyCredentials:
    """Resolved optional Spotify Web API credentials."""

    access_token: str | None = None
    client_id: str | None = None
    client_secret: str | None = None

    @property
    def has_credentials(self) -> bool:
        return bool(self.access_token or (self.client_id and self.client_secret))


def parse_dotenv_file(path: Path) -> dict[str, str]:
    """Parse a simple KEY=VALUE .env file without external dependencies."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values

    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return values

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, raw_val = line.split("=", 1)
        key = key.strip()
        val = raw_val.strip()
        if not key:
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        elif " #" in val:
            val = val.split(" #", 1)[0].rstrip()
        if val:
            values[key] = val
    return values


def _read_json_config(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}

    mapping = {
        ENV_ACCESS_TOKEN: ("access_token", ENV_ACCESS_TOKEN),
        ENV_CLIENT_ID: ("client_id", ENV_CLIENT_ID),
        ENV_CLIENT_SECRET: ("client_secret", ENV_CLIENT_SECRET),
    }
    resolved: dict[str, str] = {}
    for env_key, candidate_keys in mapping.items():
        for key in candidate_keys:
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                resolved[env_key] = val.strip()
                break
    return resolved


def default_user_config_path() -> Path:
    """Return the XDG-compliant user config file path."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "spotify2text" / "config.json"


def load_credentials(
    *,
    access_token: str | None = None,
    client_id: str | None = None,
    client_secret: str | None = None,
    cwd: Path | None = None,
    user_config_path: Path | None = None,
) -> SpotifyCredentials:
    """Resolve Spotify credentials from args, env vars, .env, and JSON config files."""
    work_dir = cwd if cwd is not None else Path.cwd()
    user_cfg = user_config_path if user_config_path is not None else default_user_config_path()

    # Lowest priority first, higher priority overrides
    merged: dict[str, str] = {}
    merged.update(_read_json_config(user_cfg))
    merged.update(_read_json_config(work_dir / ".spotify2text.json"))
    merged.update(parse_dotenv_file(work_dir / ".env"))

    for key in (ENV_ACCESS_TOKEN, ENV_CLIENT_ID, ENV_CLIENT_SECRET):
        env_val = os.environ.get(key)
        if env_val and env_val.strip():
            merged[key] = env_val.strip()

    if access_token and access_token.strip():
        merged[ENV_ACCESS_TOKEN] = access_token.strip()
    if client_id and client_id.strip():
        merged[ENV_CLIENT_ID] = client_id.strip()
    if client_secret and client_secret.strip():
        merged[ENV_CLIENT_SECRET] = client_secret.strip()

    return SpotifyCredentials(
        access_token=merged.get(ENV_ACCESS_TOKEN) or None,
        client_id=merged.get(ENV_CLIENT_ID) or None,
        client_secret=merged.get(ENV_CLIENT_SECRET) or None,
    )


def mask_value(value: str | None) -> str:
    """Return a non-sensitive masked preview of an identifier."""
    if not value:
        return ""
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:4]}••••{value[-4:]}"


def get_credentials_status(
    *,
    cwd: Path | None = None,
    user_config_path: Path | None = None,
) -> dict[str, object]:
    """Return non-sensitive status metadata about configured Spotify credentials."""
    work_dir = cwd if cwd is not None else Path.cwd()
    user_cfg = user_config_path if user_config_path is not None else default_user_config_path()

    creds = load_credentials(cwd=work_dir, user_config_path=user_cfg)

    sources: list[str] = []
    if any(os.environ.get(k) for k in (ENV_ACCESS_TOKEN, ENV_CLIENT_ID, ENV_CLIENT_SECRET)):
        sources.append("environment")
    if parse_dotenv_file(work_dir / ".env"):
        sources.append(".env")
    if _read_json_config(work_dir / ".spotify2text.json"):
        sources.append(".spotify2text.json")
    if _read_json_config(user_cfg):
        sources.append(str(user_cfg))

    return {
        "has_api_credentials": creds.has_credentials,
        "has_client_id": bool(creds.client_id),
        "has_client_secret": bool(creds.client_secret),
        "has_access_token": bool(creds.access_token),
        "client_id_masked": mask_value(creds.client_id),
        "sources": sources,
    }


def save_dotenv_credentials(
    env_path: Path,
    *,
    client_id: str | None = None,
    client_secret: str | None = None,
    access_token: str | None = None,
    clear: bool = False,
) -> Path:
    """Update Spotify credential entries in a local git-ignored .env file.

    Preserves unrelated lines/comments. Pass `clear=True` to remove all Spotify
    credential keys, or pass empty string `""` for a specific key to unset it;
    pass `None` to leave an existing key untouched.
    """
    managed_keys = (ENV_CLIENT_ID, ENV_CLIENT_SECRET, ENV_ACCESS_TOKEN)
    existing_lines: list[str] = []
    if env_path.is_file():
        try:
            existing_lines = env_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            existing_lines = []

    if clear:
        updates: dict[str, str | None] = {k: "" for k in managed_keys}
    else:
        updates = {
            ENV_CLIENT_ID: client_id,
            ENV_CLIENT_SECRET: client_secret,
            ENV_ACCESS_TOKEN: access_token,
        }

    # Preserve existing values for keys passed as None
    current_vals = parse_dotenv_file(env_path)
    final_vals: dict[str, str] = {}
    for key in managed_keys:
        incoming = updates[key]
        if incoming is None:
            if key in current_vals:
                final_vals[key] = current_vals[key]
        else:
            cleaned = incoming.strip().replace("\r", "").replace("\n", "")
            if cleaned:
                final_vals[key] = cleaned

    # Filter out old managed key lines while preserving comments & unrelated vars
    kept_lines: list[str] = []
    for line in existing_lines:
        stripped = line.strip()
        if stripped.startswith("export "):
            stripped = stripped[len("export ") :].strip()
        key_name = stripped.split("=", 1)[0].strip() if "=" in stripped and not stripped.startswith("#") else ""
        if key_name in managed_keys:
            continue
        kept_lines.append(line)

    # Strip trailing blank lines cleanly before appending updated values
    while kept_lines and not kept_lines[-1].strip():
        kept_lines.pop()

    if kept_lines and final_vals:
        kept_lines.append("")

    for key in managed_keys:
        if key in final_vals:
            kept_lines.append(f"{key}={final_vals[key]}")

    content = ("\n".join(kept_lines) + "\n") if kept_lines else ""
    env_path.parent.mkdir(parents=True, exist_ok=True)
    # Create temp file with restrictive 0600 permissions before writing any secret,
    # then atomically replace the target .env file (eliminates TOCTOU chmod window).
    tmp_path = env_path.with_name(f".{env_path.name}.tmp.{os.getpid()}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(tmp_path, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        os.replace(tmp_path, env_path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return env_path
