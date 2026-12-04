#!/usr/bin/env python3
"""
Novaload - Modern YouTube Downloader
Auto-installs dependencies and checks for app updates at startup.
CustomTkinter edition.

2.1.0
  * Real music metadata from YouTube / YouTube Music (title, artists, album,
    album artist, track number, year, genre) written as proper tags.
  * Square cover art embedded in every file (MP3, Opus, M4A, MP4) plus a
    cover.jpg in each album folder, so Jellyfin picks it up.
  * Whole albums and playlists: paste an album/playlist link and go.
  * Optional Jellyfin folder layout:  Music/Album Artist/Album/01 - Title.opus
  * "Fetch" button fills Title/Artist/Album from YouTube before downloading.
  * Download button turns into Cancel while a job is running.
  * Installs Deno (JavaScript runtime that yt-dlp now needs for YouTube).
"""

import os
import sys
import subprocess

# ------------------------------------------------------------
# PyInstaller --windowed compatibility
# ------------------------------------------------------------
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _safe_input(prompt=""):
    try:
        return input(prompt)
    except Exception:
        return ""


# ---- Bootstrap customtkinter ----
try:
    import customtkinter as ctk
except ImportError:
    print("CustomTkinter not found — installing (this may take ~30 seconds)...")
    try:
        sys.stdout.flush()
    except Exception:
        pass
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install",
                               "--upgrade", "customtkinter", "mutagen"])
    except Exception as e:
        print(f"Failed to install customtkinter: {e}")
        print("Please run manually: pip install customtkinter mutagen")
        _safe_input("Press Enter to exit...")
        sys.exit(1)
    import customtkinter as ctk

import json
import queue
import threading
import collections
import base64
import urllib.parse
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, Toplevel
from tkinter import font as tkfont
from tkinter import Misc as _TkMisc
from mutagen.id3 import (ID3, ID3NoHeaderError, APIC, TIT2, TPE1, TPE2,
                         TALB, TRCK, TDRC, TCON)
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis
from mutagen.flac import FLAC, Picture
import re
from pathlib import Path
import configparser
import tempfile
import shutil
import time
import zipfile
import urllib.request
import urllib.error
import webbrowser
import ssl
import traceback


# ============================================================
# Thread-safe tkinter.after() shim
# ============================================================
_UI_QUEUE = queue.Queue()
_MAIN_THREAD = threading.main_thread()
_ORIG_AFTER = _TkMisc.after


def _threadsafe_after(self, ms, func=None, *args):
    if threading.current_thread() is _MAIN_THREAD:
        return _ORIG_AFTER(self, ms, func, *args)
    if func is not None:
        _UI_QUEUE.put((self, ms, func, args))
    return None


_TkMisc.after = _threadsafe_after


# ============================================================
# App mutex: lets the installer/uninstaller see that Novaload is running
# (must match AppMutex in Novaload.iss)
# ============================================================
_APP_MUTEX = None
if sys.platform == "win32":
    try:
        import ctypes as _ctypes
        _APP_MUTEX = _ctypes.windll.kernel32.CreateMutexW(None, False, "NovaloadAppMutex")
    except Exception:
        _APP_MUTEX = None


def _log_traceback():
    """Write the current exception to %APPDATA%\\Novaload\\error.log."""
    try:
        log_dir = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"),
                               "Novaload")
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, "error.log")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("\n--- Crash ---\n")
            traceback.print_exc(file=f)
    except Exception:
        pass


# ============================================================
# Rounded progress bar
# ============================================================
class RoundedProgressBar(ctk.CTkProgressBar):
    def __setitem__(self, key, value):
        if key == "value":
            self.set(max(0.0, min(1.0, value / 100.0)))
        elif key == "maximum":
            pass
        else:
            raise KeyError(key)

    def __getitem__(self, key):
        if key == "value":
            return self.get() * 100
        if key == "maximum":
            return 100
        raise KeyError(key)

    def config(self, **kwargs):
        if "value" in kwargs:
            self.set(max(0.0, min(1.0, kwargs.pop("value") / 100.0)))
        if kwargs:
            super().configure(**kwargs)

    configure = config


# ============================================================
# CONFIGURATION
# ============================================================
APP_VERSION = "2.1.0"

GITHUB_REPO = "TheFremaso/Novaload"
VERSION_CHECK_URL = f"https://raw.githubusercontent.com/{GITHUB_REPO}/main/version.json"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"

YTDLP_URL      = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
FFMPEG_ZIP_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
# yt-dlp needs a real JavaScript runtime for YouTube since late 2025.
DENO_ZIP_URL   = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"


# ============================================================
# COLOR PALETTE  (deep teal dark theme, red for the main action)
# ============================================================
BG            = "#0B1211"   # window
CARD          = "#121D1C"   # section cards
CARD_HOVER    = "#1B2B29"   # secondary buttons / hover
INPUT         = "#0E1817"   # text fields
BORDER        = "#243634"   # subtle outlines
FG            = "#EAF2F1"   # main text
FG_DIM        = "#9AB0AD"   # secondary text
FG_MUTED      = "#62807C"   # labels, hints
ACCENT        = "#2F7F77"   # teal
ACCENT_HOVER  = "#256760"
ACCENT_BRIGHT = "#3FB5A8"   # progress bar
DANGER        = "#8C2A2E"
DANGER_HOVER  = "#6E2124"
PRIMARY       = "#E5484D"   # Download button
PRIMARY_HOVER = "#C93C41"
DISABLED_BG   = "#0F1716"
TABLE_BG      = "#0E1817"

FONT           = ("Segoe UI", 14)
FONT_SMALL     = ("Segoe UI", 12)
FONT_LABEL     = ("Segoe UI", 11, "bold")
FONT_HEAD      = ("Segoe UI", 15, "bold")
FONT_TITLE     = ("Segoe UI", 24, "bold")
FONT_BTN       = ("Segoe UI", 15, "bold")
FONT_BTN_SMALL = ("Segoe UI", 13, "bold")

# ============================================================
# WINDOW SIZE
# ============================================================
# Preferred width at 100% scaling. Height is always worked out from the
# content (see size_main_window), so it can't cut anything off.
WINDOW_WIDTH  = 900

DROPDOWN_BTN_WIDTH = 150

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("green")
ctk.set_widget_scaling(1.0)
ctk.set_window_scaling(1.0)


# ============================================================
# Global patch: consistent outline settings on every CTkButton.
# ============================================================
_orig_ctk_button_init = ctk.CTkButton.__init__


def _patched_ctk_button_init(self, *args, **kwargs):
    kwargs.setdefault("border_width", 0)
    kwargs.setdefault("border_color", BORDER)
    _orig_ctk_button_init(self, *args, **kwargs)


ctk.CTkButton.__init__ = _patched_ctk_button_init


# ============================================================
# Custom rounded option menu
# ============================================================
class RoundedOptionMenu(ctk.CTkFrame):
    ITEM_HEIGHT = 32

    def __init__(self, master, values, variable, width=140, height=34,
                 fg_color=CARD, hover_color=CARD_HOVER,
                 text_color=FG, font=None, **kwargs):
        super().__init__(master, fg_color="transparent", width=width, height=height)
        self.pack_propagate(False)
        self.grid_propagate(False)

        self._values = list(values)
        self._variable = variable
        self._width = width
        self._height = height
        self._font = font or FONT
        self._fg_color = fg_color
        self._hover_color = hover_color
        self._text_color = text_color
        self._popup = None
        self._opened_at = 0.0
        self._disabled = False
        self._bind_ids = {}

        self._btn = ctk.CTkButton(
            self, textvariable=variable, anchor="w",
            fg_color=fg_color, hover_color=hover_color,
            text_color=text_color, corner_radius=8,
            border_width=1, border_color=BORDER,
            bg_color="transparent",
            font=self._font,
            command=self._toggle,
        )
        self._btn.pack(fill="both", expand=True)

        self._arrow_label = ctk.CTkLabel(
            self._btn,
            text="▼",
            text_color=text_color,
            fg_color=fg_color,
            bg_color=fg_color,
            corner_radius=0,
            font=(self._font[0], self._font[1] - 4),
            cursor="hand2",
        )
        self._arrow_label.place(relx=1.0, rely=0.5, x=-12, anchor="e")
        self._arrow_label.bind("<Enter>", self._arrow_enter)
        self._arrow_label.bind("<Leave>", self._arrow_leave)
        self._arrow_label.bind("<Button-1>", lambda e: self._toggle())

    def _arrow_enter(self, _e=None):
        if self._disabled:
            return
        try:
            self._btn.configure(fg_color=self._hover_color)
            self._arrow_label.configure(fg_color=self._hover_color,
                                        bg_color=self._hover_color)
        except Exception:
            pass

    def _arrow_leave(self, _e=None):
        if self._disabled:
            return
        try:
            self._btn.configure(fg_color=self._fg_color)
            self._arrow_label.configure(fg_color=self._fg_color,
                                        bg_color=self._fg_color)
        except Exception:
            pass

    def _toggle(self):
        if self._disabled:
            return
        if self._popup is not None:
            self._close()
        else:
            self._open()

    def _open(self):
        self._close()

        popup = ctk.CTkToplevel(self)
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        popup.configure(fg_color=BORDER)

        inner = ctk.CTkFrame(popup, fg_color=CARD, corner_radius=0)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        for val in self._values:
            ctk.CTkButton(
                inner, text=val, anchor="w",
                fg_color="transparent", hover_color=ACCENT,
                text_color=FG, font=self._font,
                height=self.ITEM_HEIGHT,
                corner_radius=0,
                border_width=0,
                command=lambda v=val: self._select(v),
            ).pack(fill="x", padx=2, pady=0)

        popup.update_idletasks()
        w = self._width
        h = len(self._values) * self.ITEM_HEIGHT + 4
        x = self._btn.winfo_rootx()
        y = self._btn.winfo_rooty() + self._btn.winfo_height() + 2
        popup.geometry(f"{w}x{h}")
        popup.tk.call("wm", "geometry", popup._w, f"+{x}+{y}")
        popup.lift()

        self._popup = popup
        self._opened_at = time.time()

        popup.bind("<Escape>", lambda e: self._close())
        popup.bind("<Tab>",    lambda e: self._close())

        self._bind_ids["click"] = root.bind(
            "<Button-1>", self._global_click, add="+")
        self._bind_ids["escape"] = root.bind(
            "<Escape>", self._global_escape, add="+")
        self._bind_ids["tab"] = root.bind(
            "<Tab>", self._global_escape, add="+")
        self._bind_ids["focusout"] = root.bind(
            "<FocusOut>", self._on_root_focus_out, add="+")

    def _global_click(self, event):
        if self._popup is None:
            return
        try:
            x, y = event.x_root, event.y_root
            px, py = self._popup.winfo_rootx(), self._popup.winfo_rooty()
            pw, ph = self._popup.winfo_width(), self._popup.winfo_height()
            if px <= x <= px + pw and py <= y <= py + ph:
                return
        except Exception:
            pass
        self._close()

    def _global_escape(self, _e=None):
        if self._popup is not None:
            self._close()

    def _on_root_focus_out(self, _e=None):
        if self._popup is None:
            return
        self.after(150, self._check_app_focus)

    def _check_app_focus(self):
        if self._popup is None:
            return
        if time.time() - self._opened_at < 0.4:
            return
        try:
            focused = root.focus_get()
        except Exception:
            focused = None
        if focused is None:
            self._close()

    def _select(self, value):
        try:
            self._variable.set(value)
        except Exception:
            pass
        self._close()

    def _close(self):
        if self._popup is not None:
            try:
                self._popup.destroy()
            except Exception:
                pass
            self._popup = None

        for key, bid in list(self._bind_ids.items()):
            try:
                if key == "click":
                    root.unbind("<Button-1>", bid)
                elif key == "escape":
                    root.unbind("<Escape>", bid)
                elif key == "tab":
                    root.unbind("<Tab>", bid)
                elif key == "focusout":
                    root.unbind("<FocusOut>", bid)
            except Exception:
                pass
        self._bind_ids.clear()

    def get(self):
        return self._variable.get()

    def set(self, value):
        self._variable.set(value)

    def configure(self, **kwargs):
        state = kwargs.pop("state", None)
        if state == "disabled":
            self._disabled = True
            self._btn.configure(state="disabled",
                                fg_color=DISABLED_BG,
                                hover_color=DISABLED_BG,
                                text_color=FG_DIM,
                                border_color=BORDER)
            try:
                self._arrow_label.configure(fg_color=DISABLED_BG,
                                            bg_color=DISABLED_BG,
                                            text_color=FG_DIM)
            except Exception:
                pass
        elif state == "normal":
            self._disabled = False
            self._btn.configure(state="normal",
                                fg_color=self._fg_color,
                                hover_color=self._hover_color,
                                text_color=self._text_color,
                                border_color=BORDER)
            try:
                self._arrow_label.configure(fg_color=self._fg_color,
                                            bg_color=self._fg_color,
                                            text_color=self._text_color)
            except Exception:
                pass
        fg = kwargs.pop("fg_color", None)
        if fg is not None:
            self._btn.configure(fg_color=fg)
            try:
                self._arrow_label.configure(fg_color=fg, bg_color=fg)
            except Exception:
                pass
        tc = kwargs.pop("text_color", None)
        if tc is not None:
            self._btn.configure(text_color=tc)
            try:
                self._arrow_label.configure(text_color=tc)
            except Exception:
                pass
        bhc = kwargs.pop("button_hover_color", None)
        if bhc is not None:
            self._btn.configure(hover_color=bhc)

    config = configure


# ============================================================
# DPI
# ============================================================
try:
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
except Exception:
    pass


def set_global_font_preferred(preferred=("Segoe UI", 10)):
    for name in (
        "TkDefaultFont", "TkTextFont", "TkFixedFont", "TkMenuFont",
        "TkHeadingFont", "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont"
    ):
        try:
            f = tkfont.nametofont(name)
            f.configure(family=preferred[0], size=preferred[1])
        except Exception:
            pass


# ============================================================
# WINDOW SIZING HELPERS
# Windows display scaling (125%, 150%...) makes every widget bigger in real
# pixels, so windows are sized from what their content actually needs and
# from the screen they open on, never from fixed numbers.
# ============================================================
def window_scale(win):
    """CustomTkinter's DPI factor for this window (1.0 = 100%, 1.5 = 150%)."""
    try:
        return float(win._get_window_scaling())
    except Exception:
        try:
            return float(ctk.ScalingTracker.get_window_scaling(win))
        except Exception:
            return 1.0


def work_area(point=None, win=None):
    """(left, top, width, height) of the usable screen area (taskbar excluded)
    on the monitor containing `point` (or the mouse pointer)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                            ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

            user32 = ctypes.windll.user32
            user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
            user32.MonitorFromPoint.restype = wintypes.HANDLE
            user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
            pt = wintypes.POINT()
            if point is None:
                user32.GetCursorPos(ctypes.byref(pt))
            else:
                pt.x, pt.y = int(point[0]), int(point[1])
            monitor = user32.MonitorFromPoint(pt, 2)  # nearest monitor
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                r = info.rcWork
                return r.left, r.top, r.right - r.left, r.bottom - r.top
        except Exception:
            pass
    if win is not None:
        return 0, 0, win.winfo_screenwidth(), win.winfo_screenheight() - 60
    return 0, 0, 1280, 720


def point_on_any_screen(x, y):
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        user32.MonitorFromPoint.restype = wintypes.HANDLE
        return bool(user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 0))
    except Exception:
        return True


def set_window_rect(win, w, h, x=None, y=None):
    """Size in real pixels. Size goes through CustomTkinter (so it keeps
    rescaling correctly if the window moves to another monitor); position is
    set directly because CTk's parser can't handle negative coordinates
    (monitors to the left of the main one)."""
    s = window_scale(win)
    win.geometry(f"{max(1, round(w / s))}x{max(1, round(h / s))}")
    if x is not None and y is not None:
        win.tk.call("wm", "geometry", win._w, f"+{int(x)}+{int(y)}")


def set_window_minsize(win, w, h):
    s = window_scale(win)
    win.minsize(max(1, round(w / s)), max(1, round(h / s)))


def place_window(win, min_w=0, min_h=0, near=None):
    """Fit a dialog to its content and center it on `near`'s monitor."""
    win.update_idletasks()
    s = window_scale(win)
    w = max(win.winfo_reqwidth(), int(min_w * s))
    h = max(win.winfo_reqheight(), int(min_h * s))
    point = None
    try:
        if near is not None and near.winfo_viewable():
            point = (near.winfo_rootx() + near.winfo_width() // 2,
                     near.winfo_rooty() + near.winfo_height() // 2)
    except Exception:
        point = None
    ax, ay, aw, ah = work_area(point, win)
    title_bar = int(40 * s)
    w, h = min(w, aw), min(h, ah - title_bar)
    x = ax + (aw - w) // 2
    y = ay + max(0, (ah - h - title_bar) // 2)
    set_window_rect(win, w, h, x, y)
    return w, h


APPDATA_DIR = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"), "Novaload")
os.makedirs(APPDATA_DIR, exist_ok=True)

BIN_DIR = os.path.join(APPDATA_DIR, "bin")
os.makedirs(BIN_DIR, exist_ok=True)


def resource_path(relative_path):
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def get_icon_path():
    if getattr(sys, 'frozen', False):
        base_path = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    else:
        base_path = os.path.abspath(".")
    for path in [
        os.path.join(base_path, 'Novaload.ico'),
        os.path.join(base_path, 'icons', 'Novaload.ico'),
        os.path.join(os.path.dirname(sys.executable), 'Novaload.ico'),
        os.path.join(os.path.dirname(__file__), 'Novaload.ico'),
        resource_path('Novaload.ico'),
    ]:
        if os.path.exists(path):
            return path
    return None


def find_executable(name):
    candidates = []
    candidates.append(os.path.join(BIN_DIR, name))
    if hasattr(sys, '_MEIPASS'):
        candidates.append(os.path.join(sys._MEIPASS, name))
    if getattr(sys, 'frozen', False):
        candidates.append(os.path.join(os.path.dirname(sys.executable), name))
    candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), name))
    for c in candidates:
        if os.path.isfile(c):
            return c
    return shutil.which(name)


def get_ytdlp_command():
    return find_executable("yt-dlp.exe") or find_executable("yt-dlp") or "yt-dlp"


def get_ffmpeg_command():
    return find_executable("ffmpeg.exe") or find_executable("ffmpeg") or "ffmpeg"


def find_deno():
    return find_executable("deno.exe") or find_executable("deno")


def _popen_flags():
    if sys.platform == "win32":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE
        return si, subprocess.CREATE_NO_WINDOW
    return None, 0


def check_ffmpeg_available():
    try:
        si, cf = _popen_flags()
        r = subprocess.run([get_ffmpeg_command(), "-version"], capture_output=True,
                           text=True, startupinfo=si, creationflags=cf, timeout=5,
                           stdin=subprocess.DEVNULL)
        return r.returncode == 0
    except Exception:
        return False


def download_file(url, dest, progress_cb=None, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': f'Novaload/{APP_VERSION}'})
    ctx = ssl.create_default_context()
    tmp = dest + ".part"
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as response:
        total = int(response.headers.get('Content-Length', 0))
        downloaded = 0
        with open(tmp, 'wb') as f:
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if progress_cb and total:
                    progress_cb(downloaded / total * 100)
    # Only replace the old file once the download really finished
    os.replace(tmp, dest)


def _extract_from_zip(zip_path, wanted):
    """Copy files whose base name is in `wanted` out of a zip into BIN_DIR."""
    found = []
    with zipfile.ZipFile(zip_path, 'r') as z:
        for name in z.namelist():
            base = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
            if base in wanted and base not in found:
                with z.open(name) as src, open(os.path.join(BIN_DIR, base), 'wb') as dst:
                    shutil.copyfileobj(src, dst)
                found.append(base)
    return found


def install_deno(progress_cb=None):
    """Download deno.exe into BIN_DIR (Windows)."""
    zip_path = os.path.join(tempfile.gettempdir(), "novaload_deno.zip")
    try:
        download_file(DENO_ZIP_URL, zip_path, progress_cb)
        if not _extract_from_zip(zip_path, {"deno.exe"}):
            raise RuntimeError("deno.exe was not found in the download.")
    finally:
        try:
            if os.path.exists(zip_path):
                os.remove(zip_path)
        except Exception:
            pass


def ensure_dependencies(update_ui):
    ytdlp_path = find_executable("yt-dlp.exe") or find_executable("yt-dlp")
    if ytdlp_path:
        update_ui(status="yt-dlp ready", detail=ytdlp_path)
    else:
        update_ui(status="Downloading yt-dlp...", percent=0, detail="")
        dest = os.path.join(BIN_DIR, "yt-dlp.exe")
        try:
            download_file(YTDLP_URL, dest,
                          lambda p: update_ui(percent=p, detail=f"yt-dlp  {p:.1f}%"))
        except Exception as e:
            update_ui(detail=f"Failed to download yt-dlp: {e}")

    ffmpeg_path = find_executable("ffmpeg.exe") or find_executable("ffmpeg")
    if ffmpeg_path:
        update_ui(status="ffmpeg ready", detail=ffmpeg_path)
    else:
        update_ui(status="Downloading ffmpeg (this may take a minute)...", percent=0, detail="")
        zip_path = os.path.join(tempfile.gettempdir(), "novaload_ffmpeg.zip")
        try:
            download_file(FFMPEG_ZIP_URL, zip_path,
                          lambda p: update_ui(percent=p, detail=f"ffmpeg  {p:.1f}%"))
            update_ui(status="Extracting ffmpeg...", percent=100)
            _extract_from_zip(zip_path, {"ffmpeg.exe", "ffprobe.exe"})
        except Exception as e:
            update_ui(detail=f"Failed to download ffmpeg: {e}")
        finally:
            try:
                if os.path.exists(zip_path):
                    os.remove(zip_path)
            except Exception:
                pass

    # Deno: yt-dlp uses it to solve YouTube's JavaScript challenges.
    if sys.platform == "win32" and not find_deno():
        update_ui(status="Downloading Deno (JavaScript runtime for YouTube)...",
                  percent=0, detail="")
        try:
            install_deno(lambda p: update_ui(percent=p, detail=f"deno  {p:.1f}%"))
        except Exception as e:
            update_ui(detail=f"Failed to download Deno: {e}")

    update_ui(status="All dependencies ready", percent=100, detail="")
    time.sleep(0.4)


def _parse_version(v):
    try:
        return tuple(int(x) for x in str(v).strip().lstrip("v").split('.'))
    except Exception:
        return (0,)


def check_for_app_update():
    if "YOUR_USERNAME" in VERSION_CHECK_URL:
        return None  # update URL not configured yet
    try:
        req = urllib.request.Request(VERSION_CHECK_URL,
                                     headers={'User-Agent': f'Novaload/{APP_VERSION}'})
        with urllib.request.urlopen(req, timeout=6) as r:
            data = json.loads(r.read().decode('utf-8'))
        latest = data.get('version', '')
        if latest and _parse_version(latest) > _parse_version(APP_VERSION):
            return latest, data.get('url', RELEASES_URL), data.get('notes', '')
    except Exception:
        pass
    return None


def show_startup_dialog(parent):
    ytdlp_ok = bool(find_executable("yt-dlp.exe") or find_executable("yt-dlp"))
    ffmpeg_ok = check_ffmpeg_available()
    deno_ok = sys.platform != "win32" or bool(find_deno())
    if ytdlp_ok and ffmpeg_ok and deno_ok:
        return

    dialog = ctk.CTkToplevel(parent)
    dialog.title("Novaload - First-time setup")
    dialog.configure(fg_color=BG)
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.protocol("WM_DELETE_WINDOW", lambda: None)

    dialog.after(100, dialog.lift)
    dialog.after(150, dialog.focus_force)

    ctk.CTkLabel(dialog, text="Setting up Novaload",
                 text_color=FG, fg_color=BG,
                 font=("Segoe UI", 15, "bold")).pack(pady=(26, 4))
    ctk.CTkLabel(dialog, text="Downloading required dependencies...",
                 text_color=FG_DIM, fg_color=BG,
                 font=FONT).pack()

    status_var_d = tk.StringVar(value="Preparing...")
    ctk.CTkLabel(dialog, textvariable=status_var_d, text_color=FG,
                 fg_color=BG, font=("Segoe UI", 11)).pack(pady=(22, 10))

    progress = ctk.CTkProgressBar(
        dialog, width=440, height=16, corner_radius=8,
        fg_color=CARD, progress_color=ACCENT,
        border_width=2, border_color=BORDER,
    )
    progress.set(0)
    progress.pack(pady=4)

    detail_var = tk.StringVar(value="")
    ctk.CTkLabel(dialog, textvariable=detail_var, text_color=FG_DIM,
                 fg_color=BG, font=FONT_SMALL).pack(pady=(6, 0))

    def update_ui(status=None, percent=None, detail=None):
        def _do():
            if status is not None:
                status_var_d.set(status)
            if percent is not None:
                progress.set(max(0.0, min(1.0, percent / 100.0)))
            if detail is not None:
                detail_var.set(detail)
        parent.after(0, _do)

    def worker():
        try:
            ensure_dependencies(update_ui)
        except Exception as e:
            parent.after(0, lambda: messagebox.showerror("Setup Error", str(e), parent=dialog))
        finally:
            parent.after(0, dialog.destroy)

    ctk.CTkFrame(dialog, fg_color="transparent", height=24).pack()
    place_window(dialog, min_w=520, near=parent)
    threading.Thread(target=worker, daemon=True).start()
    dialog.grab_set()
    parent.wait_window(dialog)


def show_update_dialog(parent, latest, url, notes):
    dialog = ctk.CTkToplevel(parent)
    dialog.title("Update available")
    dialog.configure(fg_color=BG)
    dialog.resizable(False, False)
    dialog.transient(parent)

    dialog.after(100, dialog.lift)
    dialog.after(150, dialog.focus_force)

    ctk.CTkLabel(dialog, text="Update available",
                 text_color=FG, fg_color=BG,
                 font=("Segoe UI", 15, "bold")).pack(pady=(22, 4))
    ctk.CTkLabel(dialog, text=f"Novaload {latest}  (you have {APP_VERSION})",
                 text_color=FG_DIM, fg_color=BG, font=FONT).pack()

    if notes:
        text = ctk.CTkTextbox(dialog, height=120, fg_color=CARD,
                              text_color=FG, corner_radius=8, font=FONT_SMALL,
                              border_width=0)
        text.insert("1.0", notes)
        text.configure(state="disabled")
        text.pack(fill="x", padx=20, pady=14)

    def open_link():
        try:
            webbrowser.open(url or RELEASES_URL)
        except Exception:
            pass
        dialog.destroy()

    btn_frame = ctk.CTkFrame(dialog, fg_color=BG)
    btn_frame.pack(pady=(10, 18))

    ctk.CTkButton(btn_frame, text="Download update", width=140, height=36,
                  fg_color=ACCENT, hover_color=ACCENT_HOVER,
                  text_color=FG, corner_radius=8, font=FONT,
                  command=open_link).pack(side=tk.LEFT, padx=6)
    ctk.CTkButton(btn_frame, text="Later", width=100, height=36,
                  fg_color=CARD, hover_color=CARD_HOVER,
                  text_color=FG, corner_radius=8, font=FONT,
                  command=dialog.destroy).pack(side=tk.LEFT, padx=6)

    place_window(dialog, min_w=470, near=parent)
    dialog.grab_set()


# ============================================================
# SETTINGS  (interpolation=None so paths containing % don't crash)
# ============================================================
def get_config_path():
    return os.path.join(APPDATA_DIR, "settings.ini")


def _read_settings():
    config = configparser.ConfigParser(interpolation=None)
    path = get_config_path()
    if os.path.exists(path):
        try:
            config.read(path, encoding="utf-8")
        except (UnicodeDecodeError, configparser.Error):
            try:
                config.read(path)  # older files were written in the system codepage
            except Exception:
                pass
    if "Settings" not in config:
        config["Settings"] = {}
    return config


def load_setting(key, default=""):
    return _read_settings()["Settings"].get(key, default)


def save_setting(key, value):
    config = _read_settings()
    config["Settings"][key] = str(value)
    try:
        with open(get_config_path(), "w", encoding="utf-8") as f:
            config.write(f)
    except Exception:
        pass


def load_last_folder():
    return load_setting("last_folder", str(Path.home() / "Downloads"))


def save_last_folder(folder_path):
    save_setting("last_folder", folder_path)


def choose_folder():
    folder = filedialog.askdirectory()
    if folder:
        path_var.set(folder)
        save_last_folder(folder)


# ============================================================
# METADATA CORE  (no GUI code in this block)
# ============================================================
# Bracketed junk in video titles: "(Official Video)", "[Lyrics]", "(HD)" ...
_JUNK_RE = re.compile(
    r"\s*[\(\[\{【]"
    r"[^\)\]\}】]*?\b(?:official|video|audio|lyrics?|visuali[sz]er|hd|hq|4k|mv|m/v)\b"
    r"[^\)\]\}】]*[\)\]\}】]",
    re.IGNORECASE)
_TRAIL_JUNK_RE = re.compile(r"\s+[-|]\s+(?:official\b.*|lyrics?\b.*)$", re.IGNORECASE)
_ARTIST_SEP_RE = re.compile(r"\s+[-–—]\s+")
_TOPIC_RE = re.compile(r"\s*-\s*Topic\s*$", re.IGNORECASE)
_PCT_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)%")
_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL",
                 *(f"COM{i}" for i in range(1, 10)),
                 *(f"LPT{i}" for i in range(1, 10))}


def clean_title(text):
    """Remove '(Official Video)'-style junk from a YouTube title."""
    t = _JUNK_RE.sub("", text or "")
    t = _TRAIL_JUNK_RE.sub("", t)
    return re.sub(r"\s{2,}", " ", t).strip(" -–—|")


def clean_channel(name):
    """'Daft Punk - Topic' -> 'Daft Punk', 'AdeleVEVO' -> 'Adele'."""
    name = _TOPIC_RE.sub("", (name or "").strip())
    if len(name) > 4 and name.upper().endswith("VEVO"):
        name = name[:-4]
    return name.strip()


def split_artists(text):
    """User-typed artists: 'A; B' -> ['A', 'B'] (';' because names can contain ',')."""
    return [a.strip() for a in (text or "").split(";") if a.strip()]


def _year_from_info(info):
    if info.get("release_year"):
        return str(info["release_year"])
    for key in ("release_date", "upload_date"):
        v = str(info.get(key) or "")
        if len(v) >= 4 and v[:4].isdigit():
            return v[:4]
    return ""


def extract_music_meta(info):
    """Best-effort music metadata from a yt-dlp info dict.

    YouTube Music / 'Topic' uploads come with real fields (track, artists,
    album, release_year). Normal music videos only have a title like
    'Artist - Song (Official Video)', so we parse that instead.
    """
    info = info or {}
    raw_title = info.get("title") or ""
    artists = [a for a in (info.get("artists") or []) if a]
    if not artists and info.get("artist"):
        artists = [info["artist"]]
    from_music = bool(artists)

    title = (info.get("track") or "").strip()
    if not title:
        cleaned = clean_title(raw_title)
        parts = _ARTIST_SEP_RE.split(cleaned, maxsplit=1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            if not artists:
                artists = [parts[0].strip()]
            title = parts[1].strip()
        else:
            title = cleaned
    if not artists:
        channel = clean_channel(info.get("channel") or info.get("uploader") or "")
        if channel:
            artists = [channel]

    album_artists = [a for a in (info.get("album_artists") or []) if a]
    if not album_artists and info.get("album_artist"):
        album_artists = [info["album_artist"]]
    album_artist = album_artists[0] if album_artists else (artists[0] if artists else "")

    genres = info.get("genres") or ([info["genre"]] if info.get("genre") else [])

    return {
        "title": title or raw_title or "Unknown",
        "artists": artists,
        "album_artist": album_artist,
        "album": (info.get("album") or "").strip(),
        "year": _year_from_info(info),
        "track": info.get("track_number") or None,
        "track_total": None,
        "genre": genres[0] if genres else "",
        "from_music": from_music,
        # True when the album artist came from real YouTube Music data
        # rather than being guessed from the channel name
        "aa_real": bool(album_artists) or from_music,
    }


def build_tags(info, overrides=None, album_ctx=None, index=None):
    """Combine YouTube metadata with what the user typed (user always wins).

    album_ctx is a dict shared by all tracks of one album download, so every
    track ends up with the same album name, album artist and year.
    """
    m = extract_music_meta(info)
    o = {k: str(v).strip() for k, v in (overrides or {}).items()
         if v is not None and str(v).strip()}
    user_artists = split_artists(o.get("artist", ""))

    if o.get("title"):
        m["title"] = o["title"]

    if album_ctx is None:
        if user_artists:
            m["artists"] = user_artists
            m["album_artist"] = user_artists[0]
        if o.get("album"):
            m["album"] = o["album"]
    else:
        # Album mode: the Artist field means "album artist". Tracks keep
        # YouTube Music's own per-track artists (features etc.) if it has them.
        if user_artists and not m["from_music"]:
            m["artists"] = user_artists
        m["album"] = (album_ctx.get("album") or m["album"]
                      or album_ctx.get("fallback_album") or m["title"])
        m["album_artist"] = (album_ctx.get("album_artist")
                             or (m["album_artist"] if m["aa_real"] else "")
                             or album_ctx.get("fallback_artist")
                             or m["album_artist"]
                             or (m["artists"][0] if m["artists"] else ""))
        m["year"] = album_ctx.get("year") or m["year"]
        if index:
            m["track"] = index
        m["track_total"] = album_ctx.get("total")

    if not m["artists"] and m["album_artist"]:
        m["artists"] = [m["album_artist"]]
    return m


def safe_name(text, fallback="Unknown", maxlen=120):
    """Make a string safe as a Windows file/folder name (keeps unicode)."""
    s = str(text or "")
    s = s.replace(":", " -").replace("/", "-").replace("\\", "-").replace("|", "-")
    s = s.replace('"', "'")
    s = re.sub(r'[<>?*\x00-\x1f]', "", s)
    s = "".join(ch for ch in s if ch.isprintable())
    s = re.sub(r"\s+", " ", s).strip().rstrip(". ")
    if not s:
        s = fallback
    if s.split(".")[0].upper() in _WIN_RESERVED:
        s = "_" + s
    return s[:maxlen].rstrip(". ") or fallback


def plan_destination(root_dir, tags, ext, is_video, layout, album_mode):
    """Return (folder, filename) for a finished download."""
    title = safe_name(tags.get("title"))
    if is_video:
        return root_dir, f"{title}{ext}"
    if not (layout or album_mode):
        return root_dir, f"{title}{ext}"          # old flat behaviour
    n = tags.get("track")
    try:
        name = f"{int(n):02d} - {title}{ext}" if n else f"{title}{ext}"
    except (TypeError, ValueError):
        name = f"{title}{ext}"
    album = safe_name(tags.get("album"), "Unknown Album")
    if layout:
        artist = tags.get("album_artist") or (tags.get("artists") or [""])[0]
        folder = os.path.join(root_dir, safe_name(artist, "Unknown Artist"), album)
    else:
        folder = os.path.join(root_dir, album)
    return folder, name


def classify_url(url):
    """'single', 'album', 'playlist' or 'video_in_playlist'."""
    try:
        parsed = urllib.parse.urlparse(url.strip())
        qs = urllib.parse.parse_qs(parsed.query)
    except Exception:
        return "single"
    if "/browse/MPREb" in parsed.path:            # YouTube Music album page
        return "album"
    lst = (qs.get("list") or [""])[0]
    if not lst:
        return "single"
    if lst.startswith(("RD", "UL", "LL")):        # endless mixes / liked videos
        return "single" if "v" in qs else "playlist"
    if "v" in qs or parsed.netloc.endswith("youtu.be"):
        return "video_in_playlist"
    return "album" if lst.startswith("OLAK5uy_") else "playlist"


def is_album_list(url):
    try:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        return (qs.get("list") or [""])[0].startswith("OLAK5uy_") or "/browse/MPREb" in url
    except Exception:
        return False


def jpeg_size(data):
    """(width, height) of a JPEG, or (0, 0)."""
    try:
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker == 0xFF:
                i += 1
                continue
            if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                h = int.from_bytes(data[i + 5:i + 7], "big")
                w = int.from_bytes(data[i + 7:i + 9], "big")
                return w, h
            if marker == 0xD8 or 0xD0 <= marker <= 0xD7 or marker == 0x01:
                i += 2
                continue
            i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    except Exception:
        pass
    return 0, 0


def make_cover(src, square=True):
    """Turn a YouTube thumbnail into JPEG cover art bytes.

    YouTube thumbnails are 16:9. For Topic/YouTube Music tracks the album art
    sits in the middle, so a centered square crop gives the real cover.
    """
    out = src + ".cover.jpg"
    vf = "crop='min(iw,ih)':'min(iw,ih)'" if square else "null"
    cmd = [get_ffmpeg_command(), "-y", "-loglevel", "error", "-i", src,
           "-vf", vf, "-frames:v", "1", "-q:v", "2", out]
    try:
        si, cf = _popen_flags()
        subprocess.run(cmd, capture_output=True, timeout=30, startupinfo=si,
                       creationflags=cf, stdin=subprocess.DEVNULL)
        if os.path.exists(out) and os.path.getsize(out) > 0:
            with open(out, "rb") as f:
                return f.read()
    except Exception:
        pass
    if src.lower().endswith((".jpg", ".jpeg")):
        with open(src, "rb") as f:
            return f.read()
    return None
# ==================== END METADATA CORE =====================


# ============================================================
# TAG WRITERS
# ============================================================
def _tag_mp3(path, t, cover):
    try:
        id3 = ID3(path)
    except ID3NoHeaderError:
        id3 = ID3()

    def put(cls, values):
        id3.delall(cls.__name__)
        values = [str(v) for v in values if v]
        if values:
            id3.add(cls(encoding=3, text=values))

    put(TIT2, [t["title"]])
    put(TPE1, t["artists"])
    put(TPE2, [t["album_artist"]])
    put(TALB, [t["album"]])
    if t.get("track"):
        put(TRCK, [f"{t['track']}/{t['track_total']}" if t.get("track_total") else str(t["track"])])
    put(TDRC, [t["year"]])
    put(TCON, [t["genre"]])
    if cover:
        id3.delall("APIC")
        id3.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=cover))
    id3.save(path)


def _vorbis_fields(t):
    fields = {
        "title": [t["title"]],
        "artist": t["artists"],
        "albumartist": [t["album_artist"]],
        "album": [t["album"]],
        "date": [t["year"]],
        "genre": [t["genre"]],
        "tracknumber": [str(t["track"])] if t.get("track") else [],
        "tracktotal": [str(t["track_total"])] if t.get("track_total") else [],
    }
    return {k: [str(v) for v in vals if v] for k, vals in fields.items()}


def _flac_picture(cover):
    pic = Picture()
    pic.type = 3
    pic.mime = "image/jpeg"
    pic.desc = "Cover"
    pic.data = cover
    pic.width, pic.height = jpeg_size(cover)
    pic.depth = 24
    return pic


def _tag_ogg(path, t, cover):
    if path.lower().endswith(".opus"):
        audio = OggOpus(path)
    else:
        try:
            audio = OggVorbis(path)
        except Exception:
            audio = OggOpus(path)
    if audio.tags is None:
        audio.add_tags()
    for key, values in _vorbis_fields(t).items():
        if values:
            audio.tags[key] = values
    if cover:
        encoded = base64.b64encode(_flac_picture(cover).write()).decode("ascii")
        audio.tags["metadata_block_picture"] = [encoded]
    audio.save()


def _tag_flac(path, t, cover):
    audio = FLAC(path)
    for key, values in _vorbis_fields(t).items():
        if values:
            audio[key] = values
    if cover:
        audio.clear_pictures()
        audio.add_picture(_flac_picture(cover))
    audio.save()


def _tag_mp4(path, t, cover):
    audio = MP4(path)
    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    simple = {"\xa9nam": [t["title"]], "\xa9ART": t["artists"],
              "aART": [t["album_artist"]], "\xa9alb": [t["album"]],
              "\xa9day": [t["year"]], "\xa9gen": [t["genre"]]}
    for key, values in simple.items():
        values = [str(v) for v in values if v]
        if values:
            tags[key] = values
    if t.get("track"):
        tags["trkn"] = [(int(t["track"]), int(t.get("track_total") or 0))]
    if cover:
        tags["covr"] = [MP4Cover(cover, imageformat=MP4Cover.FORMAT_JPEG)]
    audio.save()


def apply_tags(path, tags, cover=None):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".mp3":
        _tag_mp3(path, tags, cover)
    elif ext in (".opus", ".ogg", ".oga"):
        _tag_ogg(path, tags, cover)
    elif ext == ".flac":
        _tag_flac(path, tags, cover)
    elif ext in (".m4a", ".mp4", ".m4v", ".mov"):
        _tag_mp4(path, tags, cover)
    else:
        return False
    return True


# ============================================================
# YT-DLP RUNNER
# ============================================================
class Cancelled(Exception):
    pass


_cancel_event = threading.Event()
_current_proc = [None]

SIDE_EXTS = (".json", ".jpg", ".jpeg", ".png", ".webp", ".part", ".ytdl", ".temp")


def _subprocess_env():
    env = os.environ.copy()
    env['TEMP'] = tempfile.gettempdir()
    env['TMP'] = tempfile.gettempdir()
    # Our bin folder first, so yt-dlp finds ffmpeg/ffprobe/deno there
    extra = [BIN_DIR]
    ff = get_ffmpeg_command()
    if os.path.isfile(ff):
        extra.append(os.path.dirname(ff))
    env['PATH'] = os.pathsep.join(extra + [env.get('PATH', '')])
    return env


def _ytdlp_common():
    cmd = [get_ytdlp_command(), "--no-warnings", "--no-color", "--encoding", "utf-8"]
    ff = get_ffmpeg_command()
    if os.path.isfile(ff):
        cmd += ["--ffmpeg-location", os.path.dirname(ff)]
    return cmd


def _kill_current():
    proc = _current_proc[0]
    if proc is not None:
        try:
            proc.kill()
        except Exception:
            pass


def _error_from_lines(lines):
    errors = [l for l in lines if l.startswith("ERROR")]
    return "\n".join(errors[-3:]) if errors else "\n".join(lines[-8:])


def run_ytdlp(args, on_line=None):
    si, cf = _popen_flags()
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                            errors="replace", bufsize=1, startupinfo=si,
                            creationflags=cf, env=_subprocess_env())
    _current_proc[0] = proc
    tail = collections.deque(maxlen=300)
    try:
        for raw in proc.stdout:
            if _cancel_event.is_set():
                _kill_current()
                break
            line = raw.strip()
            if not line:
                continue
            tail.append(line)
            if on_line:
                try:
                    on_line(line)
                except Exception:
                    pass
        rc = proc.wait()
    finally:
        _current_proc[0] = None
    if _cancel_event.is_set():
        raise Cancelled()
    return rc, list(tail)


def _ytdlp_json(extra_args, url, timeout):
    si, cf = _popen_flags()
    r = subprocess.run(_ytdlp_common() + extra_args + [url], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       startupinfo=si, creationflags=cf, env=_subprocess_env(),
                       stdin=subprocess.DEVNULL)
    out = r.stdout or ""
    start = out.find("{")
    if r.returncode != 0 or start < 0:
        msg = _error_from_lines((r.stderr or "").strip().splitlines())
        raise RuntimeError(msg or f"yt-dlp exited with code {r.returncode}")
    return json.loads(out[start:])


def fetch_info(url, timeout=90):
    """Full metadata for one video (nothing is downloaded)."""
    return _ytdlp_json(["-J", "--no-playlist"], url, timeout)


def fetch_playlist(url, timeout=180):
    """Fast list of a playlist/album's entries (titles + URLs only)."""
    data = _ytdlp_json(["-J", "--flat-playlist", "--yes-playlist"], url, timeout)
    entries = []
    for e in data.get("entries") or []:
        if not e:
            continue
        if (e.get("title") or "") in ("[Private video]", "[Deleted video]"):
            continue
        u = e.get("url") or e.get("webpage_url") or e.get("id") or ""
        if u and not u.startswith("http"):
            u = f"https://www.youtube.com/watch?v={u}"
        if u:
            entries.append({"url": u, "title": e.get("title") or ""})
    title = re.sub(r"^Album\s*[-–]\s*", "", data.get("title") or "").strip()
    artist = clean_channel(data.get("channel") or data.get("uploader") or "")
    return {"title": title, "artist": artist, "entries": entries}


def _format_args(fmt, resolution):
    if fmt == "MP3":
        return ["-f", "bestaudio/best", "-x", "--audio-format", "mp3",
                "--audio-quality", "0"]
    if fmt == "MP4":
        h = (resolution or "").split("p")[0]
        h = h if h.isdigit() else "4320"
        return ["-f", f"bestvideo[height<={h}]+bestaudio/best[height<={h}]",
                "--merge-output-format", "mp4"]
    # Best Audio: extract without re-encoding (Opus -> .opus, AAC -> .m4a)
    return ["-f", "bestaudio/best", "-x"]


def _phase_from_line(line):
    if line.startswith("[download]"):
        return "Downloading"
    if line.startswith("[ExtractAudio]"):
        return "Extracting audio"
    if line.startswith("[Merger]"):
        return "Merging video and audio"
    if line.startswith("[ThumbnailsConvertor]"):
        return "Getting cover art"
    if line.startswith("[ffmpeg]"):
        return "Post-processing"
    if line.startswith("[FixupM3u8]"):
        return "Fixing up"
    if line.startswith("[VideoRemuxer]") or line.startswith("[VideoConvertor]"):
        return "Converting"
    if line.startswith("[MoveFiles]"):
        return "Finishing up"
    return None


def download_track(url, fmt, resolution, root_dir, overrides=None, layout=True,
                   album_ctx=None, index=None, report=None):
    """Download one video, tag it, add cover art, and move it into place.

    Everything happens in a private temp folder first, so half-finished files
    never land in the music library. Returns (final_path, tags).
    """
    report = report or (lambda phase, pct=None: None)
    is_video = fmt == "MP4"
    work = tempfile.mkdtemp(prefix="novaload-")
    try:
        phase = ["Starting"]
        report("Starting", None)

        def on_line(line):
            ph = _phase_from_line(line)
            if ph:
                phase[0] = ph
            if line.startswith("[download]"):
                m = _PCT_RE.search(line)
                if m:
                    report(phase[0], float(m.group(1)))
                    return
            if ph:
                report(ph, None)

        cmd = (_ytdlp_common()
               + ["--newline", "--progress", "--no-playlist", "--force-overwrites",
                  "--write-info-json", "--write-thumbnail",
                  "--convert-thumbnails", "jpg",
                  "-o", os.path.join(work.replace("%", "%%"), "media.%(ext)s")]
               + _format_args(fmt, resolution)
               + [url])
        rc, lines = run_ytdlp(cmd, on_line)
        if rc != 0:
            raise RuntimeError(_error_from_lines(lines) or f"yt-dlp exited with code {rc}")

        files = [os.path.join(work, f) for f in os.listdir(work)]
        media = [f for f in files if not f.lower().endswith(SIDE_EXTS)]
        if not media:
            raise FileNotFoundError("yt-dlp finished but no media file was produced.")
        media_path = max(media, key=os.path.getsize)

        info = {}
        info_files = [f for f in files if f.endswith(".info.json")]
        if info_files:
            try:
                with open(info_files[0], "r", encoding="utf-8") as f:
                    info = json.load(f)
            except Exception:
                info = {}

        report("Tagging", None)
        tags = build_tags(info, overrides, album_ctx, index)
        if not is_video and not tags["album"]:
            tags["album"] = tags["title"]  # a lone song is treated as a single

        cover = album_ctx.get("cover") if album_ctx else None
        if cover is None:
            thumbs = [f for f in files if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))]
            thumbs.sort(key=lambda f: not f.lower().endswith(".jpg"))
            if thumbs:
                cover = make_cover(thumbs[0], square=not is_video)

        try:
            apply_tags(media_path, tags, cover)
        except Exception as e:
            print(f"Tagging failed for {media_path}: {e}")
        tags["_cover"] = bool(cover)

        if album_ctx is not None:
            for key in ("album", "album_artist", "year"):
                if not album_ctx.get(key) and tags.get(key):
                    album_ctx[key] = tags[key]
            if album_ctx.get("cover") is None and cover:
                album_ctx["cover"] = cover

        report("Saving", None)
        ext = os.path.splitext(media_path)[1].lower()
        folder, filename = plan_destination(root_dir, tags, ext, is_video, layout,
                                            album_ctx is not None)
        os.makedirs(folder, exist_ok=True)
        final_path = os.path.join(folder, filename)
        if os.path.exists(final_path):
            os.remove(final_path)
        shutil.move(media_path, final_path)

        if cover and not is_video and (layout or album_ctx is not None):
            cover_file = os.path.join(folder, "cover.jpg")
            if not os.path.exists(cover_file):
                with open(cover_file, "wb") as f:
                    f.write(cover)
        return final_path, tags
    finally:
        shutil.rmtree(work, ignore_errors=True)


def download_collection(url, fmt, resolution, root_dir, overrides, layout,
                        as_album, report=None):
    """Download a whole album or playlist, one track at a time.

    Returns (done_count, total, failures, album_name).
    """
    report = report or (lambda text, pct=None: None)
    report("Reading playlist...", 0)
    pl = fetch_playlist(url)
    entries = pl["entries"]
    if not entries:
        raise RuntimeError("No downloadable videos found in this playlist.")
    total = len(entries)
    o = {k: (v or "").strip() for k, v in (overrides or {}).items()}

    ctx = None
    track_overrides = {}
    target = root_dir
    if as_album and fmt != "MP4":
        user_artists = split_artists(o.get("artist", ""))
        ctx = {"total": total,
               "album": o.get("album") or None,
               "album_artist": user_artists[0] if user_artists else None,
               "fallback_album": pl["title"],
               "fallback_artist": pl["artist"],
               "year": None, "cover": None}
        track_overrides = {"artist": o.get("artist", "")}
    elif fmt == "MP4":
        target = os.path.join(root_dir, safe_name(pl["title"], "Playlist"))

    failures = []
    for i, entry in enumerate(entries, 1):
        if _cancel_event.is_set():
            raise Cancelled()
        name = entry["title"] or f"Track {i}"

        def track_report(phase, pct=None, i=i, name=name):
            overall = ((i - 1) + (pct or 0) / 100.0) / total * 100.0
            pct_txt = f"  {int(pct)}%" if pct is not None else ""
            report(f"Track {i}/{total}: {name} — {phase}{pct_txt}", overall)

        for attempt in range(3):
            try:
                download_track(entry["url"], fmt, resolution, target, track_overrides,
                               layout, ctx, index=i if ctx is not None else None,
                               report=track_report)
                break
            except Cancelled:
                raise
            except Exception as e:
                if attempt == 2:
                    failures.append((name, str(e)))
                else:
                    time.sleep(2)

    album_name = (ctx or {}).get("album") or pl["title"]
    return total - len(failures), total, failures, album_name


# ============================================================
# TOOL UPDATES
#   yt-dlp: checked automatically once a day (YouTube breaks old versions).
#   Deno:   only via the "Update tools" button (rarely needs updating).
# ============================================================
YTDLP_CHECK_INTERVAL = 24 * 3600
_tools_updating = [False]


def _run_tool(args, timeout=300):
    si, cf = _popen_flags()
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, startupinfo=si,
                       creationflags=cf, stdin=subprocess.DEVNULL, env=_subprocess_env())
    return r.returncode, ((r.stdout or "") + "\n" + (r.stderr or "")).strip()


def tool_version(path, flag="--version"):
    try:
        rc, out = _run_tool([path, flag], 30)
        line = out.splitlines()[0].strip() if rc == 0 and out else ""
        return line.split(" (")[0]      # "deno 2.1.4 (stable, ...)" -> "deno 2.1.4"
    except Exception:
        return ""


def _is_our_copy(path):
    """True if Novaload installed this file and may replace it."""
    try:
        folder = os.path.normcase(os.path.dirname(os.path.abspath(path)))
        ours = {os.path.normcase(os.path.abspath(BIN_DIR))}
        if getattr(sys, "frozen", False) and not hasattr(sys, "_MEIPASS"):
            ours.add(os.path.normcase(os.path.dirname(sys.executable)))
        return folder in ours
    except Exception:
        return False


def _is_bundled(path):
    """Inside the PyInstaller temp folder: can't be updated in place."""
    meipass = getattr(sys, "_MEIPASS", None)
    try:
        return bool(meipass) and os.path.normcase(os.path.abspath(path)).startswith(
            os.path.normcase(os.path.abspath(meipass)))
    except Exception:
        return False


def update_ytdlp(force_download=False):
    """Bring yt-dlp up to date. Returns (changed, version_text).

    Uses yt-dlp's own updater (-U), which only downloads when a newer
    version exists. A copy bundled inside the app is replaced by a fresh
    one in BIN_DIR (which is searched first from then on).
    """
    path = find_executable("yt-dlp.exe") or find_executable("yt-dlp")
    before = tool_version(path) if path else ""
    target = os.path.join(BIN_DIR, "yt-dlp.exe")

    if path and _is_our_copy(path):
        rc, out = _run_tool([path, "-U"], 300)
        if rc in (0, 100):
            after = tool_version(path) or before
            return after != before, f"yt-dlp {after}"
        if not force_download:
            raise RuntimeError(out[-300:] or "yt-dlp update failed")
    elif path and not _is_bundled(path):
        return False, f"yt-dlp {before} (installed outside Novaload, not changed)"

    if sys.platform != "win32":
        raise RuntimeError("Automatic yt-dlp download is only available on Windows.")
    download_file(YTDLP_URL, target, timeout=60)
    after = tool_version(target)
    return after != before, f"yt-dlp {after}"


def update_deno():
    """Install or upgrade Deno. Returns a one-line result."""
    path = find_deno()
    if not path:
        if sys.platform != "win32":
            return "Deno: not installed (install it from deno.com)"
        install_deno()
        return f"Installed {tool_version(find_deno() or '') or 'Deno'}"
    before = tool_version(path)
    if not _is_our_copy(path):
        return f"{before or 'Deno'} (installed outside Novaload, not changed)"
    rc, out = _run_tool([path, "upgrade"], 600)   # Deno's built-in self-updater
    if rc != 0:
        raise RuntimeError(out[-300:] or "deno upgrade failed")
    after = tool_version(path) or before
    return f"Updated to {after}" if after != before else f"Up to date: {after}"


def friendly_error(msg):
    low = msg.lower()
    hints = []
    if any(k in low for k in ("javascript runtime", "challenge", "signature",
                              "requested format is not available", "http error 403")):
        hints.append("Tip: press 'Update tools' to get the newest yt-dlp and Deno — YouTube changes often.")
    if "sign in to confirm" in low:
        hints.append("YouTube is asking for a sign-in (bot check). Try again later.")
    return msg + ("\n\n" + "\n".join(hints) if hints else "")


# ============================================================
# REGISTRY
# ============================================================
REGISTRY_FILE = os.path.join(APPDATA_DIR, "registry.json")
open_popups = {}


def load_registry():
    default = {k: [] for k in ["url", "title", "artist", "album", "format", "resolution"]}
    default["songs"] = []
    try:
        if os.path.exists(REGISTRY_FILE):
            with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in default.items():
                if k not in data:
                    data[k] = v
            for song in data["songs"]:
                song.setdefault("format", "MP3")
                song.setdefault("resolution", "N/A")
                if song["resolution"] == "4320p":
                    song["resolution"] = "4320p (8K)"
                elif song["resolution"] == "2160p":
                    song["resolution"] = "2160p (4K)"
                if song["format"] == "OPUS":
                    song["format"] = "Best Audio"
            return data
    except (json.JSONDecodeError, IOError) as e:
        messagebox.showwarning("Registry Error",
                               f"Registry file is corrupted. Resetting it.\nError: {e}")
    return default


def save_registry(registry):
    try:
        tmp = REGISTRY_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(registry, f, indent=2, ensure_ascii=False)
        os.replace(tmp, REGISTRY_FILE)  # never leaves a half-written registry
    except IOError as e:
        messagebox.showerror("Save Error", f"Cannot save registry: {e}")


def update_registry(field, value):
    registry = load_registry()
    if value and value not in registry[field]:
        registry[field].append(value)
        save_registry(registry)
        refresh_open_popups(field)


def delete_registry_entry(field, value):
    registry = load_registry()
    if value in registry[field]:
        registry[field].remove(value)
        save_registry(registry)
        refresh_open_popups(field)


def refresh_open_popups(field):
    if field in open_popups:
        popup, listbox, search_var = open_popups[field]
        values = load_registry().get(field, [])
        term = search_var.get().lower()
        listbox.delete(0, tk.END)
        for item in values:
            if term in item.lower():
                listbox.insert(tk.END, item)


def close_all_popups():
    for field in list(open_popups.keys()):
        popup, _, _ = open_popups[field]
        try:
            popup.destroy()
        except Exception:
            pass
    open_popups.clear()


def export_registry():
    if not os.path.exists(REGISTRY_FILE):
        messagebox.showerror("Export Error", "No registry file found to export.")
        return
    folder = filedialog.askdirectory(title="Select folder to export registry.json")
    if not folder:
        return
    dest = os.path.join(folder, "registry.json")
    try:
        shutil.copy2(REGISTRY_FILE, dest)
        messagebox.showinfo("Export Successful", f"Registry exported to:\n{dest}")
    except Exception as e:
        messagebox.showerror("Export Error", f"Failed to export registry:\n{e}")


def import_registry():
    file_path = filedialog.askopenfilename(
        title="Select registry.json to import",
        filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
    )
    if not file_path:
        return
    if not messagebox.askyesno("Confirm Import",
                               "This will replace your current registry with the selected file.\n"
                               "All open registry popups will be closed.\n\n"
                               "Are you sure you want to continue?"):
        return
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            test_data = json.load(f)
        if not isinstance(test_data, dict) or "songs" not in test_data:
            raise ValueError("Selected file is not a valid registry (missing 'songs' key).")
        close_all_popups()
        shutil.copy2(file_path, REGISTRY_FILE)
        messagebox.showinfo("Import Successful",
                            "Registry imported successfully.\n"
                            "Any open registry windows have been closed.")
    except Exception as e:
        messagebox.showerror("Import Error", f"Failed to import registry:\n{e}")


def _do_add_song():
    title = title_var.get()
    artist = artist_var.get()
    album = album_var.get()
    url = url_var.get()
    format_type = format_var.get()
    resolution = resolution_var.get()

    registry = load_registry()
    song = {
        "url": url, "title": title, "artist": artist, "album": album,
        "format": format_type,
        "resolution": resolution if format_type == "MP4" else "N/A"
    }
    registry["songs"].append(song)
    save_registry(registry)

    if artist and format_type in ("Best Audio", "MP3"):
        update_registry("artist", artist)
    if album and format_type in ("Best Audio", "MP3"):
        update_registry("album", album)
    if format_type:
        update_registry("format", format_type)
    if format_type == "MP4" and resolution:
        update_registry("resolution", resolution)

    kind = classify_url(url)
    label = ("playlist" if kind in ("album", "playlist")
             else "video" if format_type == "MP4" else "song")
    messagebox.showinfo("Added", f"'{title}' added to registry as {label}!")


def _fill_fields_from_youtube(url, on_done, overwrite):
    """Look up metadata in the background and put it in the form fields."""
    kind = classify_url(url)

    def worker():
        try:
            if kind in ("album", "playlist"):
                pl = fetch_playlist(url)
                info = fetch_info(pl["entries"][0]["url"]) if pl["entries"] else {}
                ctx = {"total": len(pl["entries"]), "fallback_album": pl["title"],
                       "fallback_artist": pl["artist"]}
                tags = build_tags(info, None, ctx, 1)
                result = ("collection", tags, len(pl["entries"]), None)
            else:
                result = ("single", build_tags(fetch_info(url)), 0, None)
        except Exception as e:
            result = (None, None, 0, e)

        def done():
            what, tags, count, err = result
            if err is not None:
                set_status("")
                on_done(False, friendly_error(str(err)))
                return

            def put(var, value):
                if value and (overwrite or not var.get().strip()):
                    var.set(value)

            if what == "collection":
                put(title_var, tags["album"])
                put(artist_var, tags["album_artist"])
                put(album_var, tags["album"])
                set_status(f"Album: {tags['album']} — {tags['album_artist']}  ({count} tracks)")
            else:
                put(title_var, tags["title"])
                put(artist_var, "; ".join(tags["artists"]))
                put(album_var, tags["album"])
                bits = [tags["title"], "; ".join(tags["artists"]), tags["album"], tags["year"]]
                set_status("Found: " + "  ·  ".join(b for b in bits if b))
            on_done(True, "")

        root.after(0, done)

    set_status("Fetching info from YouTube...")
    threading.Thread(target=worker, daemon=True).start()


def fetch_metadata_clicked():
    url = url_var.get().strip()
    if not url:
        messagebox.showerror("Missing URL", "Paste a YouTube link first.")
        return
    fetch_btn.configure(state="disabled")

    def done(ok, err):
        fetch_btn.configure(state="normal")
        if not ok:
            messagebox.showerror("Fetch failed", err)

    _fill_fields_from_youtube(url, done, overwrite=True)


def add_song_to_registry():
    title = title_var.get().strip()
    url = url_var.get().strip()

    if title:
        _do_add_song()
        return

    if not url:
        messagebox.showerror("Missing info",
                             "Please enter a Title, or a YouTube URL to fetch one.")
        return

    def done(ok, err):
        if ok and title_var.get().strip():
            _do_add_song()
        else:
            messagebox.showerror("Missing info",
                                 "Could not fetch the video info automatically.\n"
                                 "Please enter a title manually.")

    _fill_fields_from_youtube(url, done, overwrite=False)


def choose_from_registry(field, entry):
    if field in open_popups:
        existing_popup, _, _ = open_popups[field]
        existing_popup.lift()
        existing_popup.focus_force()
        return

    registry = load_registry()
    values = registry.get(field, [])
    if not values:
        messagebox.showinfo("Empty", f"No saved entries for {field}.")
        return

    popup = _build_registry_popup(f"Select {field}")
    search_var, listbox, btn_frame = _make_registry_list_ui(popup)

    def filter_list(*args):
        term = search_var.get().lower()
        listbox.delete(0, tk.END)
        for item in load_registry().get(field, []):
            if term in item.lower():
                listbox.insert(tk.END, item)

    def select_value(event=None):
        try:
            selected = listbox.get(listbox.curselection())
        except Exception:
            return
        entry.delete(0, tk.END)
        entry.insert(0, selected)
        on_close()

    def delete_value():
        try:
            selected = listbox.get(listbox.curselection())
        except Exception:
            messagebox.showwarning("Selection", "Please select an item to delete.")
            return
        if not messagebox.askyesno("Confirm Delete",
                                   f"Are you sure you want to delete '{selected}' from {field}s?"):
            return
        delete_registry_entry(field, selected)
        messagebox.showinfo("Deleted", f"Deleted '{selected}' from {field}s.")
        refresh_open_popups(field)

    def on_close():
        open_popups.pop(field, None)
        popup.destroy()

    search_var.trace_add("write", filter_list)
    for item in values:
        listbox.insert(tk.END, item)
    listbox.bind("<Double-1>", select_value)

    ctk.CTkButton(btn_frame, text="Select", width=110, height=36,
                  fg_color=ACCENT, hover_color=ACCENT_HOVER,
                  text_color=FG, corner_radius=8, font=FONT,
                  command=select_value).pack(side=tk.LEFT, padx=6)
    ctk.CTkButton(btn_frame, text="Delete", width=110, height=36,
                  fg_color=ACCENT, hover_color=ACCENT_HOVER,
                  text_color=FG, corner_radius=8, font=FONT,
                  command=delete_value).pack(side=tk.LEFT, padx=6)

    open_popups[field] = (popup, listbox, search_var)
    popup.protocol("WM_DELETE_WINDOW", on_close)


def _build_registry_popup(title):
    popup = ctk.CTkToplevel(root)
    icon_path = get_icon_path()
    if icon_path:
        try:
            popup.iconbitmap(icon_path)
        except Exception:
            pass
    popup.title(title)
    popup.state("zoomed")
    popup.configure(fg_color=BG)
    popup.resizable(True, True)
    popup.after(150, popup.lift)
    return popup


def _make_registry_list_ui(popup):
    search_var = tk.StringVar()
    ctk.CTkLabel(popup, text="SEARCH", text_color=FG_MUTED, font=FONT_LABEL,
                 anchor="w").pack(padx=16, pady=(14, 4), fill="x")
    ctk.CTkEntry(popup, textvariable=search_var, fg_color=INPUT,
                 border_color=BORDER, border_width=1, text_color=FG, height=38,
                 corner_radius=8, font=FONT).pack(pady=(0, 10), padx=14, fill="x")

    frame = ctk.CTkFrame(popup, fg_color=TABLE_BG, corner_radius=10,
                         border_width=1, border_color=BORDER)
    frame.pack(fill=tk.BOTH, expand=True, padx=14, pady=6)

    scrollbar = ctk.CTkScrollbar(frame, button_color=CARD,
                                 button_hover_color=ACCENT,
                                 fg_color=TABLE_BG)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 4), pady=4)

    listbox = tk.Listbox(frame, yscrollcommand=scrollbar.set, bg=TABLE_BG,
                         fg=FG, selectbackground=ACCENT, selectforeground=FG,
                         font=("Segoe UI", 12), bd=0, highlightthickness=0,
                         activestyle="none", relief="flat")
    listbox.pack(fill=tk.BOTH, expand=True, padx=(10, 0), pady=8)
    scrollbar.configure(command=listbox.yview)

    btn_frame = ctk.CTkFrame(popup, fg_color=BG)
    btn_frame.pack(pady=14)
    return search_var, listbox, btn_frame


def view_registry(fmt):
    """One registry window per format (Best Audio / MP3 / MP4)."""
    key = f"songs:{fmt}"
    if key in open_popups:
        existing_popup, _, _ = open_popups[key]
        existing_popup.lift()
        existing_popup.focus_force()
        return

    noun = "video" if fmt == "MP4" else "song"
    popup = _build_registry_popup(f"{fmt} Registry")
    search_var, listbox, btn_frame = _make_registry_list_ui(popup)
    shown = []  # registry index for each listbox row

    def line_for(n, s):
        if fmt == "MP4":
            return f"{n}. {s.get('title', '')} | {s.get('resolution', 'N/A')} | {s.get('url', '')}"
        return (f"{n}. {s.get('title', '')} — {s.get('artist', '')} | "
                f"{s.get('album', '')} | {s.get('url', '')}")

    def refresh(*_):
        term = search_var.get().lower()
        listbox.delete(0, tk.END)
        shown.clear()
        items = [(i, s) for i, s in enumerate(load_registry().get("songs", []))
                 if s.get("format") == fmt]
        for n, (i, s) in reversed(list(enumerate(items, 1))):  # newest first
            line = line_for(n, s)
            if term in line.lower():
                shown.append(i)
                listbox.insert(tk.END, line)
        if not shown:
            listbox.insert(tk.END, "No matches." if term else f"No {fmt} {noun}s saved yet.")

    def selected_registry_index(action):
        sel = listbox.curselection()
        if not sel or sel[0] >= len(shown):
            messagebox.showwarning("No selection", f"Please select a {noun} to {action}.")
            return None
        return shown[sel[0]]

    def delete_selected():
        idx = selected_registry_index("delete")
        if idx is None:
            return
        registry = load_registry()
        if idx >= len(registry["songs"]):
            return
        song = registry["songs"][idx]
        if not messagebox.askyesno("Confirm Delete",
                                   f"Are you sure you want to delete '{song.get('title', '')}'?"):
            return
        registry["songs"].pop(idx)
        save_registry(registry)
        refresh()
        messagebox.showinfo("Deleted", f"Deleted '{song.get('title', '')}'.")

    def load_selected():
        idx = selected_registry_index("load")
        if idx is None:
            return
        registry = load_registry()
        if idx >= len(registry["songs"]):
            return
        song = registry["songs"][idx]
        url_var.set(song.get("url", ""))
        title_var.set(song.get("title", ""))
        artist_var.set("" if fmt == "MP4" else song.get("artist", ""))
        album_var.set("" if fmt == "MP4" else song.get("album", ""))
        format_var.set(fmt)
        res = song.get("resolution", "4320p (8K)")
        resolution_var.set(res if fmt == "MP4" and res != "N/A" else "4320p (8K)")
        on_format_change()
        on_close()

    def download_all():
        if _job_running[0]:
            messagebox.showwarning("Busy", "A download is already running.")
            return
        items = [s for s in load_registry().get("songs", []) if s.get("format") == fmt]
        if not items:
            messagebox.showinfo("Empty", f"No {fmt} {noun}s in registry to download.")
            return
        if not messagebox.askyesno("Confirm Download",
                                   f"Download all {len(items)} {fmt} {noun}s?"):
            return
        start_registry_batch(items, fmt)

    def on_close():
        open_popups.pop(key, None)
        popup.destroy()

    search_var.trace_add("write", refresh)
    refresh()
    listbox.bind("<Double-1>", lambda e: load_selected())

    ctk.CTkButton(btn_frame, text="Load", width=110, height=38,
                  fg_color=ACCENT, hover_color=ACCENT_HOVER,
                  text_color=FG, corner_radius=8, font=FONT,
                  command=load_selected).pack(side=tk.LEFT, padx=6)
    ctk.CTkButton(btn_frame, text="Delete", width=110, height=38,
                  fg_color=ACCENT, hover_color=ACCENT_HOVER,
                  text_color=FG, corner_radius=8, font=FONT,
                  command=delete_selected).pack(side=tk.LEFT, padx=6)
    ctk.CTkButton(btn_frame, text="Download list", width=150, height=38,
                  fg_color=PRIMARY, hover_color=PRIMARY_HOVER,
                  text_color=FG, corner_radius=8, font=FONT,
                  command=download_all).pack(side=tk.LEFT, padx=6)

    open_popups[key] = (popup, listbox, search_var)
    popup.protocol("WM_DELETE_WINDOW", on_close)


# ============================================================
# JOBS (one download job at a time, cancellable)
# ============================================================
_job_running = [False]


def update_bar(percent):
    if percent is None:
        return
    progress_bar["value"] = percent
    root.title(f"Novaload - {int(percent)}%")


def set_status(text):
    def _do():
        try:
            status_var.set(text)
        except Exception:
            pass
    try:
        root.after(0, _do)
    except Exception:
        pass


def _set_busy(busy):
    _job_running[0] = busy
    others = [save_btn, best_audio_btn, mp3_btn, mp4_btn, fetch_btn]
    if busy:
        _cancel_event.clear()
        download_btn_main.configure(text="Cancel", fg_color=DANGER, hover_color=DANGER_HOVER)
        for b in others:
            b.configure(state="disabled")
    else:
        download_btn_main.configure(text="Download", fg_color=PRIMARY, hover_color=PRIMARY_HOVER)
        for b in others:
            b.configure(state="normal")
        try:
            root.title(original_title)
        except tk.TclError:
            pass


def start_job(job, on_done):
    """Run job() on a worker thread; on_done(result, error) runs on the UI thread."""
    if _tools_updating[0]:
        messagebox.showinfo("One moment",
                            "Novaload is updating its tools.\nTry again in a few seconds.")
        return
    _set_busy(True)
    progress_bar["value"] = 0

    def worker():
        result, error = None, None
        try:
            result = job()
        except Exception as e:
            error = e
            if not isinstance(e, Cancelled):
                _log_traceback()

        def finish():
            _set_busy(False)
            on_done(result, error)
        root.after(0, finish)

    threading.Thread(target=worker, daemon=True).start()


def _ui_report(text, pct=None):
    set_status(text)
    if pct is not None:
        root.after(0, update_bar, pct)


def _single_report(phase, pct=None):
    _ui_report(f"{phase}   {int(pct)}%" if pct is not None else phase, pct)


def _ask_collection_mode(url, fmt):
    """Ask how to treat a playlist link. Returns 'single', 'album', 'playlist' or None."""
    kind = classify_url(url)
    if kind == "single":
        return "single"
    if kind == "video_in_playlist":
        ans = messagebox.askyesnocancel(
            "Playlist link",
            "This link is a video inside a playlist or album.\n\n"
            "Yes = download the WHOLE playlist/album\n"
            "No = download only this one video")
        if ans is None:
            return None
        if not ans:
            return "single"
        kind = "album" if is_album_list(url) else "playlist"
    if fmt == "MP4":
        return "playlist"
    if kind == "album":
        return "album"
    ans = messagebox.askyesnocancel(
        "Album or playlist?",
        "How should this playlist be saved?\n\n"
        "Yes = as an ALBUM (one folder, track numbers 01, 02…, one cover)\n"
        "No = as separate songs (each tagged on its own)")
    if ans is None:
        return None
    return "album" if ans else "playlist"


def _remember_in_autocomplete(url, fmt, resolution, tags):
    update_registry("url", url)
    update_registry("format", fmt)
    if tags:
        update_registry("title", tags.get("title"))
        if fmt in ("Best Audio", "MP3"):
            update_registry("artist", tags.get("album_artist"))
            update_registry("album", tags.get("album"))
    if fmt == "MP4" and resolution:
        update_registry("resolution", resolution)


def _show_job_error(err, title="Download Error"):
    if isinstance(err, Cancelled):
        set_status("Cancelled")
    else:
        set_status("")
        messagebox.showerror(title, friendly_error(str(err)))


def _collection_summary(done, total, failures, album):
    if not failures:
        return f"Downloaded all {total} tracks of “{album}”."
    lines = [f"Downloaded {done} of {total} tracks of “{album}”.", "", "Failed:"]
    for name, err in failures[:10]:
        lines.append(f"• {name}: {err[:150]}")
    if len(failures) > 10:
        lines.append(f"…and {len(failures) - 10} more")
    return "\n".join(lines)


def download_media():
    if _job_running[0]:
        _cancel_event.set()
        _kill_current()
        set_status("Cancelling...")
        return

    url = url_var.get().strip()
    if not url:
        messagebox.showerror("Error", "Please enter a YouTube URL.")
        return
    root_dir = path_var.get().strip()
    if not root_dir:
        messagebox.showerror("Error", "Please choose a download folder.")
        return
    try:
        os.makedirs(root_dir, exist_ok=True)
    except Exception as e:
        messagebox.showerror("Error", f"Cannot use that folder:\n{e}")
        return
    save_last_folder(root_dir)

    fmt = format_var.get()
    resolution = resolution_var.get()
    layout = bool(jellyfin_var.get())
    overrides = {"title": title_var.get(), "artist": artist_var.get(),
                 "album": album_var.get()}
    if fmt == "MP4":
        overrides = {"title": title_var.get()}

    mode = _ask_collection_mode(url, fmt)
    if mode is None:
        return

    if mode == "single":
        def job():
            return download_track(url, fmt, resolution, root_dir, overrides, layout,
                                  report=_single_report)

        def done(result, err):
            if err:
                _show_job_error(err)
                return
            final_path, tags = result
            update_bar(100)
            status_var.set("Complete")
            _remember_in_autocomplete(url, fmt, resolution, tags)
            info_lines = [f"Saved as: {final_path}",
                          f"Size: {os.path.getsize(final_path) // 1024} KB", "",
                          f"Title: {tags['title']}",
                          f"Artist: {'; '.join(tags['artists'])}"]
            if fmt != "MP4":
                info_lines += [f"Album: {tags['album']}",
                               f"Album artist: {tags['album_artist']}"]
                if tags.get("track"):
                    info_lines.append(f"Track: {tags['track']}")
            if tags.get("year"):
                info_lines.append(f"Year: {tags['year']}")
            info_lines.append(f"Cover art: {'yes' if tags.get('_cover') else 'no'}")
            messagebox.showinfo("Success", "Download complete!\n\n" + "\n".join(info_lines))

        start_job(job, done)
        return

    as_album = mode == "album"

    def job():
        return download_collection(url, fmt, resolution, root_dir,
                                   {"artist": artist_var.get(), "album": album_var.get()}
                                   if as_album else {},
                                   layout, as_album, report=_ui_report)

    def done(result, err):
        if err:
            _show_job_error(err)
            return
        done_count, total, failures, album = result
        update_bar(100)
        status_var.set(f"Complete — {done_count}/{total} tracks")
        update_registry("url", url)
        (messagebox.showwarning if failures else messagebox.showinfo)(
            "Download Incomplete" if failures else "Complete",
            _collection_summary(done_count, total, failures, album))

    start_job(job, done)


def start_registry_batch(items, fmt):
    root_dir = path_var.get().strip()
    if not root_dir:
        messagebox.showerror("Error", "Please choose a download folder.")
        return
    os.makedirs(root_dir, exist_ok=True)
    layout = bool(jellyfin_var.get())
    noun = "videos" if fmt == "MP4" else "songs"

    def job():
        total = len(items)
        failures = []
        for n, s in enumerate(items, 1):
            if _cancel_event.is_set():
                raise Cancelled()
            url = s.get("url", "")
            name = s.get("title") or url
            res = s.get("resolution") or "4320p (8K)"
            overrides = {"title": s.get("title", ""),
                         "artist": "" if fmt == "MP4" else s.get("artist", ""),
                         "album": "" if fmt == "MP4" else s.get("album", "")}

            def rep(text, pct=None, n=n):
                overall = ((n - 1) + (pct or 0) / 100.0) / total * 100.0
                _ui_report(f"{fmt} {n}/{total} · {text}", overall)

            if classify_url(url) in ("album", "playlist"):
                # Saved album/playlist links download as a whole album
                try:
                    _, _, fails, _ = download_collection(
                        url, fmt, res, root_dir,
                        {"artist": overrides["artist"], "album": overrides["album"]},
                        layout, fmt != "MP4", report=rep)
                    failures.extend(fails)
                except Cancelled:
                    raise
                except Exception as e:
                    failures.append((name, str(e)))
                continue

            for attempt in range(3):
                try:
                    download_track(url, fmt, res, root_dir, overrides, layout,
                                   report=lambda ph, pct=None, name=name:
                                   rep(f"{name} — {ph}" + (f"  {int(pct)}%" if pct is not None else ""), pct))
                    break
                except Cancelled:
                    raise
                except Exception as e:
                    if attempt == 2:
                        failures.append((name, str(e)))
                    else:
                        time.sleep(2)
        return total, failures

    def done(result, err):
        if err:
            _show_job_error(err)
            return
        total, failures = result
        progress_bar["value"] = 0
        set_status("")
        if failures:
            lines = [f"{len(failures)} item(s) failed:"]
            for name, e in failures[:10]:
                lines.append(f"• {name}: {e[:150]}")
            messagebox.showwarning("Download Incomplete", "\n".join(lines))
        else:
            messagebox.showinfo("Complete", f"Downloaded all {total} {fmt} {noun}!")

    start_job(job, done)


FORMAT_HINTS = {
    "Best Audio": "Original quality, no re-encoding (Opus / M4A)",
    "MP3": "Plays everywhere (re-encoded, best VBR quality)",
    "MP4": "Video with audio",
}
FORMAT_EXT = {"Best Audio": ".opus", "MP3": ".mp3", "MP4": ".mp4"}


def update_layout_hint(*_):
    try:
        fmt = format_var.get()
        ext = FORMAT_EXT.get(fmt, "")
        if fmt == "MP4":
            text = f"Saves as  Title{ext}"
        elif jellyfin_var.get():
            text = f"Saves as  Artist / Album / 01 - Title{ext}   + cover.jpg"
        else:
            text = f"Saves as  Title{ext}   (albums get their own folder)"
        layout_hint.configure(text=text)
    except Exception:
        pass


def on_format_change(*args):
    try:
        audio = format_var.get() in ("Best Audio", "MP3")
        state = "normal" if audio else "disabled"
        for e in (artist_entry, album_entry):
            e.configure(state=state, fg_color=INPUT if audio else DISABLED_BG,
                        text_color=FG if audio else FG_MUTED, border_color=BORDER)
        for b in (artist_registry_btn, album_registry_btn):
            b.configure(state=state)
        if audio:
            res_group.pack_forget()
            resolution_var.set("4320p (8K)")
        else:
            res_group.pack(side=tk.LEFT, after=format_seg)
        format_hint.configure(text=FORMAT_HINTS.get(format_var.get(), ""))
        update_layout_hint()
    except Exception as e:
        print(f"on_format_change error: {e}")


def setup_styles(root_widget):
    style = ttk.Style(root_widget)
    try:
        themes = style.theme_names()
        for t in ("vista", "winnative", "xpnative", "clam"):
            if t in themes:
                style.theme_use(t)
                break
    except Exception:
        pass


# ============================================================
# BOOT
# ============================================================
print(f"Novaload {APP_VERSION} starting...")
try:
    sys.stdout.flush()
except Exception:
    pass

try:
    root = ctk.CTk()
except Exception as e:
    _log_traceback()
    try:
        messagebox.showerror("Startup Error", f"Cannot create window: {e}")
    except Exception:
        pass
    sys.exit(1)


# Main-thread pump for callbacks queued by worker threads
def _pump_ui_queue():
    try:
        while True:
            widget, ms, func, args = _UI_QUEUE.get_nowait()
            try:
                if widget.winfo_exists():
                    _ORIG_AFTER(widget, ms, func, *args)
            except Exception:
                pass
    except queue.Empty:
        pass
    try:
        _ORIG_AFTER(root, 25, _pump_ui_queue)
    except Exception:
        pass


_ORIG_AFTER(root, 25, _pump_ui_queue)


set_global_font_preferred()
root.title("Novaload - Video Downloader")
original_title = root.title()
root.configure(fg_color=BG)
icon_path = get_icon_path()
if icon_path:
    try:
        root.iconbitmap(icon_path)
    except Exception:
        pass

root.resizable(True, True)

setup_styles(root)

print("Checking dependencies...")
try:
    sys.stdout.flush()
except Exception:
    pass
show_startup_dialog(root)
# Note: don't call root.withdraw() here. CustomTkinter remembers it and then
# never shows the window when mainloop() starts.

setup_styles(root)


url_var = tk.StringVar()
title_var = tk.StringVar()
artist_var = tk.StringVar()
album_var = tk.StringVar()
format_var = tk.StringVar(value="Best Audio")
resolution_var = tk.StringVar(value="4320p (8K)")
path_var = tk.StringVar(value=load_last_folder())
status_var = tk.StringVar(value="")
jellyfin_var = tk.BooleanVar(value=load_setting("jellyfin_layout", "1") == "1")
jellyfin_var.trace_add("write", lambda *a: save_setting(
    "jellyfin_layout", "1" if jellyfin_var.get() else "0"))


main_frame = ctk.CTkFrame(root, fg_color=BG, corner_radius=0)
main_frame.pack(fill=tk.BOTH, expand=True, padx=24, pady=(18, 20))


# ---------- small widget helpers ----------
def make_card(parent):
    outer = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12,
                         border_width=1, border_color=BORDER)
    outer.pack(fill="x", pady=(0, 12))
    inner = ctk.CTkFrame(outer, fg_color="transparent")
    inner.pack(fill="both", expand=True, padx=18, pady=14)
    return inner


def section_label(parent, text):
    return ctk.CTkLabel(parent, text=text.upper(), text_color=FG_MUTED,
                        font=FONT_LABEL, anchor="w")


def make_entry(parent, var):
    return ctk.CTkEntry(parent, textvariable=var, fg_color=INPUT,
                        border_color=BORDER, border_width=1, text_color=FG,
                        height=38, corner_radius=8, font=FONT)


_BUTTON_STYLES = {
    "primary":   dict(fg_color=PRIMARY, hover_color=PRIMARY_HOVER, text_color="#FFFFFF"),
    "accent":    dict(fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=FG),
    "secondary": dict(fg_color=CARD_HOVER, hover_color=ACCENT_HOVER, text_color=FG),
    "ghost":     dict(fg_color="transparent", hover_color=CARD_HOVER, text_color=FG_DIM,
                      border_width=1, border_color=BORDER),
}


def make_button(parent, text, command, kind="secondary", width=100, height=38,
                font=FONT_BTN_SMALL):
    return ctk.CTkButton(parent, text=text, command=command, width=width,
                         height=height, corner_radius=8, font=font,
                         **_BUTTON_STYLES[kind])


def update_tools_clicked():
    if _job_running[0]:
        messagebox.showwarning("Busy", "Wait for the current download to finish first.")
        return
    if _tools_updating[0]:
        set_status("Already updating tools...")
        return
    _tools_updating[0] = True
    update_tools_btn.configure(state="disabled", text="Updating…")
    set_status("Updating yt-dlp...")

    def worker():
        results, errors = [], []
        try:
            changed, text = update_ytdlp(force_download=True)
            results.append(("Updated to " if changed else "Up to date: ") + text)
        except Exception as e:
            errors.append(f"yt-dlp: {e}")
        set_status("Updating Deno...")
        try:
            results.append(update_deno())
        except Exception as e:
            errors.append(f"Deno: {e}")

        def done():
            _tools_updating[0] = False
            update_tools_btn.configure(state="normal", text="Update tools")
            if not any(e.startswith("yt-dlp") for e in errors):
                save_setting("ytdlp_last_check", str(time.time()))
            if errors:
                set_status("")
                messagebox.showwarning("Update tools",
                                       "\n".join(results + [""] + ["Problems:"] + errors))
            else:
                set_status("Tools are up to date")
                messagebox.showinfo("Update tools", "\n".join(results))
        root.after(0, done)

    threading.Thread(target=worker, daemon=True).start()


def auto_update_ytdlp():
    """Quietly keep yt-dlp current: at most one check per day."""
    try:
        last = float(load_setting("ytdlp_last_check", "0"))
    except ValueError:
        last = 0.0
    if time.time() - last < YTDLP_CHECK_INTERVAL:
        return
    if _job_running[0] or _tools_updating[0]:
        root.after(5 * 60 * 1000, auto_update_ytdlp)   # try again in 5 minutes
        return
    _tools_updating[0] = True
    update_tools_btn.configure(state="disabled")

    def worker():
        try:
            changed, text = update_ytdlp()
            root.after(0, lambda: save_setting("ytdlp_last_check", str(time.time())))
            if changed:
                set_status(f"Updated {text}")
        except Exception:
            pass   # silent; we'll try again next time the app opens

        def done():
            _tools_updating[0] = False
            update_tools_btn.configure(state="normal")
        root.after(0, done)

    threading.Thread(target=worker, daemon=True).start()


def clear_fields():
    for v in (url_var, title_var, artist_var, album_var):
        v.set("")
    set_status("Paste a YouTube link to get started")


# ---------- header ----------
header = ctk.CTkFrame(main_frame, fg_color="transparent")
header.pack(fill="x", pady=(0, 16))
title_box = ctk.CTkFrame(header, fg_color="transparent")
title_box.pack(side=tk.LEFT)
ctk.CTkLabel(title_box, text="Novaload", font=FONT_TITLE, text_color=FG,
             anchor="w").pack(anchor="w")
ctk.CTkLabel(title_box, text=f"YouTube to your music library  ·  v{APP_VERSION}",
             font=FONT_SMALL, text_color=FG_MUTED, anchor="w").pack(anchor="w")

update_tools_btn = make_button(header, "Update tools", update_tools_clicked, "ghost",
                               width=120, height=32, font=FONT_SMALL)
update_tools_btn.pack(side=tk.RIGHT, padx=(8, 0))
for _text, _cmd in (("Export", export_registry), ("Import", import_registry)):
    make_button(header, _text, _cmd, "ghost", width=80, height=32,
                font=FONT_SMALL).pack(side=tk.RIGHT, padx=(8, 0))

# ---------- source card ----------
src = make_card(main_frame)
src.grid_columnconfigure(0, weight=1)
section_label(src, "YouTube link  ·  song, video, album or playlist").grid(
    row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
url_entry = make_entry(src, url_var)
url_entry.grid(row=1, column=0, sticky="ew")
fetch_btn = make_button(src, "Fetch info", fetch_metadata_clicked, "accent", width=110)
fetch_btn.grid(row=1, column=1, padx=(8, 0))

opts = ctk.CTkFrame(src, fg_color="transparent")
opts.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))
format_seg = ctk.CTkSegmentedButton(
    opts, values=["Best Audio", "MP3", "MP4"], variable=format_var,
    height=34, font=FONT_BTN_SMALL, corner_radius=8,
    fg_color=INPUT, selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
    unselected_color=INPUT, unselected_hover_color=CARD_HOVER,
    text_color=FG, dynamic_resizing=False, width=300)
format_seg.pack(side=tk.LEFT)

res_group = ctk.CTkFrame(opts, fg_color="transparent")
ctk.CTkLabel(res_group, text="Max quality", text_color=FG_DIM,
             font=FONT_SMALL).pack(side=tk.LEFT, padx=(16, 8))
resolution_combo = RoundedOptionMenu(
    res_group,
    values=["4320p (8K)", "2160p (4K)", "1440p", "1080p",
            "720p", "480p", "360p", "240p"],
    variable=resolution_var,
    width=DROPDOWN_BTN_WIDTH, height=34,
    fg_color=INPUT, hover_color=CARD_HOVER,
    text_color=FG, font=FONT)
resolution_combo.pack(side=tk.LEFT)

format_hint = ctk.CTkLabel(opts, text="", text_color=FG_MUTED, font=FONT_SMALL)
format_hint.pack(side=tk.RIGHT)

# ---------- metadata card ----------
meta = make_card(main_frame)
meta.grid_columnconfigure((0, 1), weight=1, uniform="meta")

section_label(meta, "Title").grid(row=0, column=0, sticky="w", pady=(0, 6))
make_button(meta, "Clear all", clear_fields, "ghost", width=80, height=26,
            font=FONT_SMALL).grid(row=0, column=1, sticky="e", pady=(0, 6))
title_entry = make_entry(meta, title_var)
title_entry.grid(row=1, column=0, columnspan=2, sticky="ew")

section_label(meta, "Artist").grid(row=2, column=0, sticky="w", pady=(12, 6))
section_label(meta, "Album").grid(row=2, column=1, sticky="w", pady=(12, 6), padx=(12, 0))


def _entry_with_list(col, var, field, padx):
    cell = ctk.CTkFrame(meta, fg_color="transparent")
    cell.grid(row=3, column=col, sticky="ew", padx=padx)
    e = make_entry(cell, var)
    e.pack(side=tk.LEFT, fill="x", expand=True)
    b = make_button(cell, "☰", lambda: choose_from_registry(field, e),
                    "secondary", width=38, font=FONT)
    b.pack(side=tk.LEFT, padx=(6, 0))
    return e, b


artist_entry, artist_registry_btn = _entry_with_list(0, artist_var, "artist", (0, 0))
album_entry, album_registry_btn = _entry_with_list(1, album_var, "album", (12, 0))

ctk.CTkLabel(meta, text="Leave fields empty to use YouTube's info.  "
                        "Several artists: separate with  ;",
             text_color=FG_MUTED, font=FONT_SMALL, anchor="w").grid(
    row=4, column=0, columnspan=2, sticky="w", pady=(10, 0))

# ---------- save card ----------
save = make_card(main_frame)
save.grid_columnconfigure(0, weight=1)
section_label(save, "Save to").grid(row=0, column=0, sticky="w", pady=(0, 6))
make_entry(save, path_var).grid(row=1, column=0, sticky="ew")
make_button(save, "Browse", choose_folder, "secondary", width=90).grid(
    row=1, column=1, padx=(8, 0))
ctk.CTkSwitch(save, text="Jellyfin folders", variable=jellyfin_var,
              onvalue=True, offvalue=False,
              progress_color=ACCENT, button_color=FG, button_hover_color="#FFFFFF",
              fg_color=BORDER, text_color=FG, font=FONT_SMALL,
              switch_width=40, switch_height=20).grid(row=1, column=2, padx=(16, 0))
layout_hint = ctk.CTkLabel(save, text="", text_color=FG_MUTED, font=FONT_SMALL, anchor="w")
layout_hint.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))

# ---------- status + progress ----------
status_label = ctk.CTkLabel(main_frame, textvariable=status_var,
                            text_color=FG_DIM, font=FONT_SMALL, anchor="w")
# (status, progress and buttons are packed at the bottom further down)

progress_bar = RoundedProgressBar(
    main_frame,
    height=8,
    corner_radius=4,
    fg_color=CARD,
    progress_color=ACCENT_BRIGHT,
    border_width=0,
)
progress_bar.set(0)

# ---------- actions ----------
btn_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
# Packed from the bottom *before* the header, so they get space first:
# if the window is ever too small, the cards shrink, never the buttons.
btn_frame.pack(side=tk.BOTTOM, fill="x", pady=(18, 0), before=header)
progress_bar.pack(side=tk.BOTTOM, fill="x", before=header)
status_label.pack(side=tk.BOTTOM, fill="x", pady=(4, 6), before=header)

download_btn_main = ctk.CTkButton(btn_frame, text="Download", height=46, width=180,
                                  fg_color=PRIMARY, hover_color=PRIMARY_HOVER,
                                  text_color="#FFFFFF", corner_radius=10,
                                  font=FONT_BTN, command=download_media)
download_btn_main.pack(side=tk.LEFT)

save_btn = make_button(btn_frame, "Save to registry", add_song_to_registry,
                       "secondary", width=160, height=46)
save_btn.pack(side=tk.LEFT, padx=(10, 0))

registry_box = ctk.CTkFrame(btn_frame, fg_color="transparent")
registry_box.pack(side=tk.RIGHT, padx=(28, 0))  # gap kept even at minimum width
ctk.CTkLabel(registry_box, text="REGISTRY", text_color=FG_MUTED,
             font=FONT_LABEL).pack(side=tk.LEFT, padx=(0, 10))
best_audio_btn = make_button(registry_box, "Best Audio", lambda: view_registry("Best Audio"),
                             "ghost", width=100, height=40)
best_audio_btn.pack(side=tk.LEFT)
mp3_btn = make_button(registry_box, "MP3", lambda: view_registry("MP3"),
                      "ghost", width=64, height=40)
mp3_btn.pack(side=tk.LEFT, padx=(6, 0))
mp4_btn = make_button(registry_box, "MP4", lambda: view_registry("MP4"),
                      "ghost", width=64, height=40)
mp4_btn.pack(side=tk.LEFT, padx=(6, 0))

format_var.trace_add("write", on_format_change)
jellyfin_var.trace_add("write", update_layout_hint)
on_format_change()
status_var.set("Paste a YouTube link to get started")


def after_startup_update_check():
    def worker():
        result = check_for_app_update()
        if result:
            latest, url, notes = result
            root.after(0, lambda: show_update_dialog(root, latest, url, notes))
    threading.Thread(target=worker, daemon=True).start()


root.after(800, after_startup_update_check)
root.after(2500, auto_update_ytdlp)


# ============================================================
# RUN
# ============================================================
print("Novaload ready. Window should appear now.")
try:
    sys.stdout.flush()
except Exception:
    pass

def size_main_window():
    """Make the window exactly big enough for everything, on any screen.

    1. Measure what the content needs at the current display scaling.
    2. If that doesn't fit on the screen (small laptop at 150%...), shrink the
       whole UI a bit until it does.
    3. Restore last session's size/position if it still fits, else center it.
    4. Minimum size = content size, so nothing can ever be cut off.
    """
    root.update_idletasks()
    s = window_scale(root)
    title_bar = int(40 * s)
    ax, ay, aw, ah = work_area(None, root)

    need_w, need_h = root.winfo_reqwidth(), root.winfo_reqheight()
    if need_h + title_bar > ah or need_w > aw:
        factor = min((ah - title_bar) / need_h, aw / need_w) * 0.97
        ctk.set_widget_scaling(max(0.7, factor))
        root.update_idletasks()
        need_w, need_h = root.winfo_reqwidth(), root.winfo_reqheight()

    # A comfortable default width (wide enough for long titles), not wider
    # than 90% of the screen. Height is exactly what the content needs.
    w = min(max(need_w, int(WINDOW_WIDTH * s)), int(aw * 0.9))
    w = max(w, min(need_w, aw))
    h = min(need_h, ah - title_bar)
    x = ax + (aw - w) // 2
    y = ay + max(0, (ah - h - title_bar) // 2)

    saved = re.match(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", load_setting("window_geometry", ""))
    if saved:
        sw, sh, sx, sy = (int(v) for v in saved.groups())
        if (sw >= need_w and sh >= need_h and sw <= aw * 1.5
                and point_on_any_screen(sx + sw // 2, sy + 20)):
            w, h, x, y = sw, sh, sx, sy

    set_window_minsize(root, min(need_w, aw), min(need_h, ah - title_bar))
    set_window_rect(root, w, h, x, y)
    root.resizable(True, True)
    # CustomTkinter shows the window itself when mainloop() starts.
    root.after(200, root.lift)
    if load_setting("window_zoomed", "0") == "1":
        def _zoom():
            try:
                root.state("zoomed")
            except Exception:
                pass
        root.after(400, _zoom)  # only once the window is actually on screen


size_main_window()

_closing = [False]


def _on_close():
    if _closing[0]:
        return
    _closing[0] = True

    try:
        zoomed = root.state() == "zoomed"
        save_setting("window_zoomed", "1" if zoomed else "0")
        if not zoomed:
            save_setting("window_geometry", root.tk.call("wm", "geometry", root._w))
    except Exception:
        pass

    # Stop a running yt-dlp so it doesn't keep downloading after we exit
    _cancel_event.set()
    _kill_current()

    try:
        pending = root.tk.call('after', 'info')
        for job in pending:
            try:
                root.after_cancel(job)
            except Exception:
                pass
    except Exception:
        pass

    try:
        close_all_popups()
    except Exception:
        pass

    try:
        root.quit()
    except Exception:
        pass
    try:
        root.destroy()
    except Exception:
        pass


root.protocol("WM_DELETE_WINDOW", _on_close)

try:
    root.mainloop()
except tk.TclError:
    pass
except Exception:
    _log_traceback()
    try:
        messagebox.showerror("Runtime Error",
                             "Novaload crashed — see error.log in %APPDATA%\\Novaload.")
    except Exception:
        pass
finally:
    if not _closing[0]:
        _on_close()
