# spotify2text

Convert any Spotify playlist link, URI, short link, or ID into **plain text**, **JSON**, or **CSV** — built with **zero external dependencies** (pure Python 3.10+ standard library).

> See **[USAGE.md](USAGE.md)** for the full practical guide (CLI recipes, batch exports, LAN/VM access, Spotify API walkthrough, local JSON API reference, and troubleshooting).

---

## Table of Contents

- [Why spotify2text?](#why-spotify2text)
- [How It Works](#how-it-works)
- [Quick Start](#quick-start)
- [Web UI (Phase 2)](#web-ui-phase-2)
- [Supported Link Formats](#supported-link-formats)
- [CLI Usage & Examples](#cli-usage--examples)
- [CLI Options Reference](#cli-options-reference)
- [Output Formats](#output-formats)
- [Configuration & API Keys (Optional)](#configuration--api-keys-optional)
- [Python Library Usage](#python-library-usage)
- [Project Structure](#project-structure)
- [Development & Testing](#development--testing)
- [Roadmap](#roadmap)
- [License](#license)

---

## Why spotify2text?

- **Zero setup for public playlists**: Paste a Spotify playlist URL and immediately get text, JSON, or CSV — no Spotify Developer app or API keys required.
- **Scales up with optional Spotify Web API credentials**: Add a Client ID/Secret or OAuth Bearer token whenever you need playlists with **>100 tracks**, full album/release metadata, or **private playlists**.
- **Zero dependencies**: Runs anywhere Python 3.10+ is installed using only the standard library (`urllib`, `json`, `csv`, `argparse`, `dataclasses`).
- **Clean modular design**: Core parsing, fetching, config, and formatting modules are cleanly separated from the CLI so Phase 2 (Web UI) can reuse them directly.

---

## How It Works

`spotify2text` supports two data sources, selected via `--source auto|embed|api` (default: `auto`):

1. **Zero-Setup Public Embed (`embed`)**
   - Fetches `https://open.spotify.com/embed/playlist/<id>` and extracts the server-rendered `__NEXT_DATA__` JSON payload.
   - Requires **no authentication** and works on both user-created public playlists and Spotify editorial playlists.
   - *Limitation*: Spotify's public embed returns at most **100 tracks** and omits some fields like album name / release date. If 100 tracks are returned, the CLI prints a friendly hint on `stderr` (keeping `stdout` clean for piping).

2. **Spotify Web API (`api`)**
   - Uses either a **User OAuth Bearer token** (`SPOTIFY_ACCESS_TOKEN`, supports private playlists) or **Client Credentials** (`SPOTIFY_CLIENT_ID` + `SPOTIFY_CLIENT_SECRET`).
   - Paginates through the entire playlist via `GET /v1/playlists/{id}/items?limit=100` (with automatic fallback to `/tracks` for compatibility), returning all tracks (>100), album names, release dates, and `added_at` timestamps.

3. **Auto Mode (`auto`, default)**
   - If Spotify API credentials are found, tries the **Web API** first. If Spotify's Web API restricts an editorial playlist (`403`/`404`), it automatically falls back to the **public embed** with a note on `stderr`.
   - If no credentials are configured, uses the **public embed** directly.

---

## Quick Start

### Run directly (no installation required)

```bash
# Paste a Spotify playlist URL -> outputs formatted text
python3 -m spotify2text "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"

# Or run with no arguments to paste interactively
python3 -m spotify2text
```

### Install locally as a CLI command

```bash
pip install -e .
spotify2text "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"
spotify2text-web --open
```

---

## Web UI (Phase 2)

Launch the zero-dependency local Web UI in your browser:

```bash
# Start on http://127.0.0.1:8765
python3 -m spotify2text --web

# Or specify port and auto-open your browser
python3 -m spotify2text --web --port 8765 --open

# Equivalent module entry point
python3 -m spotify2text.web --open
```

### Web UI Features
- **Instant Paste & Convert**: Paste any Spotify playlist link, URI, short link, or ID and switch between **Auto**, **Public Embed**, and **Spotify API** modes.
- **Interactive Views**:
  - **Table**: Live search/filter across title, artist, and album, with duration, explicit tags, and direct Spotify links.
  - **Plain Text**: Live toggles for `Plain (Artist - Title)`, header visibility, track URLs, and custom `{template}` strings.
  - **JSON**: Pretty-printed or single-line `--compact` toggle.
  - **CSV**: Toggleable column header row.
- **One-Click Actions**: **Copy** to clipboard, **Download** (`.txt`/`.json`/`.csv`), or **Save to `exports/`** (writes straight to your git-ignored `exports/` folder).
- **In-App Settings & Setup Tutorial**: Expand the **Settings** drawer beneath the input bar to check API mode, save/clear Spotify Web API credentials directly to your git-ignored `.env` (`chmod 600`, without ever sending secrets back to the browser), follow the built-in Spotify Developer setup walkthrough, and check version info in **About**.

---

## Supported Link Formats

You can pass any of the following to `spotify2text`:

| Format | Example |
| :--- | :--- |
| Standard share URL | `https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=...` |
| Locale-prefixed URL | `https://open.spotify.com/intl-en/playlist/37i9dQZF1DXcBWIGoYBM5M` |
| Embed URL | `https://open.spotify.com/embed/playlist/37i9dQZF1DXcBWIGoYBM5M` |
| Legacy user URL | `https://open.spotify.com/user/spotify/playlist/37i9dQZF1DXcBWIGoYBM5M` |
| Spotify URI | `spotify:playlist:37i9dQZF1DXcBWIGoYBM5M` |
| Short link | `https://spotify.link/...` or `https://spoti.fi/...` |
| Bare playlist ID | `37i9dQZF1DXcBWIGoYBM5M` |

---

## CLI Usage & Examples

```bash
# 1. Print readable numbered text to stdout (default)
python3 -m spotify2text "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"

# 2. Save straight to the git-ignored exports/ folder (auto-named from playlist title)
python3 -m spotify2text "<url>" --save                   # exports/<playlist-name>.txt
python3 -m spotify2text "<url>" -f plaintext --save      # exports/<playlist-name>.txt
python3 -m spotify2text "<url>" -f csv --save            # exports/<playlist-name>.csv
python3 -m spotify2text "<url>" -f json --save           # exports/<playlist-name>.json

# 3. Or specify a custom file path or directory (format auto-inferred from extension)
python3 -m spotify2text "<url>" -o exports/playlist.csv
python3 -m spotify2text "<url>" -o exports/playlist.json
python3 -m spotify2text "<url>" -o exports/playlist.txt
python3 -m spotify2text "<url>" -f csv -o exports/

# 4. Print JSON or CSV directly to stdout
python3 -m spotify2text "<url>" -f json
python3 -m spotify2text "<url>" -f json --compact
python3 -m spotify2text "<url>" -f csv

# 5. Plain "Artist - Title" lines (great for pasting into converters or LLM prompts)
python3 -m spotify2text "<url>" --plain

# 6. Include Spotify track URLs
python3 -m spotify2text "<url>" --urls

# 7. Custom line template
python3 -m spotify2text "<url>" --template "{position:02d}. {title} by {artists} [{duration}]"

# 8. Pipe a URL from stdin
echo "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M" | python3 -m spotify2text -f csv
```

### Custom Template Placeholders

When using `--template`, the following placeholders are available:

`{position}`, `{index}`, `{title}`, `{name}`, `{artists}`, `{artist}`, `{album}`, `{duration}`, `{duration_ms}`, `{release_date}`, `{explicit}`, `{track_id}`, `{id}`, `{url}`, `{uri}`, `{added_at}`.

---

## CLI Options Reference

| Flag | Description |
| :--- | :--- |
| `url` | Spotify playlist URL, URI, short link, or ID (omit to prompt interactively or read stdin). |
| `-f, --format {text,txt,plaintext,json,csv}` | Output format (defaults to extension of `-o`, otherwise `text`). |
| `-o, --output PATH` | Write output to a file (or directory for auto-naming) instead of stdout. |
| `-s, --save` | Save output to the git-ignored `exports/` folder named after the playlist. |
| `--plain` | Text mode: omit header and track numbers (`Artist - Title` per line). |
| `--no-header` | Omit the playlist header (text) or column header row (CSV). |
| `--urls` | Text mode: append each track's Spotify URL. |
| `--template STR` | Text mode: custom Python format string per track. |
| `--compact` | JSON mode: output minified single-line JSON. |
| `--source {auto,embed,api}` | Choose data source (default: `auto`). |
| `--token TOKEN` | Spotify OAuth Bearer token. |
| `--client-id ID` | Spotify Web API Client ID. |
| `--client-secret SECRET` | Spotify Web API Client Secret. |
| `--timeout SECONDS` | HTTP timeout in seconds (default: `15`). |
| `-q, --quiet` | Suppress non-error informational notes on stderr. |
| `--web` | Launch the local Web UI server instead of running in CLI mode. |
| `--host HOST` | Web UI mode: host interface to bind (default: `127.0.0.1`). |
| `--port PORT` | Web UI mode: port to listen on (default: `8765`). |
| `--open` | Web UI mode: open the browser automatically on startup. |
| `-V, --version` | Print version and exit. |

---

## Output Formats

### Text (default)

```text
# Today’s Top Hits (by Spotify, 50 tracks)
https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M

1. KAROL G, Judeline, rusowsky - BbY WOW
2. Ashe - Stop The Wedding!
3. Tate McRae - Housewife
```

### JSON (`-f json`)

```json
{
  "id": "37i9dQZF1DXcBWIGoYBM5M",
  "name": "Today’s Top Hits",
  "owner": "Spotify",
  "description": "",
  "url": "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
  "source": "embed",
  "total_tracks": 50,
  "fetched_tracks": 50,
  "truncated": false,
  "tracks": [
    {
      "position": 1,
      "title": "BbY WOW",
      "artists": ["KAROL G", "Judeline", "rusowsky"],
      "album": "",
      "duration_ms": 225834,
      "release_date": "",
      "explicit": false,
      "track_id": "3h5T5JypYU7huFiVYhv1dr",
      "uri": "spotify:track:3h5T5JypYU7huFiVYhv1dr",
      "url": "https://open.spotify.com/track/3h5T5JypYU7huFiVYhv1dr",
      "added_at": "",
      "artists_str": "KAROL G, Judeline, rusowsky",
      "duration": "3:45"
    }
  ]
}
```

### CSV (`-f csv`)

```csv
position,title,artists,album,duration_ms,duration,release_date,explicit,track_id,url,uri
1,BbY WOW,"KAROL G, Judeline, rusowsky",,225834,3:45,,false,3h5T5JypYU7huFiVYhv1dr,https://open.spotify.com/track/3h5T5JypYU7huFiVYhv1dr,spotify:track:3h5T5JypYU7huFiVYhv1dr
```

---

## Configuration & API Keys (Optional)

You do **not** need any API keys for public playlists up to 100 tracks.

If you want to export playlists with **>100 tracks**, retrieve **full album/release metadata**, or export **private playlists**, `spotify2text` looks for credentials in this priority order (highest to lowest):

1. **CLI flags**: `--token`, `--client-id`, `--client-secret`
2. **Environment variables**: `SPOTIFY_ACCESS_TOKEN`, `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`
3. **Project `.env` file**: `./.env` in the current working directory
4. **Local JSON config**: `./.spotify2text.json` in the current working directory
5. **User JSON config**: `~/.config/spotify2text/config.json` (or `$XDG_CONFIG_HOME/spotify2text/config.json`)

### Recommended Setup with `.env`

Copy the tracked template [`.env.example`](.env.example) to `.env` and fill in your credentials:

```bash
cp .env.example .env
```

```dotenv
SPOTIFY_CLIENT_ID=your-client-id
SPOTIFY_CLIENT_SECRET=your-client-secret
# Or for private playlists:
# SPOTIFY_ACCESS_TOKEN=your-oauth-token
```

### Or Use a User-Level Config File (Outside the Repo)

Create `~/.config/spotify2text/config.json`:

```json
{
  "client_id": "your-client-id",
  "client_secret": "your-client-secret"
}
```

### Security & `.gitignore`

All local secret and config file locations are excluded in [`.gitignore`](.gitignore) so credentials are never committed by accident:
- `.env` and `.env.*` (only the empty `.env.example` template is tracked)
- `.spotify2text.json`, `config.json`, `config.local.*`, `secrets.*`, `credentials.json`, `.credentials/`
- `*.key`, `*.secret`, `*.pem`
- Exported playlist directories: `exports/` and `output/`

---

## Python Library Usage

You can import `spotify2text` directly in Python scripts or web backends:

```python
from spotify2text import fetch_playlist, format_playlist

playlist = fetch_playlist("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")

print(format_playlist(playlist, "text", plain=True))
json_output = format_playlist(playlist, "json")
csv_output = format_playlist(playlist, "csv")
```

---

## Project Structure

```text
spotify2text/
├── .env.example             # Safe template for optional Spotify API credentials
├── .gitignore               # Ignores .env, local configs, keys, Python & editor artifacts
├── pyproject.toml           # Package metadata & `spotify2text` CLI entry point
├── README.md                # Overview & reference documentation
├── USAGE.md                 # Practical recipes, LAN/VM guide, JSON API & troubleshooting
├── spotify2text/
│   ├── __init__.py          # Public library exports
│   ├── __main__.py          # `python3 -m spotify2text` entry point
│   ├── cli.py               # Command-line interface
│   ├── config.py            # Zero-dependency .env & config file credential loader
│   ├── fetchers.py          # Public embed & Spotify Web API fetchers
│   ├── formatters.py        # Text, JSON, and CSV formatters
│   ├── models.py            # Track & Playlist dataclasses
│   ├── parser.py            # Spotify URL/URI/short-link/ID parser
│   ├── web.py               # Zero-dependency local Web UI & JSON API server
│   └── static/
│       ├── index.html       # Single-page Web UI markup
│       ├── style.css        # Cassette-futurist hardware deck styling
│       └── app.js           # Client-side table filter, live formatters, settings, copy/download/save
└── tests/
    ├── test_cli.py
    ├── test_config.py
    ├── test_fetchers.py
    ├── test_formatters.py
    ├── test_parser.py
    └── test_web.py
```

---

## Development & Testing

Run the full unit test suite (pure `unittest`, no external test runner needed):

```bash
python3 -m unittest discover -s tests -v
```

---

## Roadmap

- **Phase 1 — CLI & Core Library** *(v0.1.0 — Done)*: Zero-setup public embed + optional Web API, `text`/`json`/`csv` exports, custom templates, `.env`/config loader, `--save`, unit tests.
- **Phase 2 — Web UI & Docs** *(v1.0.0 — Released)*: Zero-dependency local browser interface (`python3 -m spotify2text --web`) in a cassette-futurist hardware deck aesthetic with live searchable track table, Plain Text/JSON/CSV tabs, custom templates, in-app Settings drawer & tutorial, copy/download/save to git-ignored `exports/`, and full [USAGE.md](USAGE.md).
- **Phase 3 — Standalone C++ Desktop App** *(v1.1.0 — `feature/standalone`)*: Zero-API-key, offline-capable C++20 + Dear ImGui + SDL2 desktop GUI for Linux & Windows ([standalone/README.md](standalone/README.md)) with automated GitHub Actions release builds.

---

## License

Licensed under the [GNU General Public License v3.0](LICENSE) (GPL-3.0-or-later).
