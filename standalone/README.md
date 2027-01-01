# spotify2text Standalone (C++20 + Dear ImGui + SDL2)

A self-contained, zero-API-key C++ desktop version of **spotify2text** for **Linux** and **Windows** — no Python runtime, no Spotify Developer keys, and no local web server required.

## Features

- **Zero API keys**: Paste any public or link-shared Spotify playlist URL, URI, short link, or 22-character ID to fetch up to 100 tracks directly via Spotify's embed page.
- **100% Offline File Mode**: Load (or drag-and-drop onto the window) a saved Spotify embed `.html` file or a previously exported `.json` file with zero network access.
- **Instant Multi-Format Export**: Switch between searchable **Table**, **Plain Text** (`Plain`, `Header`, `Track URLs`, custom `{template}`), **JSON** (pretty / compact), and **CSV** (RFC 4180).
- **One-Click Copy & Save**: Copy straight to your system clipboard or save directly into `exports/<playlist-name>.<ext>`.
- **Cross-Platform Native HTTPS**: Uses **WinHTTP** natively on Windows (zero OpenSSL DLLs needed) and **libcurl** on Linux.
- **Cassette-Futurist UI**: Built with Dear ImGui + SDL2 + OpenGL3 in the same smoked-anthracite / amber / tape-orange / green-phosphor aesthetic.

---

## Building on Linux (Ubuntu / Linux Mint / Debian)

```bash
sudo apt update
sudo apt install -y g++ cmake ninja-build libsdl2-dev libcurl4-openssl-dev libgl1-mesa-dev

cmake -S standalone -B standalone/build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build standalone/build --parallel

# Run C++ core unit tests
ctest --test-dir standalone/build --output-on-failure

# Launch the GUI
./standalone/build/spotify2text-gui
```

### Fedora
```bash
sudo dnf install gcc-c++ cmake ninja-build SDL2-devel libcurl-devel mesa-libGL-devel
```

### Arch Linux
```bash
sudo pacman -S base-devel cmake ninja sdl2 curl mesa
```

---

## Building on Windows (Visual Studio / MSVC)

Requires [CMake](https://cmake.org/) and Visual Studio Build Tools (or Visual Studio 2022 with C++ Desktop workload). Dear ImGui and static SDL2 are fetched automatically by CMake, and HTTPS uses Windows' built-in `winhttp.lib`:

```powershell
cmake -S standalone -B standalone\build -DCMAKE_BUILD_TYPE=Release
cmake --build standalone\build --config Release --parallel

# Run C++ core unit tests
ctest --test-dir standalone\build -C Release --output-on-failure

# Launch the standalone .exe
.\standalone\build\Release\spotify2text-gui.exe
```

---

## Running Core Unit Tests Without CMake (Zero Dependencies)

The core library (`json`, `models`, `parser`, `embed`, `formatters`) has zero external dependencies and compiles directly with `g++`:

```bash
make -C standalone test
```

---

## Prebuilt CI Binaries

GitHub Actions (`.github/workflows/standalone.yml`) automatically builds and tests both `spotify2text-gui` (Linux x64) and `spotify2text-gui.exe` (Windows x64) on every push to `feature/standalone` or `main`.
