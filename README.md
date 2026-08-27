# YouTube Downloader EZ

A desktop GUI for downloading YouTube videos, audio, playlists, and batches of URLs, built with PyQt6 and [yt-dlp](https://github.com/yt-dlp/yt-dlp).

## Features

- **Single video/audio download** — paste a URL or type a search query, preview the thumbnail/title/author, and download as MP3, M4A, FLAC, WAV, Opus, MP4, MKV, or WebM.
- **Playlist download** — fetch an entire playlist, review the list of videos, and batch-download them all to a chosen folder and format.
- **URL list download** — paste or load a `.txt` file of URLs (one per line) and batch-download them.
- **Metadata & thumbnail embedding** — downloads are tagged with metadata and embedded thumbnails automatically via FFmpeg.
- **Subtitles** — video downloads include English and Turkish subtitles when available.
- **Configurable cookie handling** — pull cookies from a specific browser, auto-detect an installed browser, or download without cookies at all (useful for age-restricted or private content).
- **Selectable Qt theme** — pick any style available on your system (e.g. Fusion) or use the OS default.
- **Album name override** — force a custom album tag on downloaded audio files.
- **Multi-language UI** — the interface can be translated by dropping a text file into the `lang/` folder (see [Adding a language](#adding-a-language) below).

## Requirements

- Python 3.9+
- [PyQt6](https://pypi.org/project/PyQt6/)
- [yt-dlp](https://pypi.org/project/yt-dlp/)
- [FFmpeg](https://ffmpeg.org/) installed and available on your system `PATH` (used for merging, audio extraction, metadata tagging, and thumbnail embedding — **not bundled**, you must install it separately)

## Installation

```bash
git clone <this repository>
cd <this repository>
pip install PyQt6 yt-dlp
```

Then install FFmpeg for your platform:

- **Windows**: download a build from [ffmpeg.org](https://ffmpeg.org/download.html) and add it to your `PATH`, or `winget install ffmpeg`
- **macOS**: `brew install ffmpeg`
- **Linux**: `sudo apt install ffmpeg` (Debian/Ubuntu), `sudo pacman -S ffmpeg` (Arch), or your distro's equivalent

## Usage

```bash
python main.py
```

- **Download Video/Audio** — paste a URL or a search query, hit Search, pick a result, choose a format, and click Download.
- **Download Playlist** — paste a playlist URL, click Fetch, choose an output folder and format, then Download.
- **Download as an URL list** — paste URLs (one per line) or load them from a `.txt` file, click Fetch, then Download.
- **Settings** — configure language, cookie source, Qt theme, and album name override. Changes are saved automatically.

## Settings storage

Settings are stored in `config.ini`, created automatically next to `main.py` on first run:

```ini
[General]
language = "English"
cookies = auto
qt_theme = fusion
override_album = ""
```

## Adding a language

Translations live in a `lang/` folder next to `main.py`. Each file is a plain text file named after the language (e.g. `lang/Turkce.txt`), containing one translated string per line, **in the exact order** the app expects. The easiest way to create a new one is to copy `lang/Turkce.txt` and translate each line while keeping the line order intact.

Once a `.txt` file is in the `lang/` folder, it automatically appears in the Language dropdown on the Settings tab, using the filename (without `.txt`) as its display name.

If a translation file is missing a line or left blank, that entry falls back to English automatically, so a partial translation is always safe to use.

## License

This project is licensed under the **GNU General Public License v3.0** — see [LICENSE](LICENSE) for the full text.

This is a requirement, not just a preference: the app depends on **PyQt6**, which Riverbank Computing distributes under a dual GPLv3 / commercial license. If you distribute this application without a paid commercial PyQt6 license, the whole application must be licensed under GPL-compatible terms — a permissive license like MIT or Apache 2.0 would not be legally compatible with PyQt6's GPL terms in that case.

## Acknowledgments

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) — Unlicense (public domain)
- [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) — GPL v3 / commercial, © Riverbank Computing
- [FFmpeg](https://ffmpeg.org/) — LGPL/GPL depending on build configuration, © FFmpeg contributors
