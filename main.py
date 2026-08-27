import sys
import os
import re
import configparser
import urllib.request
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QLabel, QComboBox, QFileDialog,
    QProgressBar, QTextEdit, QTabWidget, QListWidget, QListWidgetItem,
    QDialog, QMessageBox, QSplitter, QSizePolicy, QStatusBar,
    QFormLayout, QGroupBox, QStyleFactory, QMenu
)
from PyQt6.QtCore import QThread, pyqtSignal, Qt
from PyQt6.QtGui import QPixmap, QResizeEvent
import yt_dlp

try:
    from yt_dlp.cookies import extract_cookies_from_browser as _extract_cookies_from_browser
except ImportError:
    _extract_cookies_from_browser = None

# Browsers yt-dlp knows how to pull cookies from. Order matters for "Automatic" detection.
SUPPORTED_COOKIE_BROWSERS = [
    "chrome", "firefox", "edge", "brave", "chromium",
    "opera", "vivaldi", "safari", "whale",
]

APP_VERSION = "1.0"
GITHUB_AUTHOR_URL = "https://github.com/your-username"
GITHUB_PROJECT_URL = "https://github.com/your-username/youtube-downloader-ez"

CONFIG_FILENAME = "config.ini"
LANG_DIRNAME = "lang"


def resolve_automatic_browser():
    """Probe installed browsers for a usable cookie store. Returns a browser
    name understood by yt-dlp, or None if nothing usable was found."""
    if _extract_cookies_from_browser is None:
        return None
    for browser in SUPPORTED_COOKIE_BROWSERS:
        try:
            jar = _extract_cookies_from_browser(browser)
            if jar is not None:
                return browser
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# Settings persistence (config.ini next to this script)
# ---------------------------------------------------------------------------

def get_app_dir():
    return os.path.dirname(os.path.abspath(__file__))


def get_config_path():
    return os.path.join(get_app_dir(), CONFIG_FILENAME)


def _unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def load_config():
    """Reads config.ini next to the script. Falls back to defaults for
    anything missing so a partial or absent file never breaks startup."""
    defaults = {
        "language": "English",
        "cookies": "auto",
        "qt_theme": "System Default",
        "override_album": "",
    }
    path = get_config_path()
    if os.path.exists(path):
        parser = configparser.ConfigParser()
        try:
            parser.read(path, encoding="utf-8")
            if parser.has_section("General"):
                for key in defaults:
                    if parser.has_option("General", key):
                        defaults[key] = _unquote(parser.get("General", key))
        except (configparser.Error, OSError):
            pass
    return defaults


def save_config(values):
    parser = configparser.ConfigParser()
    parser["General"] = {
        "language": f'"{values.get("language", "English")}"',
        "cookies": values.get("cookies", "auto"),
        "qt_theme": values.get("qt_theme", "System Default"),
        "override_album": f'"{values.get("override_album", "")}"',
    }
    try:
        with open(get_config_path(), "w", encoding="utf-8") as f:
            parser.write(f)
    except OSError:
        pass


def resolve_theme_name(name):
    """Matches a saved theme name against QStyleFactory.keys() case-insensitively,
    since config.ini may store it lowercase (e.g. 'fusion')."""
    if not name or name.strip().lower() == "system default":
        return "System Default"
    for key in QStyleFactory.keys():
        if key.lower() == name.strip().lower():
            return key
    return name


# ---------------------------------------------------------------------------
# Language / translation loading (lang/*.txt next to this script)
# ---------------------------------------------------------------------------

# Order here MUST match the line order in every lang/*.txt file.
LANG_KEYS = [
    "tab_single", "tab_playlist", "tab_urllist", "tab_settings",
    "input_placeholder", "btn_search", "btn_download", "btn_description",
    "lbl_title", "lbl_author", "btn_fetch", "btn_choose_folder",
    "lbl_playlist_title", "lbl_playlist_author", "lbl_urllist_input_title",
    "btn_open_file", "lbl_video_list_title", "lbl_language", "lbl_cookies",
    "lbl_qt_theme", "lbl_album_override", "lbl_album_override_hint",
    "about_title", "about_version_prefix", "about_qt",
    "about_github_author", "about_github_project",
]

DEFAULT_STRINGS = {
    "tab_single": "Download Video/Audio",
    "tab_playlist": "Download Playlist",
    "tab_urllist": "Download as an URL list",
    "tab_settings": "Settings",
    "input_placeholder": "Paste YouTube URL or Search query...",
    "btn_search": "🔍 Search",
    "btn_download": "⬇ Download!",
    "btn_description": "Open Description",
    "lbl_title": "Title",
    "lbl_author": "Author",
    "btn_fetch": "Fetch",
    "btn_choose_folder": "Choose folder",
    "lbl_playlist_title": "Playlist title",
    "lbl_playlist_author": "Playlist author",
    "lbl_urllist_input_title": "URL list (seperate with new line)",
    "btn_open_file": "Open a file",
    "lbl_video_list_title": "Video list",
    "lbl_language": "Language:",
    "lbl_cookies": "Use cookies from browser:",
    "lbl_qt_theme": "Qt theme:",
    "lbl_album_override": "Overridden album name:",
    "lbl_album_override_hint": "(Leave blank to disable)",
    "about_title": "About",
    "about_version_prefix": "Version",
    "about_qt": "About Qt",
    "about_github_author": "Check my GitHub! (right click to copy)",
    "about_github_project": "This project's GitHub page (right click to copy)",
}


def get_lang_dir():
    return os.path.join(get_app_dir(), LANG_DIRNAME)


def list_available_languages():
    """English is always available (built into the app). Anything else is
    whatever *.txt files exist in the lang/ folder, named after the language."""
    languages = ["English"]
    lang_dir = get_lang_dir()
    if os.path.isdir(lang_dir):
        for fname in sorted(os.listdir(lang_dir)):
            if fname.lower().endswith(".txt"):
                name = os.path.splitext(fname)[0]
                if name not in languages:
                    languages.append(name)
    return languages


def load_language(name):
    """Loads lang/<name>.txt as a positional list of strings matching LANG_KEYS.
    Missing files or missing/blank lines fall back to the English defaults,
    so a partial translation never leaves a widget blank."""
    strings = dict(DEFAULT_STRINGS)
    if not name or name == "English":
        return strings

    path = os.path.join(get_lang_dir(), f"{name}.txt")
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = [line.rstrip("\n").rstrip("\r") for line in f.readlines()]
    except OSError:
        return strings

    for key, value in zip(LANG_KEYS, lines):
        if value.strip():
            strings[key] = value
    return strings


class ResizableImageLabel(QLabel):
    """Custom QLabel that rescales its pixmap cleanly within parent boundaries."""
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._pixmap = None
        self.setMinimumSize(1, 1)

    def set_custom_pixmap(self, pixmap: QPixmap):
        self._pixmap = pixmap
        self.update_scaled_pixmap()

    def update_scaled_pixmap(self):
        if self._pixmap and not self._pixmap.isNull():
            target_size = self.size()
            scaled = self._pixmap.scaled(
                target_size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            super().setPixmap(scaled)

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self.update_scaled_pixmap()


class LinkLabel(QLabel):
    """A clickable label that opens `url` on left click and offers
    'Copy link' on right click, matching the ui4.png mockup."""
    def __init__(self, text, url, parent=None):
        super().__init__(parent)
        self._url = url
        self.set_text(text)
        self.setOpenExternalLinks(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_text(self, text):
        self.setText(f'<a href="{self._url}">{text}</a>')

    def _show_context_menu(self, pos):
        menu = QMenu(self)
        copy_action = menu.addAction("Copy link")
        chosen = menu.exec(self.mapToGlobal(pos))
        if chosen == copy_action:
            QApplication.clipboard().setText(self._url)


class ThumbnailLoader(QThread):
    loaded_signal = pyqtSignal(QPixmap)

    def __init__(self, url, fallback_url=None):
        super().__init__()
        self.url = url
        self.fallback_url = fallback_url

    def run(self):
        pixmap = QPixmap()
        try:
            req = urllib.request.Request(self.url, headers={'User-Agent': 'Mozilla/5.0'})
            data = urllib.request.urlopen(req, timeout=5).read()
            pixmap.loadFromData(data)
        except Exception:
            pass

        if (pixmap.isNull() or pixmap.width() <= 120) and self.fallback_url:
            try:
                req = urllib.request.Request(self.fallback_url, headers={'User-Agent': 'Mozilla/5.0'})
                data = urllib.request.urlopen(req, timeout=5).read()
                pixmap.loadFromData(data)
            except Exception:
                pass

        if not pixmap.isNull():
            self.loaded_signal.emit(pixmap)


class MetadataFetcher(QThread):
    finished_signal = pyqtSignal(dict)
    error_signal = pyqtSignal(str)

    def __init__(self, search_query):
        super().__init__()
        self.search_query = search_query

    def run(self):
        ydl_opts = {
            'extract_flat': True,
            'skip_download': True,
            'no_color': True,
            'extractor_args': {
                'youtube': {
                    'player_client': ['mweb', 'android', 'ios'],
                }
            },
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(self.search_query, download=False)
                if info:
                    self.finished_signal.emit(info)
                else:
                    self.error_signal.emit("No information returned.")
        except Exception as e:
            self.error_signal.emit(str(e))


class BatchMetadataFetcher(QThread):
    item_fetched_signal = pyqtSignal(dict)
    finished_signal = pyqtSignal()

    def __init__(self, urls):
        super().__init__()
        self.urls = urls

    def run(self):
        ydl_opts = {
            'extract_flat': True,
            'skip_download': True,
            'no_color': True,
            'extractor_args': {
                'youtube': {
                    'player_client': ['mweb', 'android', 'ios'],
                }
            },
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            for url in self.urls:
                try:
                    info = ydl.extract_info(url, download=False)
                    if info:
                        self.item_fetched_signal.emit(info)
                except Exception as e:
                    self.item_fetched_signal.emit({
                        'title': f"Error: {url}",
                        'uploader': str(e),
                        'webpage_url': url
                    })
        self.finished_signal.emit()


class DownloadWorker(QThread):
    progress_signal = pyqtSignal(float)
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, url, output_path, output_format, cookie_option=None, album_override=None):
        super().__init__()
        self.url = url
        self.output_path = output_path
        self.output_format = output_format.lower()
        self.is_cancelled = False
        # cookie_option: None (no cookies), "auto" (probe installed browsers),
        # or a specific browser name string.
        self.cookie_option = cookie_option
        self.album_override = album_override or None

    def progress_hook(self, d):
        if self.is_cancelled:
            raise Exception("Download cancelled by user.")

        if d.get('status') == 'downloading':
            total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
            downloaded = d.get('downloaded_bytes', 0)
            if total > 0:
                percent = (downloaded / total) * 100
                self.progress_signal.emit(percent)

            percent_str = d.get('_percent_str', '').strip()
            speed_str = d.get('_speed_str', '').strip()
            eta_str = d.get('_eta_str', '').strip()
            self.log_signal.emit(f"Downloading: {percent_str} | Speed: {speed_str} | ETA: {eta_str}")

        elif d.get('status') == 'finished':
            self.log_signal.emit("Download finished. Processing metadata & tags...")

    def run(self):
        directory, filename = os.path.split(self.output_path)
        sanitized_filename = filename.replace(" ", "_")
        final_target_path = os.path.join(directory, sanitized_filename)

        ydl_opts = {
            'outtmpl': final_target_path,
            'progress_hooks': [self.progress_hook],
            'writethumbnail': True,
            'no_color': True,
            'extractor_args': {
                'youtube': {
                    'player_client': ['mweb', 'android', 'ios'],
                }
            },
            'postprocessors': [
                {'key': 'FFmpegMetadata', 'add_metadata': True},
                {'key': 'EmbedThumbnail'},
            ],
        }

        browser = None
        if self.cookie_option == "auto":
            self.log_signal.emit("Checking installed browsers for cookies...")
            browser = resolve_automatic_browser()
            if browser:
                self.log_signal.emit(f"Using cookies from {browser}.")
            else:
                self.log_signal.emit("No usable browser cookies found, continuing without.")
        elif self.cookie_option:
            browser = self.cookie_option

        if browser:
            ydl_opts['cookiesfrombrowser'] = (browser,)

        if self.album_override:
            ydl_opts['postprocessor_args'] = {
                'ffmpegmetadata': ['-metadata', f'album={self.album_override}']
            }

        audio_formats = ['mp3', 'm4a', 'flac', 'wav', 'opus']
        
        if self.output_format in audio_formats:
            ydl_opts.update({
                'format': 'bestaudio/best',
                'postprocessors': [
                    {
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': self.output_format,
                        'preferredquality': '0' if self.output_format in ['flac', 'wav'] else '320',
                    },
                    {'key': 'FFmpegMetadata', 'add_metadata': True},
                    {'key': 'EmbedThumbnail'},
                ],
            })
        else:
            ydl_opts.update({
                'format': 'bestvideo+bestaudio/best',
                'merge_output_format': self.output_format,
                'writesubtitles': True,
                'writeautomaticsub': True,
                'subtitleslangs': ['en', 'tr'],
            })
            ydl_opts['postprocessors'].append({'key': 'FFmpegEmbedSubtitle'})

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                self.log_signal.emit(f"Fetching stream data for: {self.url}")
                error_code = ydl.download([self.url])
                if error_code != 0:
                    raise Exception("yt-dlp encountered an error during download.")
            self.finished_signal.emit(True, f"Download completed: {sanitized_filename}")
        except Exception as e:
            self.finished_signal.emit(False, str(e))

    def cancel(self):
        self.is_cancelled = True


class PlaylistDownloadWorker(QThread):
    total_progress_signal = pyqtSignal(float)
    item_progress_signal = pyqtSignal(float)
    item_status_signal = pyqtSignal(int, int)
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, entries, save_directory, output_format, cookie_option=None, album_override=None):
        super().__init__()
        self.entries = entries
        self.save_directory = save_directory
        self.output_format = output_format.lower()
        self.is_cancelled = False
        self.cookie_option = cookie_option
        self.album_override = album_override or None
        self._resolved_browser = None
        self._resolved_once = False

    def progress_hook(self, d):
        if self.is_cancelled:
            raise Exception("Download cancelled by user.")

        if d.get('status') == 'downloading':
            total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
            downloaded = d.get('downloaded_bytes', 0)
            if total > 0:
                percent = (downloaded / total) * 100
                self.item_progress_signal.emit(percent)

            percent_str = d.get('_percent_str', '').strip()
            speed_str = d.get('_speed_str', '').strip()
            eta_str = d.get('_eta_str', '').strip()
            self.log_signal.emit(f"Downloading: {percent_str} | Speed: {speed_str} | ETA: {eta_str}")

    def _get_cookie_browser(self):
        """Resolve the browser to pull cookies from once per batch, not per item."""
        if self._resolved_once:
            return self._resolved_browser

        self._resolved_once = True
        if self.cookie_option == "auto":
            self.log_signal.emit("Checking installed browsers for cookies...")
            self._resolved_browser = resolve_automatic_browser()
            if self._resolved_browser:
                self.log_signal.emit(f"Using cookies from {self._resolved_browser}.")
            else:
                self.log_signal.emit("No usable browser cookies found, continuing without.")
        elif self.cookie_option:
            self._resolved_browser = self.cookie_option
        return self._resolved_browser

    def run(self):
        total_items = len(self.entries)
        audio_formats = ['mp3', 'm4a', 'flac', 'wav', 'opus']
        browser = self._get_cookie_browser()

        for idx, entry in enumerate(self.entries, start=1):
            if self.is_cancelled:
                self.finished_signal.emit(False, "Download cancelled by user.")
                return

            self.item_status_signal.emit(idx, total_items)
            self.item_progress_signal.emit(0)

            title = entry.get('title', f"video_{idx}")
            target_file = os.path.join(self.save_directory, f"%(title)s.%(ext)s")

            ydl_opts = {
                'outtmpl': target_file,
                'progress_hooks': [self.progress_hook],
                'writethumbnail': True,
                'no_color': True,
                'extractor_args': {'youtube': {'player_client': ['mweb', 'android', 'ios']}},
                'postprocessors': [
                    {'key': 'FFmpegMetadata', 'add_metadata': True},
                    {'key': 'EmbedThumbnail'},
                ],
            }

            if browser:
                ydl_opts['cookiesfrombrowser'] = (browser,)

            if self.album_override:
                ydl_opts['postprocessor_args'] = {
                    'ffmpegmetadata': ['-metadata', f'album={self.album_override}']
                }

            if self.output_format in audio_formats:
                ydl_opts.update({
                    'format': 'bestaudio/best',
                    'postprocessors': [
                        {
                            'key': 'FFmpegExtractAudio',
                            'preferredcodec': self.output_format,
                            'preferredquality': '0' if self.output_format in ['flac', 'wav'] else '320',
                        },
                        {'key': 'FFmpegMetadata', 'add_metadata': True},
                        {'key': 'EmbedThumbnail'},
                    ],
                })
            else:
                ydl_opts.update({
                    'format': 'bestvideo+bestaudio/best',
                    'merge_output_format': self.output_format,
                })

            url = entry.get('webpage_url') or entry.get('url') or f"https://www.youtube.com/watch?v={entry.get('id')}"
            self.log_signal.emit(f"\n--- [{idx}/{total_items}] Starting: {title} ---")

            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([url])
            except Exception as e:
                if self.is_cancelled:
                    self.finished_signal.emit(False, "Download cancelled by user.")
                    return
                self.log_signal.emit(f"Error downloading {title}: {e}")

            total_percent = (idx / total_items) * 100
            self.total_progress_signal.emit(total_percent)

        self.finished_signal.emit(True, "All items processed successfully!")

    def cancel(self):
        self.is_cancelled = True


class PlaylistDownloadDialog(QDialog):
    def __init__(self, entries, save_directory, output_format, parent=None, cookie_option=None, album_override=None):
        super().__init__(parent)
        self.setWindowTitle("Downloading...")
        self.resize(550, 320)

        layout = QVBoxLayout(self)

        row_total = QHBoxLayout()
        self.lbl_total = QLabel("Total")
        self.lbl_total.setFixedWidth(80)
        self.progress_total = QProgressBar()
        self.progress_total.setRange(0, 100)
        self.progress_total.setFormat("%p%")
        row_total.addWidget(self.lbl_total)
        row_total.addWidget(self.progress_total)

        row_item = QHBoxLayout()
        self.lbl_video = QLabel("Video 0/0")
        self.lbl_video.setFixedWidth(80)
        self.progress_item = QProgressBar()
        self.progress_item.setRange(0, 100)
        self.progress_item.setFormat("%p%")

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.cancel_download)

        row_item.addWidget(self.lbl_video)
        row_item.addWidget(self.progress_item)
        row_item.addWidget(self.btn_cancel)

        layout.addLayout(row_total)
        layout.addLayout(row_item)

        self.txt_logs = QTextEdit()
        self.txt_logs.setReadOnly(True)
        layout.addWidget(self.txt_logs)

        self.worker = PlaylistDownloadWorker(
            entries, save_directory, output_format,
            cookie_option=cookie_option, album_override=album_override
        )
        self.worker.total_progress_signal.connect(self.progress_total.setValue)
        self.worker.item_progress_signal.connect(self.progress_item.setValue)
        self.worker.item_status_signal.connect(self.update_video_status)
        self.worker.log_signal.connect(self.txt_logs.append)
        self.worker.finished_signal.connect(self.download_finished)
        self.worker.start()

    def update_video_status(self, current, total):
        self.lbl_video.setText(f"Video {current}/{total}")

    def cancel_download(self):
        self.txt_logs.append("\nCancelling download process...")
        self.btn_cancel.setEnabled(False)
        self.worker.cancel()

    def download_finished(self, success, message):
        self.btn_cancel.setEnabled(False)
        if success:
            self.txt_logs.append(f"\nSUCCESS: {message}")
            QMessageBox.information(self, "Finished", message)
        else:
            self.txt_logs.append(f"\nSTOPPED: {message}")
            QMessageBox.warning(self, "Download Stopped", message)


class DownloadProgressDialog(QDialog):
    def __init__(self, url, output_path, output_format, parent=None, cookie_option=None, album_override=None):
        super().__init__(parent)
        self.setWindowTitle("Downloading...")
        self.resize(550, 300)

        layout = QVBoxLayout(self)

        top_layout = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setFormat("%p%")

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.cancel_download)

        top_layout.addWidget(self.progress_bar)
        top_layout.addWidget(self.btn_cancel)
        layout.addLayout(top_layout)

        self.txt_logs = QTextEdit()
        self.txt_logs.setReadOnly(True)
        layout.addWidget(self.txt_logs)

        self.worker = DownloadWorker(
            url, output_path, output_format,
            cookie_option=cookie_option, album_override=album_override
        )
        self.worker.progress_signal.connect(self.update_progress)
        self.worker.log_signal.connect(self.append_log)
        self.worker.finished_signal.connect(self.download_finished)
        self.worker.start()

    def update_progress(self, val):
        self.progress_bar.setValue(int(val))

    def append_log(self, text):
        self.txt_logs.append(text)

    def cancel_download(self):
        self.txt_logs.append("Cancelling download...")
        self.btn_cancel.setEnabled(False)
        self.worker.cancel()

    def download_finished(self, success, message):
        self.btn_cancel.setEnabled(False)
        if success:
            self.txt_logs.append(f"\nSUCCESS: {message}")
            QMessageBox.information(self, "Finished", message)
        else:
            self.txt_logs.append(f"\nERROR: {message}")
            QMessageBox.critical(self, "Error", f"Download stopped: {message}")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("YouTube Downloader EZ")
        self.resize(850, 580)

        self.thumb_loader = None
        self.fetcher_thread = None
        self.playlist_fetcher_thread = None
        self.batch_fetcher_thread = None

        self.playlist_entries = []
        self.urllist_entries = []

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready")

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        self.tab_single = QWidget()
        self.tab_playlist = QWidget()
        self.tab_urllist = QWidget()
        self.tab_settings = QWidget()

        self.tabs.addTab(self.tab_single, "Download Video/Audio")
        self.tabs.addTab(self.tab_playlist, "Download Playlist")
        self.tabs.addTab(self.tab_urllist, "Download as an URL list")
        self.tabs.addTab(self.tab_settings, "Settings")

        self.selected_video_url = ""
        self.current_description = ""

        self.config = load_config()
        self.strings = load_language(self.config.get("language", "English"))

        self.init_single_tab()
        self.init_playlist_tab()
        self.init_urllist_tab()
        self.init_settings_tab()
        self.apply_saved_theme()
        self.apply_language(include_dynamic_placeholders=True)

    def init_single_tab(self):
        layout = QVBoxLayout(self.tab_single)

        top_bar = QHBoxLayout()
        self.txt_input = QLineEdit()
        self.txt_input.setPlaceholderText("Paste YouTube URL or Search query...")
        self.txt_input.returnPressed.connect(self.fetch_preview)

        self.btn_search = QPushButton("🔍 Search")
        self.btn_search.clicked.connect(self.fetch_preview)

        top_bar.addWidget(self.txt_input)
        top_bar.addWidget(self.btn_search)
        layout.addLayout(top_bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_container = QWidget()
        left_layout = QVBoxLayout(left_container)

        self.lbl_preview = ResizableImageLabel("video preview")
        self.lbl_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_preview.setStyleSheet("border: 1px solid #777; background: #222; color: #aaa;")
        self.lbl_preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

        self.lbl_title = QLabel("Title")
        self.lbl_title.setStyleSheet("font-weight: bold; font-size: 14px;")

        self.lbl_author = QLabel("Author")
        self.lbl_author.setStyleSheet("color: #888; font-style: italic;")

        controls_row = QHBoxLayout()
        self.btn_download = QPushButton("⬇ Download!")
        self.btn_download.setFixedWidth(110)
        self.btn_download.clicked.connect(self.trigger_download)

        self.combo_format = QComboBox()
        self.combo_format.addItems(["mp3", "m4a", "flac", "wav", "opus", "mp4", "mkv", "webm"])

        self.btn_description = QPushButton("Open Description")
        self.btn_description.clicked.connect(self.show_description)

        controls_row.addWidget(self.btn_download)
        controls_row.addWidget(self.combo_format)
        controls_row.addWidget(self.btn_description)

        left_layout.addWidget(self.lbl_preview, stretch=1)
        left_layout.addWidget(self.lbl_title, stretch=0)
        left_layout.addWidget(self.lbl_author, stretch=0)
        left_layout.addLayout(controls_row)

        self.list_videos = QListWidget()
        self.list_videos.itemClicked.connect(self.on_item_clicked)

        splitter.addWidget(left_container)
        splitter.addWidget(self.list_videos)
        splitter.setSizes([450, 400])

        layout.addWidget(splitter)

    def init_playlist_tab(self):
        layout = QVBoxLayout(self.tab_playlist)

        top_row = QHBoxLayout()
        self.txt_playlist_url = QLineEdit()
        self.txt_playlist_url.setPlaceholderText("URL")
        self.txt_playlist_url.returnPressed.connect(self.fetch_playlist)

        self.btn_fetch_playlist = QPushButton("Fetch")
        self.btn_fetch_playlist.clicked.connect(self.fetch_playlist)

        top_row.addWidget(self.txt_playlist_url)
        top_row.addWidget(self.btn_fetch_playlist)
        layout.addLayout(top_row)

        self.lbl_playlist_title = QLabel("Playlist title")
        self.lbl_playlist_title.setStyleSheet("font-weight: bold; font-size: 14px;")

        self.lbl_playlist_author = QLabel("Playlist author")
        self.lbl_playlist_author.setStyleSheet("color: #888; font-style: italic;")

        layout.addWidget(self.lbl_playlist_title)
        layout.addWidget(self.lbl_playlist_author)

        self.list_playlist_items = QListWidget()
        layout.addWidget(self.list_playlist_items)

        bottom_row = QHBoxLayout()
        self.btn_choose_folder = QPushButton("Choose folder")
        self.btn_choose_folder.clicked.connect(self.choose_playlist_folder)

        self.txt_playlist_path = QLineEdit(os.path.expanduser("~"))

        self.combo_playlist_format = QComboBox()
        self.combo_playlist_format.addItems(["mp3", "m4a", "flac", "wav", "opus", "mp4", "mkv", "webm"])

        self.btn_download_playlist = QPushButton("⬇ Download!")
        self.btn_download_playlist.clicked.connect(self.trigger_playlist_download)

        bottom_row.addWidget(self.btn_choose_folder)
        bottom_row.addWidget(self.txt_playlist_path)
        bottom_row.addWidget(self.combo_playlist_format)
        bottom_row.addWidget(self.btn_download_playlist)

        layout.addLayout(bottom_row)

    def init_urllist_tab(self):
        """Builds UI matching ui3.png layout for URL list parsing and batch fetching."""
        layout = QVBoxLayout(self.tab_urllist)

        top_headers = QHBoxLayout()

        left_header = QHBoxLayout()
        self.lbl_urllist_input_title = QLabel("URL list (seperate with new line)")
        self.btn_open_file = QPushButton("Open a file")
        self.btn_open_file.clicked.connect(self.open_url_file)

        left_header.addWidget(self.lbl_urllist_input_title)
        left_header.addWidget(self.btn_open_file)

        right_header = QHBoxLayout()
        self.lbl_video_list_title = QLabel("Video list")
        self.btn_fetch_urllist = QPushButton("Fetch")
        self.btn_fetch_urllist.clicked.connect(self.fetch_url_list)

        right_header.addWidget(self.lbl_video_list_title)
        right_header.addWidget(self.btn_fetch_urllist)

        top_headers.addLayout(left_header)
        top_headers.addLayout(right_header)
        layout.addLayout(top_headers)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.txt_url_list = QTextEdit()
        self.txt_url_list.setPlaceholderText("https://www.youtube.com/watch?v=dQw4w9WgXcQ\nhttps://www.youtube.com/watch?v=jVRuhhjXyQg")

        self.list_urllist_items = QListWidget()

        splitter.addWidget(self.txt_url_list)
        splitter.addWidget(self.list_urllist_items)
        splitter.setSizes([425, 425])
        layout.addWidget(splitter)

        bottom_row = QHBoxLayout()
        self.btn_choose_urllist_folder = QPushButton("Choose folder")
        self.btn_choose_urllist_folder.clicked.connect(self.choose_urllist_folder)

        self.txt_urllist_path = QLineEdit(os.path.expanduser("~"))

        self.combo_urllist_format = QComboBox()
        self.combo_urllist_format.addItems(["mp3", "m4a", "flac", "wav", "opus", "mp4", "mkv", "webm"])

        self.btn_download_urllist = QPushButton("⬇ Download!")
        self.btn_download_urllist.clicked.connect(self.trigger_urllist_download)

        bottom_row.addWidget(self.btn_choose_urllist_folder)
        bottom_row.addWidget(self.txt_urllist_path)
        bottom_row.addWidget(self.combo_urllist_format)
        bottom_row.addWidget(self.btn_download_urllist)

        layout.addLayout(bottom_row)

    def init_settings_tab(self):
        layout = QVBoxLayout(self.tab_settings)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.lbl_language_label = QLabel(self.strings["lbl_language"])
        self.combo_language = QComboBox()
        self.combo_language.addItems(list_available_languages())
        saved_lang = self.config.get("language", "English")
        lang_idx = self.combo_language.findText(saved_lang)
        self.combo_language.setCurrentIndex(lang_idx if lang_idx >= 0 else 0)
        self.combo_language.currentTextChanged.connect(self.on_language_changed)
        form.addRow(self.lbl_language_label, self.combo_language)

        self.lbl_cookies_label = QLabel(self.strings["lbl_cookies"])
        self.combo_cookies = QComboBox()
        self.combo_cookies.addItem("Automatic, check for every browser installed", "auto")
        self.combo_cookies.addItem("Do not use cookies", "none")
        for browser in SUPPORTED_COOKIE_BROWSERS:
            self.combo_cookies.addItem(browser.capitalize(), browser)
        saved_cookie_mode = self.config.get("cookies", "auto")
        idx = self.combo_cookies.findData(saved_cookie_mode)
        self.combo_cookies.setCurrentIndex(idx if idx >= 0 else 0)
        self.combo_cookies.currentIndexChanged.connect(self.on_cookie_mode_changed)
        form.addRow(self.lbl_cookies_label, self.combo_cookies)

        self.lbl_qt_theme_label = QLabel(self.strings["lbl_qt_theme"])
        self.combo_qt_theme = QComboBox()
        self.combo_qt_theme.addItem("System Default")
        self.combo_qt_theme.addItems(QStyleFactory.keys())
        saved_theme = resolve_theme_name(self.config.get("qt_theme", "System Default"))
        theme_idx = self.combo_qt_theme.findText(saved_theme)
        self.combo_qt_theme.setCurrentIndex(theme_idx if theme_idx >= 0 else 0)
        self.combo_qt_theme.currentTextChanged.connect(self.on_theme_changed)
        form.addRow(self.lbl_qt_theme_label, self.combo_qt_theme)

        self.lbl_album_override_label = QLabel(self.strings["lbl_album_override"])
        self.txt_album_override = QLineEdit(self.config.get("override_album", ""))
        self.txt_album_override.setPlaceholderText(self.strings["lbl_album_override_hint"])
        self.txt_album_override.editingFinished.connect(self.on_album_override_changed)
        form.addRow(self.lbl_album_override_label, self.txt_album_override)

        layout.addLayout(form)

        self.about_box = QGroupBox(self.strings["about_title"])
        about_layout = QFormLayout()

        self.lbl_version = QLabel(f'{self.strings["about_version_prefix"]} {APP_VERSION}')
        self.link_github_author = LinkLabel(self.strings["about_github_author"], GITHUB_AUTHOR_URL)
        about_layout.addRow(self.lbl_version, self.link_github_author)

        self.link_about_qt = LinkLabel(self.strings["about_qt"], "#")
        self.link_about_qt.setOpenExternalLinks(False)
        self.link_about_qt.linkActivated.connect(lambda _: QMessageBox.aboutQt(self))
        self.link_github_project = LinkLabel(self.strings["about_github_project"], GITHUB_PROJECT_URL)
        about_layout.addRow(self.link_about_qt, self.link_github_project)

        self.about_box.setLayout(about_layout)
        layout.addWidget(self.about_box)

        layout.addStretch(1)

    def persist_config(self):
        save_config({
            "language": self.combo_language.currentText(),
            "cookies": self.combo_cookies.currentData(),
            "qt_theme": self.combo_qt_theme.currentText(),
            "override_album": self.txt_album_override.text().strip(),
        })

    def on_language_changed(self, lang_name):
        self.strings = load_language(lang_name)
        # Dynamic labels (video/playlist title & author) may already be
        # showing real fetched data, so only re-translate the static chrome.
        self.apply_language(include_dynamic_placeholders=False)
        self.persist_config()

    def on_cookie_mode_changed(self, _index=None):
        self.persist_config()

    def on_theme_changed(self, theme_name):
        if theme_name and theme_name.lower() != "system default":
            QApplication.instance().setStyle(theme_name)
        self.persist_config()

    def on_album_override_changed(self):
        self.persist_config()

    def apply_saved_theme(self):
        theme_name = resolve_theme_name(self.config.get("qt_theme", "System Default"))
        if theme_name and theme_name.lower() != "system default":
            QApplication.instance().setStyle(theme_name)

    def apply_language(self, include_dynamic_placeholders=True):
        s = self.strings

        self.tabs.setTabText(0, s["tab_single"])
        self.tabs.setTabText(1, s["tab_playlist"])
        self.tabs.setTabText(2, s["tab_urllist"])
        self.tabs.setTabText(3, s["tab_settings"])

        self.txt_input.setPlaceholderText(s["input_placeholder"])
        self.btn_search.setText(s["btn_search"])
        self.btn_download.setText(s["btn_download"])
        self.btn_description.setText(s["btn_description"])

        self.btn_fetch_playlist.setText(s["btn_fetch"])
        self.btn_choose_folder.setText(s["btn_choose_folder"])
        self.btn_download_playlist.setText(s["btn_download"])

        self.lbl_urllist_input_title.setText(s["lbl_urllist_input_title"])
        self.btn_open_file.setText(s["btn_open_file"])
        self.lbl_video_list_title.setText(s["lbl_video_list_title"])
        self.btn_fetch_urllist.setText(s["btn_fetch"])
        self.btn_choose_urllist_folder.setText(s["btn_choose_folder"])
        self.btn_download_urllist.setText(s["btn_download"])

        self.lbl_language_label.setText(s["lbl_language"])
        self.lbl_cookies_label.setText(s["lbl_cookies"])
        self.lbl_qt_theme_label.setText(s["lbl_qt_theme"])
        self.lbl_album_override_label.setText(s["lbl_album_override"])
        self.txt_album_override.setPlaceholderText(s["lbl_album_override_hint"])

        self.about_box.setTitle(s["about_title"])
        self.lbl_version.setText(f'{s["about_version_prefix"]} {APP_VERSION}')
        self.link_about_qt.set_text(s["about_qt"])
        self.link_github_author.set_text(s["about_github_author"])
        self.link_github_project.set_text(s["about_github_project"])

        if include_dynamic_placeholders:
            self.lbl_title.setText(s["lbl_title"])
            self.lbl_author.setText(s["lbl_author"])
            self.lbl_playlist_title.setText(s["lbl_playlist_title"])
            self.lbl_playlist_author.setText(s["lbl_playlist_author"])

    def get_cookie_option(self):
        return self.combo_cookies.currentData()

    def get_album_override(self):
        return self.txt_album_override.text().strip() or None

    def open_url_file(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Open Text File with URLs", "", "Text Files (*.txt);;All Files (*)")
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    self.txt_url_list.setPlainText(f.read())
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to open file:\n{e}")

    def choose_urllist_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Output Directory", self.txt_urllist_path.text())
        if folder:
            self.txt_urllist_path.setText(folder)

    def fetch_url_list(self):
        raw_text = self.txt_url_list.toPlainText().strip()
        if not raw_text:
            return

        urls = [line.strip() for line in raw_text.splitlines() if line.strip()]
        if not urls:
            return

        self.list_urllist_items.clear()
        self.urllist_entries.clear()
        self.status_bar.showMessage("Fetching metadata for URL list...")

        if self.batch_fetcher_thread and self.batch_fetcher_thread.isRunning():
            self.batch_fetcher_thread.terminate()
            self.batch_fetcher_thread.wait()

        self.batch_fetcher_thread = BatchMetadataFetcher(urls)
        self.batch_fetcher_thread.item_fetched_signal.connect(self.on_urllist_item_fetched)
        self.batch_fetcher_thread.finished_signal.connect(self.on_urllist_fetch_finished)
        self.batch_fetcher_thread.start()

    def on_urllist_item_fetched(self, info):
        self.urllist_entries.append(info)
        title = info.get('title', 'Unknown Title')
        uploader = info.get('uploader', 'Unknown Author')
        item = QListWidgetItem(f"{title}\n{uploader}")
        self.list_urllist_items.addItem(item)

    def on_urllist_fetch_finished(self):
        self.status_bar.showMessage("Batch metadata fetching completed.", 4000)

    def trigger_urllist_download(self):
        if not self.urllist_entries:
            QMessageBox.warning(self, "No Items", "Please fetch valid metadata for the URL list before downloading.")
            return

        folder = self.txt_urllist_path.text().strip()
        if not os.path.exists(folder):
            QMessageBox.warning(self, "Invalid Directory", "The specified output directory does not exist.")
            return

        fmt = self.combo_urllist_format.currentText()
        dlg = PlaylistDownloadDialog(
            self.urllist_entries, folder, fmt, self,
            cookie_option=self.get_cookie_option(), album_override=self.get_album_override()
        )
        dlg.exec()

    def choose_playlist_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Output Directory", self.txt_playlist_path.text())
        if folder:
            self.txt_playlist_path.setText(folder)

    def fetch_playlist(self):
        url = self.txt_playlist_url.text().strip()
        if not url:
            return

        self.list_playlist_items.clear()
        self.playlist_entries.clear()
        self.lbl_playlist_title.setText("Loading playlist details...")
        self.lbl_playlist_author.setText("")
        self.status_bar.showMessage("Fetching playlist metadata...")

        if self.playlist_fetcher_thread and self.playlist_fetcher_thread.isRunning():
            self.playlist_fetcher_thread.terminate()
            self.playlist_fetcher_thread.wait()

        self.playlist_fetcher_thread = MetadataFetcher(url)
        self.playlist_fetcher_thread.finished_signal.connect(self.on_playlist_fetched)
        self.playlist_fetcher_thread.error_signal.connect(self.on_playlist_error)
        self.playlist_fetcher_thread.start()

    def on_playlist_fetched(self, info):
        self.status_bar.showMessage("Playlist metadata loaded successfully.", 4000)

        playlist_title = info.get('title', 'Unknown Playlist')
        playlist_author = info.get('uploader') or info.get('playlist_uploader') or 'Unknown Author'

        self.lbl_playlist_title.setText(playlist_title)
        self.lbl_playlist_author.setText(playlist_author)

        entries = info.get('entries', [])
        if not entries:
            entries = [info]

        self.playlist_entries = list(entries)

        for entry in self.playlist_entries:
            title = entry.get('title', 'Unknown Title')
            uploader = entry.get('uploader', 'Unknown Author')
            item = QListWidgetItem(f"{title}\n{uploader}")
            self.list_playlist_items.addItem(item)

    def on_playlist_error(self, err_msg):
        self.status_bar.showMessage("Error fetching playlist.", 5000)
        self.lbl_playlist_title.setText("Error loading playlist")
        self.lbl_playlist_author.setText("")
        QMessageBox.warning(self, "Error", f"Failed to fetch playlist contents:\n{err_msg}")

    def trigger_playlist_download(self):
        if not self.playlist_entries:
            QMessageBox.warning(self, "No Items", "Please fetch a valid playlist before downloading.")
            return

        folder = self.txt_playlist_path.text().strip()
        if not os.path.exists(folder):
            QMessageBox.warning(self, "Invalid Directory", "The specified output directory does not exist.")
            return

        fmt = self.combo_playlist_format.currentText()
        dlg = PlaylistDownloadDialog(
            self.playlist_entries, folder, fmt, self,
            cookie_option=self.get_cookie_option(), album_override=self.get_album_override()
        )
        dlg.exec()

    def extract_video_id(self, url):
        video_id_match = re.search(r'(?:v=|\/([0-9A-Za-z_-]{11})|youtu\.be\/)([0-9A-Za-z_-]{11})', url)
        if video_id_match:
            return video_id_match.group(1) or video_id_match.group(2)
        return None

    def load_thumbnail_auto(self, url, direct_thumb_url=None):
        if self.thumb_loader and self.thumb_loader.isRunning():
            self.thumb_loader.terminate()
            self.thumb_loader.wait()

        target_url = direct_thumb_url
        fallback_url = None

        vid = self.extract_video_id(url)
        if vid:
            if not target_url:
                target_url = f"https://img.youtube.com/vi/{vid}/maxresdefault.jpg"
            fallback_url = f"https://img.youtube.com/vi/{vid}/hqdefault.jpg"

        if target_url:
            self.thumb_loader = ThumbnailLoader(target_url, fallback_url)
            self.thumb_loader.loaded_signal.connect(self.lbl_preview.set_custom_pixmap)
            self.thumb_loader.start()

    def fetch_preview(self):
        query = self.txt_input.text().strip()
        if not query:
            return

        self.lbl_title.setText("Loading metadata...")
        self.lbl_author.setText("")
        self.list_videos.clear()

        self.status_bar.showMessage("Loading video metadata, please wait...")

        is_url = query.startswith("http://") or query.startswith("https://") or query.startswith("www.") or "youtube.com" in query or "youtu.be" in query

        if not is_url:
            search_query = f"ytsearch5:{query}"
        else:
            if not (query.startswith("http://") or query.startswith("https://")):
                query = "https://" + query
            search_query = query

        if self.fetcher_thread and self.fetcher_thread.isRunning():
            self.fetcher_thread.terminate()
            self.fetcher_thread.wait()

        self.fetcher_thread = MetadataFetcher(search_query)
        self.fetcher_thread.finished_signal.connect(self.on_metadata_fetched)
        self.fetcher_thread.error_signal.connect(self.on_metadata_error)
        self.fetcher_thread.start()

    def on_metadata_fetched(self, info):
        self.status_bar.showMessage("Metadata loaded successfully.", 4000)

        if 'entries' in info:
            entries = list(info['entries'])
            if not entries:
                QMessageBox.warning(self, "No Results", "No videos found for this search.")
                return

            first_item = entries[0]
            self.lbl_title.setText(first_item.get('title', 'Unknown Title'))
            self.lbl_author.setText(first_item.get('uploader', 'Unknown Author'))
            self.current_description = first_item.get('description', 'No description available.')

            first_url = first_item.get('url') or f"https://www.youtube.com/watch?v={first_item.get('id')}"
            first_thumb = first_item.get('thumbnail')
            self.selected_video_url = first_url

            self.load_thumbnail_auto(first_url, first_thumb)

            for entry in entries:
                title = entry.get('title', 'Unknown Title')
                uploader = entry.get('uploader', 'Unknown Author')
                url = entry.get('url') or f"https://www.youtube.com/watch?v={entry.get('id')}"
                thumb = entry.get('thumbnail')

                item = QListWidgetItem(f"{title}\n{uploader}")
                item.setData(Qt.ItemDataRole.UserRole, url)
                item.setData(Qt.ItemDataRole.UserRole + 1, thumb)
                self.list_videos.addItem(item)
        else:
            self.lbl_title.setText(info.get('title', 'Unknown Title'))
            self.lbl_author.setText(info.get('uploader', 'Unknown Author'))
            self.current_description = info.get('description', 'No description available.')
            self.selected_video_url = self.txt_input.text().strip()
            thumb = info.get('thumbnail')

            self.load_thumbnail_auto(self.selected_video_url, thumb)

    def on_metadata_error(self, err_msg):
        self.status_bar.showMessage("Error fetching metadata.", 5000)
        self.lbl_title.setText("Error loading video")
        QMessageBox.warning(self, "Error", f"Failed to fetch video details:\n{err_msg}")

    def on_item_clicked(self, item):
        url = item.data(Qt.ItemDataRole.UserRole)
        thumb = item.data(Qt.ItemDataRole.UserRole + 1)
        if url:
            self.selected_video_url = url
            lines = item.text().split("\n")
            self.lbl_title.setText(lines[0])
            if len(lines) > 1:
                self.lbl_author.setText(lines[1])

            self.load_thumbnail_auto(url, thumb)

    def trigger_download(self):
        url = self.selected_video_url or self.txt_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Input Required", "Please enter a valid URL or select a video.")
            return

        fmt = self.combo_format.currentText()

        raw_title = self.lbl_title.text().replace(" ", "_")
        raw_title = re.sub(r'[^\w\-_\.]', '', raw_title) or "media"
        default_name = f"{raw_title}.{fmt}"

        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Select Save File Location",
            os.path.join(os.path.expanduser("~"), default_name),
            f"Media File (*.{fmt})"
        )

        if save_path:
            path_dir, path_file = os.path.split(save_path)
            clean_file = path_file.replace(" ", "_")
            final_save_path = os.path.join(path_dir, clean_file)

            dlg = DownloadProgressDialog(
                url, final_save_path, fmt, self,
                cookie_option=self.get_cookie_option(), album_override=self.get_album_override()
            )
            dlg.exec()

    def show_description(self):
        if self.current_description:
            dlg = QDialog(self)
            dlg.setWindowTitle("Video Description")
            dlg.resize(400, 300)
            v = QVBoxLayout(dlg)
            t = QTextEdit()
            t.setPlainText(self.current_description)
            t.setReadOnly(True)
            v.addWidget(t)
            dlg.exec()
        else:
            QMessageBox.information(self, "Description", "No video loaded or description unavailable.")


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    win = MainWindow()
    win.show()
    sys.exit(app.exec())
