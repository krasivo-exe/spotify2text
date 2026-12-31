# spotify2text Usage Guide

Practical recipes for running **spotify2text** via the CLI, the local Web UI (including LAN & VM access), optional Spotify Web API credentials, and the local JSON API.

---

## Table of Contents

- [1. CLI Cheat Sheet](#1-cli-cheat-sheet)
- [2. Batch-Converting Multiple Playlists](#2-batch-converting-multiple-playlists)
- [3. Web UI Guide](#3-web-ui-guide)
- [4. Accessing the Web UI Over Your LAN](#4-accessing-the-web-ui-over-your-lan)
- [5. Spotify Web API Setup (>100 Tracks & Private Playlists)](#5-spotify-web-api-setup-100-tracks--private-playlists)
- [6. Local Web Server JSON API Reference](#6-local-web-server-json-api-reference)
- [7. Troubleshooting](#7-troubleshooting)

---

## 1. CLI Cheat Sheet

Run directly with Python 3.10+ (zero dependencies):

```bash
# Interactive paste prompt (prints numbered plaintext)
python3 -m spotify2text

# Print numbered plaintext, JSON, or CSV to stdout
python3 -m spotify2text "<url>"
python3 -m spotify2text "<url>" -f json
python3 -m spotify2text "<url>" -f json --compact
python3 -m spotify2text "<url>" -f csv

# Save to the git-ignored exports/ folder (auto-named from playlist title)
python3 -m spotify2text "<url>" -f plaintext --save   # exports/<name>.txt
python3 -m spotify2text "<url>" -f csv --save         # exports/<name>.csv
python3 -m spotify2text "<url>" -f json --save        # exports/<name>.json

# Write to a specific path (format inferred from extension) or directory
python3 -m spotify2text "<url>" -o exports/setlist.csv
python3 -m spotify2text "<url>" -f json -o exports/

# Clean "Artist - Title" lines (no header or track numbers)
python3 -m spotify2text "<url>" --plain --save

# Append Spotify track URLs or use a custom line template
python3 -m spotify2text "<url>" --urls
python3 -m spotify2text "<url>" --template "{position:02d}. {title} by {artists} [{duration}]"

# Pipe a playlist link from stdin
echo "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M" | python3 -m spotify2text -f csv
```

If installed via `pip install -e .`, replace `python3 -m spotify2text` with `spotify2text` and `python3 -m spotify2text --web` with `spotify2text-web`.

### Template Placeholders (`--template`)

| Placeholder | Meaning |
| :--- | :--- |
| `{position}` / `{index}` | 1-based track number |
| `{title}` / `{name}` | Track or episode title |
| `{artists}` | All artists, comma-separated |
| `{artist}` | Primary (first) artist |
| `{album}` | Album name *(populated via Spotify Web API)* |
| `{duration}` | Formatted duration (`M:SS` or `H:MM:SS`) |
| `{duration_ms}` | Duration in milliseconds |
| `{release_date}` | Album release date *(populated via Spotify Web API)* |
| `{explicit}` | `"explicit"` or empty string |
| `{track_id}` / `{id}` | 22-character Spotify track ID |
| `{url}` | Canonical `https://open.spotify.com/track/...` URL |
| `{uri}` | Spotify URI (`spotify:track:...`) |
| `{added_at}` | ISO timestamp when added *(populated via Spotify Web API)* |

---

## 2. Batch-Converting Multiple Playlists

Put one Spotify playlist URL per line in a file (e.g. `playlists.txt`) and loop over it:

```bash
while IFS= read -r url; do
  [ -z "$url" ] && continue
  python3 -m spotify2text "$url" -f plaintext --save
done < playlists.txt
```

All outputs land in `exports/` (git-ignored) named after each playlist.

---

## 3. Web UI Guide

Launch the local browser interface:

```bash
# Default: http://127.0.0.1:8765
python3 -m spotify2text --web

# Auto-open your browser on a custom port
python3 -m spotify2text --web --port 8765 --open

# Or use the web module directly (supports custom --export-dir)
python3 -m spotify2text.web --port 8765 --export-dir exports --open
```

### Workflow
1. **Paste a playlist link** (share URL, `/intl-*`, `/embed/`, URI, short link, or bare ID) and click **Convert**.
2. **Switch views instantly** (no re-fetching):
   - **Table**: Search/filter tracks live by title, artist, or album.
   - **Plain Text**: Toggle `Plain (Artist - Title)`, header visibility, track URLs, or enter a custom `{template}`.
   - **JSON**: Toggle pretty-printed vs. single-line compact JSON.
   - **CSV**: Toggle the column header row.
3. **Export**:
   - **Copy**: Copies the currently displayed format to your clipboard.
   - **Download**: Downloads `<playlist-name>.txt`, `.json`, or `.csv` in your browser.
   - **Save to `exports/`**: Writes the file directly into the server's git-ignored `exports/` folder.
4. **Settings Drawer**: Click **Settings** right under the URL bar to check API status, configure or clear Spotify API keys (saved to `.env` with `chmod 600`), follow the built-in setup tutorial, or view version info in **About**.

---

## 4. Accessing the Web UI Over Your LAN

By default, `--web` binds strictly to `127.0.0.1` (localhost only).

### Option A: Direct LAN Access (Same Machine on Your Home Network)

1. Start the server bound to all interfaces:
   ```bash
   python3 -m spotify2text --web --host 0.0.0.0 --port 8765
   ```
2. Find this machine's LAN IP:
   ```bash
   hostname -I
   ```
3. If `ufw` is active, restrict port `8765` to your local subnet only (replace `192.168.1.0/24` with your LAN subnet):
   ```bash
   sudo ufw allow from 192.168.1.0/24 to any port 8765 proto tcp
   ```
4. Open **`http://<lan-ip>:8765`** from another device on the same network.

### Option B: SSH Tunnel (No Firewall Changes Needed)

Keep the server safely bound to `127.0.0.1:8765`, and forward the port from your client machine:

```bash
ssh -L 8765:127.0.0.1:8765 <user>@<server-lan-ip>
```

Then open **`http://127.0.0.1:8765`** on the client machine.

### Option C: Running Inside a NAT Virtual Machine (e.g. libvirt `192.168.122.x`)

If `spotify2text` runs inside a NAT VM that your other LAN devices cannot route to directly:

- **For a single client via SSH JumpHost:**
  ```bash
  ssh -J <host-user>@<vm-host-lan-ip> -L 8765:127.0.0.1:8765 <vm-user>@<vm-ip>
  ```
  Then visit `http://127.0.0.1:8765` on your client.
- **To expose LAN-only via the VM host:**
  On the **VM host**, relay port `8765` over SSH to the VM and restrict the VM host firewall to your LAN:
  ```bash
  ssh -N -L 0.0.0.0:8765:127.0.0.1:8765 <vm-user>@<vm-ip>
  sudo ufw allow from 192.168.1.0/24 to any port 8765 proto tcp
  ```
  Then open **`http://<vm-host-lan-ip>:8765`** from any device on your LAN.

---

## 5. Spotify Web API Setup (>100 Tracks & Private Playlists)

Public and link-shared playlists up to **100 tracks** work out of the box with zero configuration. To fetch **>100 tracks**, full album/release metadata, or truly locked **private playlists**:

1. Go to [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) and click **Create app**.
2. Set:
   - **Redirect URI:** `http://127.0.0.1:8888/callback` *(Spotify requires `127.0.0.1`, not `localhost`)*
   - **APIs used:** **Web API**
3. Copy your **Client ID** and **Client Secret** from the app's **Settings**.
4. Configure them either:
   - Via the Web UI's **Settings** drawer (**Save to `.env`**), or
   - Manually by copying `.env.example` to `.env`:
     ```bash
     cp .env.example .env
     ```
     ```dotenv
     SPOTIFY_CLIENT_ID=your-client-id
     SPOTIFY_CLIENT_SECRET=your-client-secret
     # Optional: User OAuth token with playlist-read-private for locked private playlists
     # SPOTIFY_ACCESS_TOKEN=your-oauth-token
     ```

### Credential Resolution Order (Highest to Lowest)
1. CLI flags (`--token`, `--client-id`, `--client-secret`)
2. Process environment variables (`SPOTIFY_ACCESS_TOKEN`, `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`)
3. Local `./.env` (git-ignored)
4. Local `./.spotify2text.json` (git-ignored)
5. User config `~/.config/spotify2text/config.json` (outside the repo)

---

## 6. Local Web Server JSON API Reference

When the Web UI server is running (default `http://127.0.0.1:8765`), you can also call its JSON endpoints directly:

### `GET /api/status`
Returns version, export directory, and non-sensitive credential status (never exposes secrets).

```bash
curl -s http://127.0.0.1:8765/api/status
```

### `POST /api/convert`
Fetches and converts a playlist, returning structured track metadata plus pre-rendered `text`, `json`, and `csv`.

```bash
curl -s -X POST http://127.0.0.1:8765/api/convert \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
    "source": "auto",
    "plain": false,
    "include_header": true,
    "include_urls": false,
    "compact": false
  }'
```

### `POST /api/save`
Saves rendered content cleanly inside the configured git-ignored `exports/` directory (sanitizes filenames and blocks path traversal).

```bash
curl -s -X POST http://127.0.0.1:8765/api/save \
  -H "Content-Type: application/json" \
  -d '{
    "filename": "my-playlist",
    "format": "plaintext",
    "content": "Artist - Title\n"
  }'
```

### `POST /api/settings`
Updates or clears Spotify API keys in the local git-ignored `.env` (`chmod 600`). Omitted fields preserve existing values.

```bash
# Save keys
curl -s -X POST http://127.0.0.1:8765/api/settings \
  -H "Content-Type: application/json" \
  -d '{"client_id": "...", "client_secret": "..."}'

# Clear saved keys
curl -s -X POST http://127.0.0.1:8765/api/settings \
  -H "Content-Type: application/json" \
  -d '{"clear": true}'
```

---

## 7. Troubleshooting

- **Playlist stopped at 100 tracks**: Spotify's public embed caps responses at 100 tracks. Add your `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` via `.env` or the Web UI **Settings** drawer to paginate through all tracks.
- **Spotify editorial playlist returned 403/404 on Web API**: Spotify restricts some official editorial playlists on the Web API. Leaving `--source auto` (default) automatically falls back to the public embed with a note on `stderr`.
- **`INVALID_CLIENT: Invalid redirect URI` in Spotify Dashboard**: Spotify blocks `localhost` redirect URIs — use `http://127.0.0.1:8888/callback` instead.
- **Can't connect from another device on the LAN**: Make sure the server was started with `--host 0.0.0.0`, check `ufw`, or use the SSH tunnel steps in [Section 4](#4-accessing-the-web-ui-over-your-lan).
