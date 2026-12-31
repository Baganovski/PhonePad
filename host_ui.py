"""Laptop window for PhonePad: QR code, phone URL, PIN, and shortcut editor."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path
from tkinter import colorchooser, font as tkfont, messagebox

from qr import make_matrix
from shortcuts import (
    BUTTON_COUNT,
    MAX_BORDER,
    MAX_LABEL,
    MAX_LABEL_LINES,
    clean_label,
    copy_layout,
    default_layout,
    empty_button,
    normalize_layout,
)

WINDOW_TITLE = "PhonePad"
APP_VERSION = "1.0.0"
APP_USER_MODEL_ID = "PhonePad.Laptop"
BG = "#000000"
TEXT = "#ffffff"
MUTED = "#a3a3a3"
ACCENT = "#ffffff"
ACCENT_PRESS = "#d4d4d4"
PANEL = "#111111"
LINE = "#2a2a2a"
TAB_IDLE = "#1a1a1a"
RECORD_DOT = "#ff3b30"
INPUT_BG = "#0a0a0a"
DISABLED_BG = "#141414"
DISABLED_FG = "#6b6b6b"
RADIUS = 14
CARD_RADIUS = 20
SW_RESTORE = 9
SW_SHOW = 5
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_SHOWWINDOW = 0x0040

MODIFIER_KEYS = {
    "Shift_L": "Shift",
    "Shift_R": "Shift",
    "Control_L": "Control",
    "Control_R": "Control",
    "Alt_L": "Alt",
    "Alt_R": "Alt",
    "Meta_L": "Win",
    "Meta_R": "Win",
    "Super_L": "Win",
    "Super_R": "Win",
    "Win_L": "Win",
    "Win_R": "Win",
}
KEYSYM_NAMES = {
    "Escape": "Escape",
    "Tab": "Tab",
    "Return": "Enter",
    "BackSpace": "Backspace",
    "space": "Space",
    "Delete": "Delete",
    "Insert": "Insert",
    "Home": "Home",
    "End": "End",
    "Prior": "PageUp",
    "Next": "PageDown",
    "Left": "ArrowLeft",
    "Up": "ArrowUp",
    "Right": "ArrowRight",
    "Down": "ArrowDown",
    "Print": "PrintScreen",
    "Snapshot": "PrintScreen",
    "minus": "Minus",
    "plus": "Plus",
    "equal": "Plus",
    "period": "Period",
    "slash": "Slash",
    "comma": "Comma",
    "semicolon": "Semicolon",
    "apostrophe": "Quote",
    "bracketleft": "BracketLeft",
    "bracketright": "BracketRight",
    "backslash": "Backslash",
    "grave": "Grave",
}
for _index in range(1, 13):
    KEYSYM_NAMES[f"F{_index}"] = f"F{_index}"

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
user32.FindWindowW.restype = wintypes.HWND
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
user32.ShowWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.IsIconic.argtypes = (wintypes.HWND,)
user32.IsIconic.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = (wintypes.HWND,)
user32.BringWindowToTop.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = (
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
)
user32.SetWindowPos.restype = wintypes.BOOL
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetParent.argtypes = (wintypes.HWND,)
user32.GetParent.restype = wintypes.HWND
user32.LoadImageW.argtypes = (
    wintypes.HINSTANCE,
    wintypes.LPCWSTR,
    wintypes.UINT,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
)
user32.LoadImageW.restype = wintypes.HANDLE
user32.SendMessageW.argtypes = (
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    ctypes.c_void_p,
)
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.GetDpiForWindow.argtypes = (wintypes.HWND,)
user32.GetDpiForWindow.restype = wintypes.UINT
user32.GetDpiForSystem.restype = wintypes.UINT
user32.GetSystemMetricsForDpi.argtypes = (ctypes.c_int, wintypes.UINT)
user32.GetSystemMetricsForDpi.restype = ctypes.c_int
user32.DestroyIcon.argtypes = (wintypes.HICON,)
user32.DestroyIcon.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
user32.GetSystemMetrics.restype = ctypes.c_int

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
WM_SETICON = 0x0080
ICON_SMALL = 0
ICON_BIG = 1
SM_CXICON = 11
SM_CYICON = 12
SM_CXSMICON = 49
SM_CYSMICON = 50

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            user32.SetProcessDPIAware()
        except AttributeError:
            pass


def set_app_user_model_id() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except (AttributeError, OSError):
        pass


def _window_hwnd(root: tk.Tk) -> int:
    root.update_idletasks()
    hwnd = int(root.winfo_id())
    if sys.platform != "win32":
        return hwnd
    parent = user32.GetParent(hwnd)
    return int(parent or hwnd)


def _window_dpi(hwnd: int) -> int:
    try:
        dpi = int(user32.GetDpiForWindow(hwnd))
        if dpi:
            return dpi
    except (AttributeError, OSError, ValueError):
        pass
    try:
        dpi = int(user32.GetDpiForSystem())
        if dpi:
            return dpi
    except (AttributeError, OSError, ValueError):
        pass
    return 96


def _system_metric(metric: int, dpi: int) -> int:
    try:
        value = int(user32.GetSystemMetricsForDpi(metric, dpi))
        if value:
            return value
    except (AttributeError, OSError, ValueError):
        pass
    return int(user32.GetSystemMetrics(metric) or 0)


def _load_icon_handle(icon_path: Path, width: int, height: int) -> int | None:
    if width <= 0 or height <= 0:
        return None
    handle = user32.LoadImageW(
        None,
        str(icon_path),
        IMAGE_ICON,
        width,
        height,
        LR_LOADFROMFILE,
    )
    return int(handle) if handle else None


def apply_window_icon(root: tk.Tk, icon_path: Path) -> list[int] | tk.PhotoImage | None:
    if icon_path.is_file():
        try:
            root.iconbitmap(default=str(icon_path))
        except tk.TclError:
            pass
    if sys.platform == "win32" and icon_path.is_file():
        hwnd = _window_hwnd(root)
        dpi = _window_dpi(hwnd)
        small_w = _system_metric(SM_CXSMICON, dpi) or 16
        small_h = _system_metric(SM_CYSMICON, dpi) or 16
        # Taskbar and Alt-Tab stay sharp when Windows scales down from 256.
        big_w = 256
        big_h = 256
        handles: list[int] = []
        small = _load_icon_handle(icon_path, small_w, small_h)
        big = _load_icon_handle(icon_path, big_w, big_h)
        if big is None:
            big = _load_icon_handle(
                icon_path,
                _system_metric(SM_CXICON, dpi) or 32,
                _system_metric(SM_CYICON, dpi) or 32,
            )
        if small:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, small)
            handles.append(small)
        if big:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, big)
            handles.append(big)
        previous = getattr(root, "_phonepad_icons", [])
        root._phonepad_icons = handles
        for handle in previous:
            if handle not in handles:
                user32.DestroyIcon(handle)
        if handles:
            return handles
    png_path = icon_path.with_name("icon.png")
    if not png_path.is_file():
        return None
    try:
        image = tk.PhotoImage(file=str(png_path))
    except tk.TclError:
        return None
    try:
        root.iconphoto(True, image)
    except tk.TclError:
        return None
    return image


def show_error(message: str) -> None:
    enable_dpi_awareness()
    set_app_user_model_id()
    root = tk.Tk()
    root.withdraw()
    root.title(WINDOW_TITLE)
    apply_window_icon(root, Path(__file__).resolve().parent / "icon.ico")
    messagebox.showerror(WINDOW_TITLE, message, parent=root)
    root.destroy()


def focus_existing_window() -> bool:
    hwnd = user32.FindWindowW(None, WINDOW_TITLE)
    if not hwnd:
        return False
    user32.ShowWindow(hwnd, SW_RESTORE if user32.IsIconic(hwnd) else SW_SHOW)
    flags = SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags)
    user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, flags)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    return True


def draw_qr(canvas: tk.Canvas, url: str, scale: int, border: int = 4) -> int:
    matrix = make_matrix(url)
    size = len(matrix)
    dim = (size + border * 2) * scale
    canvas.delete("all")
    canvas.configure(width=dim, height=dim)
    canvas.create_rectangle(0, 0, dim, dim, fill="#ffffff", outline="")
    for row, values in enumerate(matrix):
        for col, dark in enumerate(values):
            if not dark:
                continue
            x = (col + border) * scale
            y = (row + border) * scale
            canvas.create_rectangle(x, y, x + scale, y + scale, fill="#000000", outline="")
    return dim


KEY_LABELS = {
    "Control": "Ctrl",
    "Escape": "Esc",
    "ArrowUp": "Up",
    "ArrowDown": "Down",
    "ArrowLeft": "Left",
    "ArrowRight": "Right",
    "PrintScreen": "Print",
    "PageUp": "PgUp",
    "PageDown": "PgDn",
    "Delete": "Del",
    "Insert": "Ins",
    "Backspace": "Backspace",
    "VolumeMute": "Mute",
    "VolumeDown": "Vol-",
    "VolumeUp": "Vol+",
    "BrightnessDown": "Brt-",
    "BrightnessUp": "Brt+",
}

PICKER_KEYS = (
    ("Escape", "Escape"),
    ("Volume mute", "VolumeMute"),
    ("Volume down", "VolumeDown"),
    ("Volume up", "VolumeUp"),
    ("Brightness down", "BrightnessDown"),
    ("Brightness up", "BrightnessUp"),
    ("Print screen", "PrintScreen"),
)


def short_key_name(name: str) -> str:
    text = str(name or "")
    if len(text) == 1:
        return text.upper()
    return KEY_LABELS.get(text, text)


def action_summary(action: dict) -> str:
    kind = action.get("type")
    if kind == "switch_window":
        return "Change window"
    if kind == "key":
        return str(action.get("key", ""))
    if kind == "combo":
        keys = action.get("keys") or []
        return " + ".join(short_key_name(str(key)) for key in keys)
    return "No shortcut"


def auto_button_label(action: dict) -> str:
    kind = action.get("type")
    if kind == "switch_window":
        return "Change window"
    if kind == "key":
        return short_key_name(str(action.get("key", "")))[:MAX_LABEL]
    if kind == "combo":
        keys = action.get("keys") or []
        return "+".join(short_key_name(str(key)) for key in keys)[:MAX_LABEL]
    return ""


def key_name_from_event(event: tk.Event) -> str | None:
    keysym = str(event.keysym)
    if keysym in MODIFIER_KEYS:
        return None
    if keysym in KEYSYM_NAMES:
        return KEYSYM_NAMES[keysym]
    if len(keysym) == 1:
        char = keysym
        if char.isalpha():
            return char.lower()
        if char.isdigit():
            return char
        mapped = KEYSYM_NAMES.get(char)
        if mapped:
            return mapped
        if char == "-":
            return "Minus"
        if char in {"+", "="}:
            return "Plus"
        if char == ".":
            return "Period"
        if char == "/":
            return "Slash"
        if char == ",":
            return "Comma"
        if char == ";":
            return "Semicolon"
        if char == "'":
            return "Quote"
        if char == "[":
            return "BracketLeft"
        if char == "]":
            return "BracketRight"
        if char == "\\":
            return "Backslash"
        if char == "`":
            return "Grave"
    return None


def key_is_down(vk: int) -> bool:
    if sys.platform != "win32":
        return False
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def modifiers_from_event(event: tk.Event, held: set[str]) -> list[str]:
    found: list[str] = []
    state = int(getattr(event, "state", 0) or 0)
    # On Windows, Tk uses 0x0008 for NumLock, not the Windows key.
    checks = (
        ("Control", 0x0004, VK_CONTROL),
        ("Shift", 0x0001, VK_SHIFT),
        ("Alt", 0x20000, VK_MENU),
    )
    for name, mask, vk in checks:
        if name in held or state & mask or key_is_down(vk):
            found.append(name)
    if "Win" in held or key_is_down(VK_LWIN) or key_is_down(VK_RWIN):
        found.append("Win")
    return found


def hex_rgb(color: str) -> tuple[int, int, int]:
    value = color.lstrip("#")
    if len(value) != 6:
        return (255, 255, 255)
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_hex(red: int, green: int, blue: int) -> str:
    return f"#{max(0, min(255, red)):02x}{max(0, min(255, green)):02x}{max(0, min(255, blue)):02x}"


def mix_color(color: str, other: str, amount: float) -> str:
    r1, g1, b1 = hex_rgb(color)
    r2, g2, b2 = hex_rgb(other)
    return rgb_hex(
        int(r1 + (r2 - r1) * amount),
        int(g1 + (g2 - g1) * amount),
        int(b1 + (b2 - b1) * amount),
    )


def brighten(color: str, amount: float = 0.12) -> str:
    return mix_color(color, "#ffffff", amount)


def contrast_text(color: str) -> str:
    red, green, blue = hex_rgb(color)
    luminance = (0.299 * red + 0.587 * green + 0.114 * blue) / 255
    return "#000000" if luminance > 0.62 else "#ffffff"


def draw_round_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    **kwargs: object,
) -> int:
    radius = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + radius,
        y1,
        x2 - radius,
        y1,
        x2,
        y1,
        x2,
        y1 + radius,
        x2,
        y2 - radius,
        x2,
        y2,
        x2 - radius,
        y2,
        x1 + radius,
        y2,
        x1,
        y2,
        x1,
        y2 - radius,
        x1,
        y1 + radius,
        x1,
        y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


MIN_LABEL_SIZE = 8
PIN_FONT_MAX = 64
PIN_FONT_MIN = 22
PIN_PAD_X = 20
PIN_PAD_Y = 8
PIN_FIELD_HEIGHT = 148
SWATCH_SIZE = 28
EDITOR_HEIGHT = 60
EDITOR_ROW_HEIGHT = 92
EDITOR_FONT = ("Segoe UI", 13)
EDITOR_FONT_BOLD = ("Segoe UI", 13, "bold")
STEP_WIDTH = 60


def preview_label_style(item: dict) -> tuple[int, bool]:
    action = item.get("action") or {}
    label = str(item.get("label") or "")
    if action.get("type") == "key" and str(action.get("key") or "").startswith("Arrow") and len(label) <= 2:
        return 22, False
    if action.get("type") == "key" and action.get("key") == "Backspace" and len(label) <= 2:
        return 18, False
    return 14, "\n" in label


def wrap_label_lines(text: str, font: tkfont.Font, max_width: int) -> list[str]:
    if max_width <= 0:
        return [text]
    wrapped: list[str] = []
    for paragraph in text.splitlines() or [text]:
        words = paragraph.split()
        if not words:
            wrapped.append(paragraph)
            continue
        lines: list[str] = []
        current = words[0]
        for word in words[1:]:
            trial = f"{current} {word}"
            if font.measure(trial) <= max_width:
                current = trial
                continue
            lines.append(current)
            current = word
        lines.append(current)
        for line in lines:
            if font.measure(line) <= max_width:
                wrapped.append(line)
                continue
            chunk = ""
            for char in line:
                trial = chunk + char
                if chunk and font.measure(trial) > max_width:
                    wrapped.append(chunk)
                    chunk = char
                else:
                    chunk = trial
            if chunk:
                wrapped.append(chunk)
    return wrapped or [text]


def fitted_label_font(
    text: str,
    family: str,
    size: int,
    weight: str,
    max_width: int,
    max_height: int,
    wrap: bool,
    allow_wrap: bool = True,
) -> tuple[tuple, bool, str]:
    display = text
    use_wrap = wrap
    current = max(MIN_LABEL_SIZE, int(size))
    while current >= MIN_LABEL_SIZE:
        font = tkfont.Font(family=family, size=current, weight=weight)
        lines = wrap_label_lines(text, font, max_width) if use_wrap else [text]
        width = max((font.measure(line) for line in lines), default=0)
        height = font.metrics("linespace") * max(1, len(lines))
        if width <= max_width and height <= max_height:
            display = "\n".join(lines) if use_wrap else text
            return (family, current, weight), use_wrap, display
        current -= 1
    if not use_wrap and allow_wrap:
        return fitted_label_font(text, family, size, weight, max_width, max_height, True, True)
    if use_wrap:
        font = tkfont.Font(family=family, size=MIN_LABEL_SIZE, weight=weight)
        lines = wrap_label_lines(text, font, max_width)
        return (family, MIN_LABEL_SIZE, weight), True, "\n".join(lines)
    return (family, MIN_LABEL_SIZE, weight), False, text


class PhoneButton(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        text: str = "",
        command: Callable[[], None] | None = None,
        *,
        bg: str = TAB_IDLE,
        fg: str = TEXT,
        radius: int = RADIUS,
        height: int = 44,
        width: int = 120,
        font: tuple = ("Segoe UI", 12, "bold"),
        wrap: bool = False,
        fit: bool = False,
        fit_wrap: bool = True,
        border_width: int = 0,
        border_color: str = "transparent",
        selected: bool = False,
        canvas_bg: str = BG,
        stretch: bool = True,
        dot: str = "",
    ) -> None:
        self._ready = False
        self._text = text
        self._command = command
        self._fill = bg
        self._fg = fg
        self._radius = radius
        self._font = font
        self._wrap = wrap
        self._fit = fit
        self._fit_wrap = fit_wrap
        self._border_width = border_width
        self._border_color = border_color
        self._selected = selected
        self._canvas_bg = canvas_bg
        self._stretch = stretch
        self._dot = dot
        self._state = "normal"
        self._pressed = False
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=canvas_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._ready = True
        self.bind("<Configure>", self._redraw)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Leave>", self._on_leave)

    def configure(self, cnf: object = None, **kwargs: object) -> object:  # type: ignore[override]
        if not getattr(self, "_ready", False):
            return super().configure(cnf, **kwargs)
        if isinstance(cnf, str) and not kwargs:
            return super().configure(cnf)
        options = dict(cnf or {})
        options.update(kwargs)
        redraw = False
        mapping = {
            "text": "_text",
            "command": "_command",
            "bg": "_fill",
            "fg": "_fg",
            "font": "_font",
            "wrap": "_wrap",
            "fit": "_fit",
            "fit_wrap": "_fit_wrap",
            "fitWrap": "_fit_wrap",
            "radius": "_radius",
            "borderWidth": "_border_width",
            "border_width": "_border_width",
            "borderColor": "_border_color",
            "border_color": "_border_color",
            "selected": "_selected",
            "state": "_state",
            "dot": "_dot",
        }
        canvas_options: dict[str, object] = {}
        for key, value in options.items():
            attr = mapping.get(key)
            if attr is None:
                canvas_options[key] = value
                continue
            setattr(self, attr, value)
            redraw = True
        result = super().configure(**canvas_options) if canvas_options else None
        if redraw:
            self._redraw()
        return result

    config = configure

    def _on_press(self, _event: tk.Event) -> None:
        if self._state == "disabled":
            return
        self._pressed = True
        self._redraw()

    def _on_release(self, event: tk.Event) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if not was_pressed or self._state == "disabled" or self._command is None:
            return
        if 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self._command()

    def _on_leave(self, _event: tk.Event) -> None:
        if self._pressed:
            self._pressed = False
            self._redraw()

    def _redraw(self, _event: tk.Event | None = None) -> None:
        width = max(self.winfo_width(), int(self.cget("width")), 2)
        height = max(self.winfo_height(), int(self.cget("height")), 2)
        self.delete("all")
        disabled = self._state == "disabled"
        fill = DISABLED_BG if disabled else self._fill
        fg = DISABLED_FG if disabled else self._fg
        if self._pressed and not disabled:
            fill = ACCENT_PRESS if fill.lower() == ACCENT.lower() else brighten(fill)
            if fill.lower() == ACCENT_PRESS.lower() and self._fill.lower() == ACCENT.lower():
                fg = "#000000"
        inset = 4 if self._selected else 1
        if self._selected:
            draw_round_rect(
                self,
                1,
                1,
                width - 1,
                height - 1,
                self._radius + 3,
                fill=BG,
                outline=TEXT,
                width=2,
            )
        x1, y1, x2, y2 = inset, inset, width - inset, height - inset
        border = 0 if disabled else max(0, int(self._border_width))
        border_color = self._border_color if self._border_color not in {"", "transparent"} else fill
        if border > 0:
            draw_round_rect(self, x1, y1, x2, y2, self._radius, fill=border_color, outline="")
            inner = min(border, max(1, int((x2 - x1) / 4)), max(1, int((y2 - y1) / 4)))
            draw_round_rect(
                self,
                x1 + inner,
                y1 + inner,
                x2 - inner,
                y2 - inner,
                max(2, self._radius - inner),
                fill=fill,
                outline="",
            )
        else:
            draw_round_rect(self, x1, y1, x2, y2, self._radius, fill=fill, outline="")
        text = self._text
        font = self._font
        wrap = self._wrap
        dot_size = max(10, int((y2 - y1) * 0.22)) if self._dot else 0
        max_width = max(12, int(x2 - x1 - 14 - (border * 2 if border > 0 else 0) - (dot_size * 2 if dot_size else 0)))
        max_height = max(12, int(y2 - y1 - 10 - (border * 2 if border > 0 else 0)))
        family = "Segoe UI"
        size = 12
        weight = "bold"
        if isinstance(self._font, tuple) and self._font:
            family = str(self._font[0])
            if len(self._font) > 1:
                size = int(self._font[1])
            if len(self._font) > 2:
                weight = str(self._font[2])
        if self._fit and text.strip():
            font, wrap, text = fitted_label_font(
                text,
                family,
                size,
                weight,
                max_width,
                max_height,
                self._wrap,
                self._fit_wrap,
            )
            size = int(font[1]) if isinstance(font, tuple) and len(font) > 1 else size
        wrap_width = max(20, max_width) if wrap else 0
        text_id = self.create_text(
            width / 2,
            (y1 + y2) / 2,
            text=text,
            fill=fg,
            font=font,
            width=wrap_width,
            justify="center",
        )
        if self._fit and str(self._text).strip():
            while size > MIN_LABEL_SIZE:
                bbox = self.bbox(text_id)
                if (
                    bbox
                    and bbox[0] >= x1 + 4
                    and bbox[2] <= x2 - 4
                    and bbox[1] >= y1 + 2
                    and bbox[3] <= y2 - 2
                ):
                    break
                size -= 1
                font = (family, size, weight)
                self.delete(text_id)
                text_id = self.create_text(
                    width / 2,
                    (y1 + y2) / 2,
                    text=text,
                    fill=fg,
                    font=font,
                    width=wrap_width,
                    justify="center",
                )
        if self._dot and dot_size:
            bbox = self.bbox(text_id)
            gap = max(6, int(dot_size * 0.4))
            text_left = bbox[0] if bbox else width / 2
            dot_x = max(x1 + 8, text_left - gap - dot_size)
            dot_y = (y1 + y2) / 2
            self.create_oval(
                dot_x,
                dot_y - dot_size / 2,
                dot_x + dot_size,
                dot_y + dot_size / 2,
                fill=DISABLED_FG if disabled else self._dot,
                outline="",
            )


class PhoneCard(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        *,
        fill: str = PANEL,
        outline: str = LINE,
        radius: int = CARD_RADIUS,
        pad: int = 22,
        canvas_bg: str = BG,
    ) -> None:
        super().__init__(parent, bg=canvas_bg)
        self._fill = fill
        self._outline = outline
        self._radius = radius
        self._pad = pad
        self._canvas_bg = canvas_bg
        self.canvas = tk.Canvas(self, bg=canvas_bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=fill)
        self._window = self.canvas.create_window(pad, pad, window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", self._redraw)

    def _redraw(self, _event: tk.Event | None = None) -> None:
        width = max(self.canvas.winfo_width(), 2)
        height = max(self.canvas.winfo_height(), 2)
        self.canvas.delete("card")
        draw_round_rect(
            self.canvas,
            1,
            1,
            width - 1,
            height - 1,
            self._radius,
            fill=self._fill,
            outline=self._outline,
            width=1,
            tags="card",
        )
        self.canvas.tag_lower("card")
        inner_w = max(1, width - self._pad * 2)
        inner_h = max(1, height - self._pad * 2)
        self.canvas.coords(self._window, self._pad, self._pad)
        self.canvas.itemconfigure(self._window, width=inner_w, height=inner_h)


class PhoneField(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        *,
        height: int = 44,
        canvas_bg: str = BG,
        align: str = "w",
    ) -> None:
        super().__init__(parent, bg=canvas_bg, height=height)
        self.pack_propagate(False)
        self.grid_propagate(False)
        self._canvas_bg = canvas_bg
        self._align = align
        self.canvas = tk.Canvas(self, bg=canvas_bg, highlightthickness=0, bd=0, height=height)
        self.canvas.pack(fill="both", expand=True)
        self.widget: tk.Misc | None = None
        self._window: int | None = None
        self.canvas.bind("<Configure>", self._redraw)

    def attach(self, widget: tk.Misc) -> tk.Misc:
        self.widget = widget
        anchor = "center" if self._align == "center" else "nw"
        self._window = self.canvas.create_window(14, 8, window=widget, anchor=anchor)
        self._redraw()
        return widget

    def _redraw(self, _event: tk.Event | None = None) -> None:
        width = max(self.canvas.winfo_width(), 2)
        height = max(self.canvas.winfo_height(), 2)
        self.canvas.delete("field")
        draw_round_rect(
            self.canvas,
            1,
            1,
            width - 1,
            height - 1,
            RADIUS,
            fill=INPUT_BG,
            outline=LINE,
            width=1,
            tags="field",
        )
        self.canvas.tag_lower("field")
        if self._window is None:
            return
        inner_w = max(1, width - 28)
        inner_h = max(1, height - 16)
        if self._align == "center":
            self.canvas.coords(self._window, width / 2, height / 2)
            self.canvas.itemconfigure(
                self._window,
                width=inner_w,
                height=inner_h,
                anchor="center",
            )
            return
        self.canvas.coords(self._window, 14, 8)
        self.canvas.itemconfigure(
            self._window,
            width=inner_w,
            height=inner_h,
            anchor="nw",
        )


class HostWindow:
    def __init__(
        self,
        pin: str,
        url: str,
        icon_path: Path,
        shortcuts: dict | None = None,
        on_shortcuts_saved: Callable[[dict], None] | None = None,
    ) -> None:
        enable_dpi_awareness()
        set_app_user_model_id()
        self.url = url
        self.qr_scale = 0
        self.on_shortcuts_saved = on_shortcuts_saved
        self.layout = copy_layout(shortcuts or default_layout())
        self.slot_index = 0
        self.recording = False
        self.held_modifiers: set[str] = set()
        self._editor_ready = False
        self.root = tk.Tk()
        self.root.title(WINDOW_TITLE)
        self.root.configure(bg=BG)
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        width = min(1180, max(980, screen_w - 200))
        height = min(980, max(860, screen_h - 140))
        self.root.minsize(1000, 900)
        self.root.geometry(f"{width}x{height}")
        self._window_icon = apply_window_icon(self.root, icon_path)

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        tabs = tk.Frame(self.root, bg=PANEL, highlightthickness=0)
        tabs.grid(row=0, column=0, sticky="ew")
        tab_inner = tk.Frame(tabs, bg=PANEL)
        tab_inner.pack(pady=12)
        tab_font = tkfont.Font(root=self.root, family="Segoe UI", size=13, weight="bold")
        scale = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        tab_width = max(tab_font.measure("Connect"), tab_font.measure("Shortcuts")) + int(56 * scale)
        tab_height = 60
        connect_holder = tk.Frame(tab_inner, bg=PANEL, width=tab_width, height=tab_height)
        connect_holder.pack_propagate(False)
        connect_holder.pack(side="left")
        self.connect_tab = PhoneButton(
            connect_holder,
            text="Connect",
            command=lambda: self._show_tab("connect"),
            bg=ACCENT,
            fg="#000000",
            width=tab_width,
            height=tab_height,
            canvas_bg=PANEL,
            font=("Segoe UI", 13, "bold"),
        )
        self.connect_tab.pack(fill="both", expand=True)
        shortcuts_holder = tk.Frame(tab_inner, bg=PANEL, width=tab_width, height=tab_height)
        shortcuts_holder.pack_propagate(False)
        shortcuts_holder.pack(side="left", padx=(10, 0))
        self.shortcuts_tab = PhoneButton(
            shortcuts_holder,
            text="Shortcuts",
            command=lambda: self._show_tab("shortcuts"),
            bg=TAB_IDLE,
            fg=TEXT,
            width=tab_width,
            height=tab_height,
            canvas_bg=PANEL,
            font=("Segoe UI", 13, "bold"),
        )
        self.shortcuts_tab.pack(fill="both", expand=True)
        tk.Frame(tabs, bg=LINE, height=1).pack(fill="x", side="bottom")

        self.connect_page = tk.Frame(self.root, bg=BG)
        self.connect_page.grid(row=1, column=0, sticky="nsew")
        self.connect_page.columnconfigure(0, weight=2)
        self.connect_page.columnconfigure(1, weight=3)
        self.connect_page.rowconfigure(0, weight=1)
        self.connect_page.rowconfigure(1, weight=0)

        info_card = PhoneCard(self.connect_page, pad=22)
        self.info_card = info_card
        info_card.grid(row=0, column=0, sticky="nsew", padx=(20, 10), pady=(16, 8))
        info = info_card.inner
        info.columnconfigure(0, weight=1)
        info.rowconfigure(0, weight=1)
        info.rowconfigure(7, weight=1)

        tk.Label(
            info,
            text="PHONEPAD",
            bg=PANEL,
            fg=ACCENT,
            font=("Segoe UI", 12),
        ).grid(row=1, column=0, pady=(0, 10))
        self.info_title = tk.Label(
            info,
            text="Use your phone as the trackpad",
            bg=PANEL,
            fg=TEXT,
            font=("Segoe UI", 22, "bold"),
            wraplength=360,
            justify="center",
        )
        self.info_title.grid(row=2, column=0)
        self.info_scan = tk.Label(
            info,
            text="Scan this QR code with the phone camera, open the page, then enter the PIN.",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 12),
            wraplength=340,
            justify="center",
        )
        self.info_scan.grid(row=3, column=0, pady=(12, 12))

        self.info_secure = tk.Label(
            info,
            text="Chrome may say the page is not secure because PhonePad uses HTTP on your home Wi-Fi.",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 11),
            wraplength=340,
            justify="center",
        )
        self.info_secure.grid(row=4, column=0, pady=(0, 10))

        self.info_close = tk.Label(
            info,
            text="Close this window to stop PhonePad. Allow Python if Windows Firewall asks.",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 11),
            wraplength=340,
            justify="center",
        )
        self.info_close.grid(row=5, column=0)
        self.info_wifi = tk.Label(
            info,
            text="Use only on your home Wi-Fi, and close PhonePad when you have finished.",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 11),
            wraplength=340,
            justify="center",
        )
        self.info_wifi.grid(row=6, column=0, pady=(10, 0))
        info.bind("<Configure>", self._fit_info_wrap, add="+")

        scan_card = PhoneCard(self.connect_page, pad=18)
        scan_card.grid(row=0, column=1, sticky="nsew", padx=(10, 20), pady=(16, 8))
        scan = scan_card.inner
        self.scan = scan
        scan.columnconfigure(0, weight=1)
        scan.rowconfigure(0, weight=1)
        scan.rowconfigure(1, weight=0)
        scan.rowconfigure(2, weight=0)
        scan.rowconfigure(3, weight=0)
        scan.rowconfigure(4, weight=1)
        scan.bind("<Configure>", self._on_scan_resize)

        self.qr_canvas = tk.Canvas(
            scan,
            bg="#ffffff",
            bd=0,
            highlightthickness=0,
            width=280,
            height=280,
        )
        self.qr_canvas.grid(row=1, column=0)

        pin_wrap = tk.Frame(scan, bg=PANEL)
        self.pin_wrap = pin_wrap
        pin_wrap.grid(row=2, column=0, sticky="ew", pady=(18, 0))
        pin_wrap.columnconfigure(0, weight=1)
        self.pin_field = PhoneField(pin_wrap, height=PIN_FIELD_HEIGHT, canvas_bg=PANEL, align="center")
        self.pin_field.grid(row=0, column=0, sticky="ew")
        spaced_pin = " ".join(pin)
        self.pin_label = tk.Label(
            self.pin_field.canvas,
            text=spaced_pin,
            bg=INPUT_BG,
            fg=TEXT,
            font=("Segoe UI", PIN_FONT_MAX, "bold"),
            anchor="center",
            justify="center",
        )
        self.pin_field.attach(self.pin_label)
        self.pin_field.canvas.bind("<Configure>", self._fit_pin, add="+")

        self.url_label = tk.Label(
            scan,
            text=url,
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 13, "bold"),
            wraplength=0,
            justify="center",
        )
        self.url_label.grid(row=3, column=0, pady=(14, 0))
        self.url_font_size = 13

        self.info_footer = tk.Frame(self.connect_page, bg=BG)
        self.info_footer.grid(row=1, column=0, columnspan=2, pady=(0, 12))
        self.info_version = tk.Label(
            self.info_footer,
            text=f"Version {APP_VERSION}",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 10),
        )
        self.info_version.pack(side="left")
        self.info_license = tk.Label(
            self.info_footer,
            text="MIT License",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 10),
        )
        self.info_license.pack(side="left", padx=(32, 0))

        self.shortcuts_page = tk.Frame(self.root, bg=BG)
        self.shortcuts_page.grid(row=1, column=0, sticky="nsew")
        self._build_editor()

        self.root.bind("<Configure>", self._on_resize)
        self.root.bind("<KeyPress>", self._on_key_press)
        self.root.bind("<KeyRelease>", self._on_key_release)
        self.root.bind_all("<Button-1>", self._on_click_away, add="+")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(50, self._draw_qr)
        self._refresh_editor()
        self._editor_ready = True
        self._show_tab("connect")

    def _build_editor(self) -> None:
        page = self.shortcuts_page
        page.columnconfigure(0, weight=1)
        page.rowconfigure(0, weight=1, minsize=340)
        page.rowconfigure(1, weight=0)

        preview_wrap = tk.Frame(page, bg=BG)
        preview_wrap.grid(row=0, column=0, sticky="nsew", padx=20, pady=(16, 8))
        preview_wrap.columnconfigure(0, weight=1)
        preview_wrap.rowconfigure(1, weight=1)
        tk.Label(
            preview_wrap,
            text="Phone shortcut buttons",
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 13, "bold"),
        ).grid(row=0, column=0, sticky="w")
        preview_card = PhoneCard(preview_wrap, pad=12, radius=CARD_RADIUS)
        preview_card.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        preview = preview_card.inner
        self.preview_inner = preview
        for col in range(5):
            preview.columnconfigure(col, weight=1, uniform="keys")
        for row in range(2):
            preview.rowconfigure(row, weight=1, uniform="keys")
        self.preview_buttons: list[PhoneButton] = []
        self.preview_holders: list[tk.Frame] = []
        for slot in range(BUTTON_COUNT):
            holder = tk.Frame(preview, bg=PANEL, width=80, height=88)
            holder.grid(row=slot // 5, column=slot % 5, sticky="nsew", padx=3, pady=3)
            holder.grid_propagate(False)
            holder.pack_propagate(False)
            button = PhoneButton(
                holder,
                text="",
                command=lambda index=slot: self._select_slot(index),
                bg=TAB_IDLE,
                fg=TEXT,
                width=1,
                height=1,
                canvas_bg=PANEL,
                font=("Segoe UI Symbol", 14, "bold"),
                fit=True,
            )
            button.pack(fill="both", expand=True)
            self.preview_holders.append(holder)
            self.preview_buttons.append(button)
        preview.bind("<Configure>", self._resize_preview_keys)

        props_card = PhoneCard(page, pad=16, radius=CARD_RADIUS)
        props_card.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 16))
        props = props_card.inner
        for col in range(4):
            props.columnconfigure(col, weight=1)
        tk.Label(props, text="Selected button", bg=PANEL, fg=TEXT, font=("Segoe UI", 13, "bold")).grid(
            row=0, column=0, columnspan=4, sticky="w"
        )

        tk.Label(props, text="Label", bg=PANEL, fg=MUTED, font=("Segoe UI", 11)).grid(
            row=1, column=0, sticky="w", pady=(10, 4)
        )
        label_host = tk.Frame(props, bg=PANEL)
        label_host.grid(row=2, column=0, sticky="ew", padx=(0, 10))
        self.label_field = PhoneField(label_host, height=EDITOR_ROW_HEIGHT, canvas_bg=PANEL)
        self.label_field.pack(fill="x")
        self.label_entry = tk.Text(
            self.label_field.canvas,
            bg=INPUT_BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=0,
            bd=0,
            font=EDITOR_FONT,
            wrap="none",
            height=2,
            undo=False,
        )
        self.label_field.attach(self.label_entry)
        self.label_entry.bind("<FocusOut>", self._on_label_commit)
        self.label_entry.bind("<Return>", self._on_label_return)
        self.label_entry.bind("<KeyRelease>", self._limit_label_lines)

        tk.Label(props, text="Shortcut", bg=PANEL, fg=MUTED, font=("Segoe UI", 11)).grid(
            row=1, column=1, sticky="w", pady=(10, 4)
        )
        action_host = tk.Frame(props, bg=PANEL)
        action_host.grid(row=2, column=1, sticky="ew", padx=(0, 10))
        self.action_field = PhoneField(action_host, height=EDITOR_ROW_HEIGHT, canvas_bg=PANEL)
        self.action_field.pack(fill="x")
        self.action_label = tk.Label(
            self.action_field.canvas,
            text="",
            bg=INPUT_BG,
            fg=TEXT,
            font=EDITOR_FONT,
            wraplength=220,
            justify="left",
            anchor="w",
        )
        self.action_field.attach(self.action_label)
        self.action_field.canvas.bind("<Configure>", self._fit_action_label, add="+")

        self.record_btn = PhoneButton(
            props,
            text="Record\nshortcut",
            command=self._start_recording,
            bg=TAB_IDLE,
            fg=TEXT,
            height=EDITOR_ROW_HEIGHT,
            canvas_bg=PANEL,
            font=EDITOR_FONT_BOLD,
            wrap=True,
            fit=True,
            fit_wrap=True,
            dot=RECORD_DOT,
        )
        self.record_btn.grid(row=2, column=2, sticky="ew", padx=(0, 10))
        self.pick_btn = PhoneButton(
            props,
            text="Pick action",
            command=self._open_pick_menu,
            bg=TAB_IDLE,
            fg=TEXT,
            height=EDITOR_ROW_HEIGHT,
            canvas_bg=PANEL,
            font=EDITOR_FONT_BOLD,
            wrap=True,
            fit=True,
            fit_wrap=True,
        )
        self.pick_btn.grid(row=2, column=3, sticky="ew")
        self.pick_menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=PANEL,
            fg=TEXT,
            activebackground=TAB_IDLE,
            activeforeground=TEXT,
            bd=0,
            font=EDITOR_FONT,
        )
        self.pick_menu.add_command(label="Change window", command=self._set_switch_window)
        for label, key in PICKER_KEYS:
            self.pick_menu.add_command(
                label=label,
                command=lambda chosen=key: self._set_picked_key(chosen),
            )

        self.bg_btn, self.bg_swatch = self._color_row(props, 3, 0, "Background", self._pick_bg)
        self.fg_btn, self.fg_swatch = self._color_row(props, 3, 1, "Text colour", self._pick_fg)
        self.border_color_btn, self.border_color_swatch = self._color_row(
            props, 3, 2, "Border colour", self._pick_border_color
        )

        tk.Label(props, text="Border thickness", bg=PANEL, fg=MUTED, font=("Segoe UI", 11)).grid(
            row=3, column=3, sticky="w", pady=(10, 4)
        )
        self.border_var = tk.IntVar(value=0)
        spin_host = tk.Frame(props, bg=PANEL)
        spin_host.grid(row=4, column=3, sticky="ew")
        spin_host.columnconfigure(1, weight=1)
        self.border_minus = PhoneButton(
            spin_host,
            text="−",
            command=lambda: self._nudge_border(-1),
            bg=TAB_IDLE,
            fg=TEXT,
            width=STEP_WIDTH,
            height=EDITOR_HEIGHT,
            canvas_bg=PANEL,
            font=("Segoe UI", 16, "bold"),
            stretch=False,
        )
        self.border_minus.grid(row=0, column=0, sticky="nsw")
        self.border_field = PhoneField(spin_host, height=EDITOR_HEIGHT, canvas_bg=PANEL)
        self.border_field.grid(row=0, column=1, sticky="ew", padx=8)
        self.border_entry = tk.Entry(
            self.border_field.canvas,
            textvariable=self.border_var,
            bg=INPUT_BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=0,
            bd=0,
            justify="center",
            font=EDITOR_FONT_BOLD,
        )
        self.border_field.attach(self.border_entry)
        self.border_entry.bind("<FocusOut>", self._on_border_width)
        self.border_entry.bind("<Return>", lambda _event: self._save_editor())
        self.border_plus = PhoneButton(
            spin_host,
            text="+",
            command=lambda: self._nudge_border(1),
            bg=TAB_IDLE,
            fg=TEXT,
            width=STEP_WIDTH,
            height=EDITOR_HEIGHT,
            canvas_bg=PANEL,
            font=("Segoe UI", 16, "bold"),
            stretch=False,
        )
        self.border_plus.grid(row=0, column=2, sticky="nse")

        save_row = tk.Frame(props, bg=PANEL)
        save_row.grid(row=5, column=0, columnspan=4, sticky="ew", pady=(32, 4))
        save_pair = tk.Frame(save_row, bg=PANEL)
        save_pair.pack(anchor="center")
        clear_holder = tk.Frame(save_pair, bg=PANEL, width=180, height=72)
        clear_holder.pack(side="left")
        clear_holder.pack_propagate(False)
        self.clear_btn = PhoneButton(
            clear_holder,
            text="Clear",
            command=self._clear_action,
            bg=TAB_IDLE,
            fg=TEXT,
            width=180,
            height=72,
            canvas_bg=PANEL,
            font=("Segoe UI", 15, "bold"),
        )
        self.clear_btn.pack(fill="both", expand=True)
        save_holder = tk.Frame(save_pair, bg=PANEL, width=180, height=72)
        save_holder.pack(side="left", padx=(12, 0))
        save_holder.pack_propagate(False)
        self.save_btn = PhoneButton(
            save_holder,
            text="Save",
            command=self._save_editor,
            bg=ACCENT,
            fg="#000000",
            width=180,
            height=72,
            canvas_bg=PANEL,
            font=("Segoe UI", 15, "bold"),
        )
        self.save_btn.pack(fill="both", expand=True)

    def _color_row(
        self,
        parent: tk.Frame,
        row: int,
        column: int,
        title: str,
        command: Callable[[], None],
    ) -> tuple[PhoneButton, tk.Canvas]:
        tk.Label(parent, text=title, bg=PANEL, fg=MUTED, font=("Segoe UI", 11)).grid(
            row=row, column=column, sticky="w", pady=(10, 4)
        )
        host = tk.Frame(parent, bg=PANEL)
        host.grid(row=row + 1, column=column, sticky="ew", padx=(0, 10))
        host.columnconfigure(0, weight=1)
        button = PhoneButton(
            host,
            text="Choose",
            command=command,
            bg=TAB_IDLE,
            fg=TEXT,
            height=EDITOR_HEIGHT,
            canvas_bg=PANEL,
            font=EDITOR_FONT_BOLD,
        )
        button.grid(row=0, column=0, sticky="ew")
        swatch = tk.Canvas(
            host,
            width=SWATCH_SIZE + 8,
            height=EDITOR_HEIGHT,
            bg=PANEL,
            highlightthickness=0,
            bd=0,
        )
        swatch.grid(row=0, column=1, padx=(8, 0))
        swatch._swatch_color = TAB_IDLE  # type: ignore[attr-defined]
        swatch.bind("<Configure>", lambda _event, canvas=swatch: self._draw_swatch(canvas, canvas._swatch_color))
        return button, swatch

    def _draw_swatch(self, canvas: tk.Canvas, color: str) -> None:
        canvas._swatch_color = color  # type: ignore[attr-defined]
        canvas.delete("all")
        height = max(canvas.winfo_height(), int(canvas.cget("height")), EDITOR_HEIGHT)
        top = max(2, int((height - SWATCH_SIZE) / 2))
        canvas.create_oval(
            4,
            top,
            4 + SWATCH_SIZE,
            top + SWATCH_SIZE,
            fill=color,
            outline=LINE,
            width=1,
        )

    def _resize_preview_keys(self, event: tk.Event) -> None:
        if event.widget is not self.preview_inner:
            return
        width = max(int(event.width), 1)
        height = max(int(event.height), 1)
        cell_w = max(36, (width - 30) // 5)
        cell_h = max(36, (height - 12) // 2)
        for holder in self.preview_holders:
            holder.configure(width=cell_w, height=cell_h)

    def _on_scan_resize(self, event: tk.Event) -> None:
        if event.widget is self.scan:
            self._draw_qr()
            self._fit_pin()

    def _fit_pin(self, _event: tk.Event | None = None) -> None:
        canvas = self.pin_field.canvas
        canvas_w = canvas.winfo_width()
        canvas_h = canvas.winfo_height()
        if canvas_w < 40 or canvas_h < 40:
            return
        width = max(canvas_w - PIN_PAD_X * 2, 20)
        height = max(canvas_h - PIN_PAD_Y * 2, 16)
        text = str(self.pin_label.cget("text"))
        size = PIN_FONT_MAX
        while size > PIN_FONT_MIN:
            font = tkfont.Font(family="Segoe UI", size=size, weight="bold")
            if font.measure(text) <= width and font.metrics("linespace") <= height:
                break
            size -= 1
        self.pin_label.configure(font=("Segoe UI", size, "bold"))

    def _show_tab(self, name: str) -> None:
        if self._editor_ready:
            self._apply_pending_fields()
            self._write_layout()
        self._stop_recording()
        connect = name == "connect"
        if connect:
            self.shortcuts_page.grid_remove()
            self.connect_page.grid()
            self._draw_qr()
            self.root.after_idle(self._fit_pin)
        else:
            self.connect_page.grid_remove()
            self.shortcuts_page.grid()
        self.connect_tab.configure(
            bg=ACCENT if connect else TAB_IDLE,
            fg="#000000" if connect else TEXT,
        )
        self.shortcuts_tab.configure(
            bg=TAB_IDLE if connect else ACCENT,
            fg=TEXT if connect else "#000000",
        )

    def _current_page(self) -> dict:
        return self.layout["pages"][0]

    def _current_button(self) -> dict:
        return self._current_page()["buttons"][self.slot_index]

    def _refresh_editor(self) -> None:
        self.layout = normalize_layout(self.layout)
        buttons = self._current_page()["buttons"]
        for slot, widget in enumerate(self.preview_buttons):
            item = buttons[slot]
            size, wrap = preview_label_style(item)
            widget.configure(
                text=item["label"] or " ",
                bg=item["bg"],
                fg=item["fg"],
                borderWidth=item["borderWidth"],
                borderColor=item["borderColor"],
                selected=slot == self.slot_index,
                wrap=wrap,
                fit=True,
                font=("Segoe UI Symbol", size, "bold"),
            )

        item = buttons[self.slot_index]
        self._set_label_editor(item["label"])
        self.label_entry.configure(state="normal")
        self.action_label.configure(text=action_summary(item["action"]))
        self.record_btn.configure(state="normal")
        self.pick_btn.configure(state="normal")
        self.clear_btn.configure(state="normal")
        self.bg_btn.configure(bg=TAB_IDLE, fg=TEXT, text="Choose")
        self.fg_btn.configure(bg=TAB_IDLE, fg=TEXT, text="Choose")
        self.border_color_btn.configure(bg=TAB_IDLE, fg=TEXT, text="Choose")
        self._draw_swatch(self.bg_swatch, item["bg"])
        self._draw_swatch(self.fg_swatch, item["fg"])
        self._draw_swatch(self.border_color_swatch, item["borderColor"])
        self.border_var.set(item["borderWidth"])
        self._sync_border_steps(item["borderWidth"])
        if hasattr(self, "save_btn"):
            self.save_btn.configure(state="normal")

    def _label_editor_value(self) -> str:
        return self.label_entry.get("1.0", "end-1c")

    def _set_label_editor(self, text: str) -> None:
        self.label_entry.delete("1.0", "end")
        if text:
            self.label_entry.insert("1.0", text)
        self.label_entry.mark_set("insert", "end-1c")

    def _limit_label_lines(self, _event: tk.Event | None = None) -> None:
        value = self._label_editor_value().replace("\r\n", "\n").replace("\r", "\n")
        lines = value.split("\n")
        if len(lines) > MAX_LABEL_LINES:
            lines = lines[: MAX_LABEL_LINES - 1] + [" ".join(part.strip() for part in lines[MAX_LABEL_LINES - 1 :] if part.strip())]
        cleaned = "\n".join(lines)[:MAX_LABEL]
        if value == cleaned:
            return
        cursor = self.label_entry.index("insert")
        self._set_label_editor(cleaned)
        try:
            self.label_entry.mark_set("insert", cursor)
        except tk.TclError:
            self.label_entry.mark_set("insert", "end-1c")

    def _on_label_return(self, _event: tk.Event | None = None) -> str:
        value = self._label_editor_value()
        if value.count("\n") >= MAX_LABEL_LINES - 1:
            return "break"
        self.label_entry.insert("insert", "\n")
        self._limit_label_lines()
        return "break"

    def _pending_label(self) -> str:
        return clean_label(self._label_editor_value())

    def _pending_border(self) -> int:
        try:
            width = int(self.border_var.get())
        except (tk.TclError, TypeError, ValueError):
            width = int(self._current_button()["borderWidth"])
        return max(0, min(MAX_BORDER, width))

    def _apply_pending_fields(self) -> bool:
        button = self._current_button()
        changed = False
        label = self._pending_label()
        if button["label"] != label:
            button["label"] = label
            changed = True
        width = self._pending_border()
        if button["borderWidth"] != width:
            button["borderWidth"] = width
            changed = True
        return changed

    def _write_layout(self) -> None:
        self.layout = normalize_layout(self.layout)
        if self.on_shortcuts_saved is not None:
            saved = self.on_shortcuts_saved(self.layout)
            if isinstance(saved, dict):
                self.layout = copy_layout(saved)

    def _persist(self) -> None:
        self._write_layout()
        self._refresh_editor()

    def _save_editor(self) -> None:
        self._stop_recording()
        self._apply_pending_fields()
        self._persist()

    def _click_is_edit_field(self, widget: tk.Misc | None) -> bool:
        current: tk.Misc | None = widget
        fields = []
        if hasattr(self, "label_entry"):
            fields.extend((self.label_entry, self.label_field.canvas, self.border_entry, self.border_field.canvas))
        while current is not None:
            if current in fields:
                return True
            current = getattr(current, "master", None)
        return False

    def _on_click_away(self, event: tk.Event) -> None:
        if not self._editor_ready or self.recording:
            return
        if not hasattr(self, "shortcuts_page") or not self.shortcuts_page.winfo_ismapped():
            return
        if self._click_is_edit_field(event.widget):
            return
        if self._apply_pending_fields():
            self._write_layout()
            self._refresh_editor()

    def _on_close(self) -> None:
        if hasattr(self, "label_entry"):
            self._apply_pending_fields()
            self._write_layout()
        try:
            self.root.unbind_all("<Button-1>")
        except tk.TclError:
            pass
        self.root.destroy()

    def _select_slot(self, slot: int) -> None:
        self._apply_pending_fields()
        self._write_layout()
        self.slot_index = slot
        self._stop_recording()
        self._refresh_editor()

    def _on_label_commit(self, _event: tk.Event | None = None) -> None:
        if self._apply_pending_fields():
            self._persist()

    def _start_recording(self) -> None:
        self._apply_pending_fields()
        self.recording = True
        self.held_modifiers.clear()
        self.record_btn.configure(text="Press keys…")
        self.root.focus_force()
        self._refresh_editor()

    def _stop_recording(self) -> None:
        self.recording = False
        self.held_modifiers.clear()
        if hasattr(self, "record_btn"):
            self.record_btn.configure(text="Record\nshortcut")

    def _on_key_press(self, event: tk.Event) -> str | None:
        if not self.recording:
            return None
        if event.keysym == "Escape":
            self._stop_recording()
            self._refresh_editor()
            return "break"
        modifier = MODIFIER_KEYS.get(str(event.keysym))
        if modifier:
            self.held_modifiers.add(modifier)
            return "break"
        key = key_name_from_event(event)
        if not key:
            return "break"
        mods = modifiers_from_event(event, self.held_modifiers)
        keys = mods + [key]
        self._save_recorded_keys(keys)
        return "break"

    def _save_recorded_keys(self, keys: list[str]) -> None:
        if len(keys) == 1:
            action = {"type": "key", "key": keys[0]}
        else:
            action = {"type": "combo", "keys": keys[:4]}
        self._apply_pending_fields()
        self._current_button()["action"] = action
        if not self._current_button()["label"]:
            self._current_button()["label"] = auto_button_label(action)
        self._stop_recording()
        self._persist()

    def _on_key_release(self, event: tk.Event) -> str | None:
        if not self.recording:
            return None
        modifier = MODIFIER_KEYS.get(str(event.keysym))
        if modifier:
            self.held_modifiers.discard(modifier)
            if modifier == "Win" and not self.held_modifiers:
                self._save_recorded_keys(["Win"])
            return "break"
        return None

    def _open_pick_menu(self) -> None:
        self._apply_pending_fields()
        self._stop_recording()
        x = self.pick_btn.winfo_rootx()
        y = self.pick_btn.winfo_rooty() + self.pick_btn.winfo_height()
        try:
            self.pick_menu.tk_popup(x, y)
        finally:
            self.pick_menu.grab_release()

    def _set_picked_key(self, key: str) -> None:
        self._save_recorded_keys([key])

    def _set_switch_window(self) -> None:
        self._stop_recording()
        self._apply_pending_fields()
        self._current_button()["action"] = {"type": "switch_window"}
        if not self._current_button()["label"]:
            self._current_button()["label"] = "Change window"
        self._persist()

    def _clear_action(self) -> None:
        self._stop_recording()
        self._current_page()["buttons"][self.slot_index] = empty_button()
        self._persist()

    def _pick_color(self, current: str, title: str) -> str | None:
        chosen = colorchooser.askcolor(color=current, title=title, parent=self.root)
        if not chosen or not chosen[1]:
            return None
        return str(chosen[1]).lower()

    def _pick_bg(self) -> None:
        self._apply_pending_fields()
        color = self._pick_color(self._current_button()["bg"], "Background")
        if color:
            self._current_button()["bg"] = color
            self._persist()

    def _pick_fg(self) -> None:
        self._apply_pending_fields()
        color = self._pick_color(self._current_button()["fg"], "Text colour")
        if color:
            self._current_button()["fg"] = color
            self._persist()

    def _pick_border_color(self) -> None:
        self._apply_pending_fields()
        color = self._pick_color(self._current_button()["borderColor"], "Border colour")
        if color:
            self._current_button()["borderColor"] = color
            self._persist()

    def _fit_action_label(self, _event: tk.Event | None = None) -> None:
        width = max(self.action_field.canvas.winfo_width() - 28, 40)
        self.action_label.configure(wraplength=width)

    def _sync_border_steps(self, width: int) -> None:
        self.border_minus.configure(state="disabled" if width <= 0 else "normal")
        self.border_plus.configure(state="disabled" if width >= MAX_BORDER else "normal")

    def _nudge_border(self, delta: int) -> None:
        self._apply_pending_fields()
        width = max(0, min(MAX_BORDER, self._pending_border() + delta))
        self.border_var.set(width)
        self._on_border_width()

    def _on_border_width(self, _event: tk.Event | None = None) -> None:
        width = self._pending_border()
        self.border_var.set(width)
        self._sync_border_steps(width)
        if self._apply_pending_fields():
            self._persist()

    def _fit_info_wrap(self, _event: tk.Event | None = None) -> None:
        width = max(self.info_card.inner.winfo_width() - 12, 220)
        for label in (
            self.info_title,
            self.info_scan,
            self.info_secure,
            self.info_close,
            self.info_wifi,
        ):
            label.configure(wraplength=width)

    def _on_resize(self, event: tk.Event) -> None:
        if event.widget is self.root:
            self._fit_info_wrap()
            self._draw_qr()
            self._fit_pin()

    def _draw_qr(self) -> None:
        if not self.connect_page.winfo_ismapped():
            return
        scan_w = self.scan.winfo_width()
        scan_h_full = self.scan.winfo_height()
        if scan_w < 80 or scan_h_full < 80:
            return
        pin_h = max(self.pin_field.winfo_height(), PIN_FIELD_HEIGHT)
        url_h = max(self.url_label.winfo_height(), 24)
        available_h = max(scan_h_full - pin_h - url_h - 48, 132)
        target = max(132, min(scan_w, available_h))
        matrix_size = len(make_matrix(self.url))
        modules = matrix_size + 8
        scale = max(4, target // modules)
        while scale > 4 and modules * scale > target:
            scale -= 1
        while modules * (scale + 1) <= target:
            scale += 1
        if scale != self.qr_scale:
            self.qr_scale = scale
            draw_qr(self.qr_canvas, self.url, scale)
        self._fit_url(scan_w)
        self.root.after_idle(self._fit_pin)

    def _fit_url(self, scan_w: int) -> None:
        text = str(self.url_label.cget("text"))
        size = 13
        while size > 10:
            font = tkfont.Font(family="Segoe UI", size=size, weight="bold")
            if font.measure(text) <= scan_w:
                break
            size -= 1
        self.url_font_size = size
        self.url_label.configure(font=("Segoe UI", size, "bold"), wraplength=0)

    def run(self) -> None:
        self.root.mainloop()


def run_host_window(
    pin: str,
    url: str,
    icon_path: Path,
    shortcuts: dict | None = None,
    on_shortcuts_saved: Callable[[dict], None] | None = None,
) -> None:
    HostWindow(pin, url, icon_path, shortcuts, on_shortcuts_saved).run()
