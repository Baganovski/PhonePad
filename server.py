"""PhonePad — local phone trackpad and keyboard for this Windows PC.

Serves a phone page on the LAN, requires a PIN, and injects
mouse and keyboard events with the Win32 SendInput API. Standard library only.
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import secrets
import select
import socket
import struct
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from host_ui import APP_VERSION, focus_existing_window, run_host_window, show_error
from qr import to_svg
from shortcuts import load_shortcuts, save_shortcuts, shortcuts_path

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

LOOPBACK_HOST = "127.0.0.1"
PORT_START = 8780
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_WS_PAYLOAD = 64 * 1024
MAX_TEXT_CHARS = 8000
AUTH_TIMEOUT_SEC = 20
MAX_UNAUTH_SOCKETS = 8
PIN_FAIL_DELAY_SEC = 0.4
PIN_MAX_FAILURES = 5
PIN_GLOBAL_FAILURES = 20
PIN_LOCKOUT_SEC = 180
PIN_DIGITS = 4
BRIGHTNESS_STEP = 10
BRIGHTNESS_MIN = 0
BRIGHTNESS_MAX = 100
BRIGHTNESS_KEYS = {
    "BrightnessDown": -1,
    "BrightnessUp": 1,
}

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".png": "image/png",
    ".json": "application/json; charset=utf-8",
}

STATIC_FILES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/style.css": "style.css",
    "/app.js": "app.js",
    "/favicon.svg": "favicon.svg",
    "/favicon.ico": "favicon.ico",
    "/favicon-16.png": "favicon-16.png",
    "/favicon-32.png": "favicon-32.png",
    "/favicon-48.png": "favicon-48.png",
    "/icon.png": "icon.png",
}

# --- Win32 input -----------------------------------------------------------

ULONG_PTR = ctypes.c_size_t

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000
XBUTTON1 = 0x0001
XBUTTON2 = 0x0002
WHEEL_DELTA = 120

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK = {
    "Backspace": 0x08,
    "Tab": 0x09,
    "Enter": 0x0D,
    "Shift": 0x10,
    "Control": 0x11,
    "Alt": 0x12,
    "Escape": 0x1B,
    "Space": 0x20,
    "PageUp": 0x21,
    "PageDown": 0x22,
    "End": 0x23,
    "Home": 0x24,
    "ArrowLeft": 0x25,
    "ArrowUp": 0x26,
    "ArrowRight": 0x27,
    "ArrowDown": 0x28,
    "Delete": 0x2E,
    "Insert": 0x2D,
    "PrintScreen": 0x2C,
    "VolumeMute": 0xAD,
    "VolumeDown": 0xAE,
    "VolumeUp": 0xAF,
    "Meta": 0x5B,
    "Win": 0x5B,
}
VK.update({chr(code): code for code in range(ord("A"), ord("Z") + 1)})
VK.update({chr(code).lower(): code for code in range(ord("A"), ord("Z") + 1)})
VK.update({chr(code): code for code in range(ord("0"), ord("9") + 1)})
VK.update({f"F{index}": 0x70 + index - 1 for index in range(1, 13)})

EXTENDED_VK = {
    0x21,
    0x22,
    0x23,
    0x24,
    0x25,
    0x26,
    0x27,
    0x28,
    0x2C,
    0x2D,
    0x2E,
    0x5B,
    0xAD,
    0xAE,
    0xAF,
}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class KEYBDINPUT(ctypes.Structure):
    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = (
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    )


class INPUTUNION(ctypes.Union):
    _fields_ = (("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT))


class INPUT(ctypes.Structure):
    _fields_ = (("type", wintypes.DWORD), ("union", INPUTUNION))


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
user32.GetCursorPos.restype = wintypes.BOOL
user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
user32.SetCursorPos.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
user32.GetSystemMetrics.restype = ctypes.c_int
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.VkKeyScanW.argtypes = (ctypes.c_wchar,)
user32.VkKeyScanW.restype = ctypes.c_short
user32.GetForegroundWindow.restype = wintypes.HWND
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsIconic.argtypes = (wintypes.HWND,)
user32.IsIconic.restype = wintypes.BOOL
user32.GetWindow.argtypes = (wintypes.HWND, wintypes.UINT)
user32.GetWindow.restype = wintypes.HWND
user32.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
user32.GetWindowLongW.restype = wintypes.LONG
user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetClassNameW.restype = ctypes.c_int
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
user32.ShowWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = (wintypes.HWND,)
user32.BringWindowToTop.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.AttachThreadInput.argtypes = (wintypes.DWORD, wintypes.DWORD, wintypes.BOOL)
user32.AttachThreadInput.restype = wintypes.BOOL

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.GetCurrentThreadId.restype = wintypes.DWORD

dwmapi = ctypes.WinDLL("dwmapi")
dwmapi.DwmGetWindowAttribute.argtypes = (
    wintypes.HWND,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
)
dwmapi.DwmGetWindowAttribute.restype = ctypes.HRESULT

MAPVK_VK_TO_VSC = 0
GWL_EXSTYLE = -20
GW_OWNER = 4
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000
SW_RESTORE = 9
DWMWA_CLOAKED = 14
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = (WNDENUMPROC, wintypes.LPARAM)
user32.EnumWindows.restype = wintypes.BOOL
SKIP_WINDOW_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
}

PUNCTUATION_KEYS = {
    "Plus": ("+", "=", 0xBB),
    "Minus": ("-", "-", 0xBD),
    "Period": (".", ".", 0xBE),
    "Slash": ("/", "/", 0xBF),
    "Comma": (",", ",", 0xBC),
    "Semicolon": (";", ";", 0xBA),
    "Quote": ("'", "'", 0xDE),
    "BracketLeft": ("[", "[", 0xDB),
    "BracketRight": ("]", "]", 0xDD),
    "Backslash": ("\\", "\\", 0xDC),
    "Grave": ("`", "`", 0xC0),
}


def layout_vk(char: str, fallback: int) -> int:
    result = int(user32.VkKeyScanW(char))
    if result == -1:
        return fallback
    return result & 0xFF


for name, (char, fallback_char, fallback_vk) in PUNCTUATION_KEYS.items():
    vk = layout_vk(char, 0)
    if vk == 0:
        vk = layout_vk(fallback_char, fallback_vk)
    VK[name] = vk

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

INPUT_LOCK = threading.Lock()


def _send(inputs: list[INPUT]) -> None:
    if not inputs:
        return
    array = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise ctypes.WinError(ctypes.get_last_error())


def _mouse(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> INPUT:
    event = INPUT()
    event.type = INPUT_MOUSE
    event.union.mi = MOUSEINPUT(dx, dy, data, flags, 0, 0)
    return event


def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    event = INPUT()
    event.type = INPUT_KEYBOARD
    event.union.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return event


def mouse_move(dx: int, dy: int) -> None:
    if dx == 0 and dy == 0:
        return
    with INPUT_LOCK:
        x, y = cursor_pos()
        left = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        top = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
        width = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
        height = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
        next_x = min(max(x + dx, left), left + max(width - 1, 0))
        next_y = min(max(y + dy, top), top + max(height - 1, 0))
        if not user32.SetCursorPos(next_x, next_y):
            raise ctypes.WinError(ctypes.get_last_error())


def _absolute_virtual_pos(x: int, y: int) -> tuple[int, int]:
    left = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    top = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    width = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    height = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    abs_x = int(round((x - left) * 65535 / max(width - 1, 1)))
    abs_y = int(round((y - top) * 65535 / max(height - 1, 1)))
    return max(0, min(65535, abs_x)), max(0, min(65535, abs_y))


def _mouse_move_event() -> INPUT:
    x, y = cursor_pos()
    abs_x, abs_y = _absolute_virtual_pos(x, y)
    return _mouse(
        MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
        dx=abs_x,
        dy=abs_y,
    )


def prime_mouse_input() -> None:
    with INPUT_LOCK:
        _send([_mouse_move_event()])


def mouse_scroll(dx: int, dy: int) -> None:
    events: list[INPUT] = []
    if dy:
        events.append(_mouse(MOUSEEVENTF_WHEEL, data=int(dy)))
    if dx:
        events.append(_mouse(MOUSEEVENTF_HWHEEL, data=int(dx)))
    if not events:
        return
    with INPUT_LOCK:
        _send(events)


def mouse_button(button: str, action: str) -> None:
    mapping = {
        ("left", "down"): MOUSEEVENTF_LEFTDOWN,
        ("left", "up"): MOUSEEVENTF_LEFTUP,
        ("right", "down"): MOUSEEVENTF_RIGHTDOWN,
        ("right", "up"): MOUSEEVENTF_RIGHTUP,
    }
    xbuttons = {"back": XBUTTON1, "forward": XBUTTON2}
    if button in xbuttons:
        if action != "click":
            return
        data = xbuttons[button]
        with INPUT_LOCK:
            _send(
                [
                    _mouse(MOUSEEVENTF_XDOWN, data=data),
                    _mouse(MOUSEEVENTF_XUP, data=data),
                ]
            )
        return
    if action == "click":
        mouse_button(button, "down")
        mouse_button(button, "up")
        return
    flags = mapping.get((button, action))
    if flags is None:
        return
    with INPUT_LOCK:
        _send([_mouse_move_event(), _mouse(flags)])


def type_text(text: str) -> None:
    events: list[INPUT] = []
    encoded = text.encode("utf-16-le")
    for i in range(0, len(encoded), 2):
        unit = encoded[i] | (encoded[i + 1] << 8)
        events.append(_key(scan=unit, flags=KEYEVENTF_UNICODE))
        events.append(_key(scan=unit, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    if not events:
        return
    with INPUT_LOCK:
        _send(events)


def _vk_event(vk: int, up: bool = False) -> INPUT:
    scan = int(user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC))
    flags = KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VK else 0
    if up:
        flags |= KEYEVENTF_KEYUP
    return _key(vk=vk, scan=scan, flags=flags)


def tap_vk(vk: int) -> None:
    with INPUT_LOCK:
        _send([_vk_event(vk), _vk_event(vk, up=True)])


def stepped_brightness(current: int, steps: int, step_size: int = BRIGHTNESS_STEP) -> int:
    try:
        level = int(current)
    except (TypeError, ValueError):
        level = BRIGHTNESS_MIN
    try:
        delta = int(steps)
    except (TypeError, ValueError):
        delta = 0
    return max(BRIGHTNESS_MIN, min(BRIGHTNESS_MAX, level + delta * step_size))


_brightness_lock = threading.Lock()
_brightness_pending = 0
_brightness_running = False


def queue_brightness_step(direction: int) -> None:
    global _brightness_pending, _brightness_running
    step = 1 if direction > 0 else -1
    with _brightness_lock:
        _brightness_pending += step
        if _brightness_running:
            return
        _brightness_running = True
    threading.Thread(target=_brightness_worker, daemon=True).start()


def _brightness_worker() -> None:
    global _brightness_pending, _brightness_running
    while True:
        with _brightness_lock:
            steps = _brightness_pending
            _brightness_pending = 0
            if steps == 0:
                _brightness_running = False
                return
        apply_brightness_steps(steps)


def apply_brightness_steps(steps: int) -> None:
    if sys.platform != "win32" or not steps:
        return
    steps = max(-20, min(20, int(steps)))
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "$info = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness; "
        "$method = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods; "
        "if (-not $info -or -not $method) { exit 0 }; "
        "$current = [int]$info.CurrentBrightness; "
        f"$target = [Math]::Max({BRIGHTNESS_MIN}, [Math]::Min({BRIGHTNESS_MAX}, $current + ({steps} * {BRIGHTNESS_STEP}))); "
        "if ($target -ne $current) { "
        "$method | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{ Timeout = 0; Brightness = [byte]$target } | Out-Null "
        "}"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return


def send_combo(names: list[str]) -> None:
    if not names or any(name not in VK for name in names):
        return
    vks = [VK[name] for name in names]
    with INPUT_LOCK:
        for vk in vks:
            _send([_vk_event(vk)])
            time.sleep(0.012)
        for vk in reversed(vks):
            _send([_vk_event(vk, up=True)])
            time.sleep(0.012)


def _window_title(hwnd: int) -> str:
    length = int(user32.GetWindowTextLengthW(hwnd))
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _window_cloaked(hwnd: int) -> bool:
    cloaked = wintypes.DWORD()
    result = dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
    )
    return result == 0 and cloaked.value != 0


def is_switchable_window(hwnd: int) -> bool:
    if not hwnd or not user32.IsWindowVisible(hwnd) or _window_cloaked(hwnd):
        return False
    ex_style = int(user32.GetWindowLongW(hwnd, GWL_EXSTYLE))
    if ex_style & WS_EX_NOACTIVATE:
        return False
    if (ex_style & WS_EX_TOOLWINDOW) and not (ex_style & WS_EX_APPWINDOW):
        return False
    owner = user32.GetWindow(hwnd, GW_OWNER)
    if owner and not (ex_style & WS_EX_APPWINDOW):
        return False
    if _window_class(hwnd) in SKIP_WINDOW_CLASSES:
        return False
    title = _window_title(hwnd)
    return bool(title) and title != "PhonePad"


def switchable_windows() -> list[int]:
    found: list[int] = []

    def callback(hwnd: int, _lparam: int) -> bool:
        if is_switchable_window(int(hwnd)):
            found.append(int(hwnd))
        return True

    enum_proc = WNDENUMPROC(callback)
    user32.EnumWindows(enum_proc, 0)
    return found


def activate_window(hwnd: int) -> None:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    foreground = user32.GetForegroundWindow()
    current_thread = kernel32.GetCurrentThreadId()
    foreground_thread = (
        user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
    )
    attached = False
    if foreground_thread and foreground_thread != current_thread:
        attached = bool(user32.AttachThreadInput(current_thread, foreground_thread, True))
    try:
        tap_vk(VK["Alt"])
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(current_thread, foreground_thread, False)


def switch_next_window() -> None:
    windows = switchable_windows()
    if len(windows) < 2:
        if windows:
            activate_window(windows[0])
        return
    current = int(user32.GetForegroundWindow() or 0)
    try:
        index = windows.index(current)
    except ValueError:
        index = -1
    activate_window(windows[(index + 1) % len(windows)])


def cursor_pos() -> tuple[int, int]:
    point = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        raise ctypes.WinError(ctypes.get_last_error())
    return int(point.x), int(point.y)


# --- Network helpers -------------------------------------------------------

def local_ipv4_addresses() -> list[str]:
    found: list[str] = []

    def add(ip: str) -> None:
        if (
            ip
            and not ip.startswith("127.")
            and not ip.startswith("169.254.")
            and ip not in found
        ):
            found.append(ip)

    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass

    return found


def preferred_lan_ip(addresses: list[str]) -> str:
    for ip in addresses:
        if ip.startswith(("192.168.", "10.", "172.")):
            return ip
    return addresses[0] if addresses else LOOPBACK_HOST


def port_in_use(port: int, host: str = LOOPBACK_HOST) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
        except OSError:
            return True
    return False


def existing_phonepad(port: int) -> bool:
    try:
        with urlopen(f"http://127.0.0.1:{port}/api/info", timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError, ValueError):
        return False
    return (
        isinstance(payload, dict)
        and payload.get("app") == "PhonePad"
        and payload.get("port") == port
    )


def is_loopback(handler: BaseHTTPRequestHandler) -> bool:
    host = handler.client_address[0]
    return host in {"127.0.0.1", "::1", "localhost"}


# --- WebSocket -------------------------------------------------------------

def ws_accept_key(key: str) -> str:
    digest = hashlib.sha1((key + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def recv_exact(reader, size: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < size:
        piece = reader.read(size - len(chunks))
        if not piece:
            raise ConnectionError("socket closed")
        chunks.extend(piece)
    return bytes(chunks)


def read_ws_frame(reader) -> tuple[int, bytes, bool]:
    header = recv_exact(reader, 2)
    fin = bool(header[0] & 0x80)
    if header[0] & 0x70:
        raise ValueError("reserved bits set")
    opcode = header[0] & 0x0F
    masked = header[1] & 0x80
    if not masked:
        raise ValueError("client frames must be masked")
    length = header[1] & 0x7F
    if length == 126:
        length = struct.unpack("!H", recv_exact(reader, 2))[0]
    elif length == 127:
        length = struct.unpack("!Q", recv_exact(reader, 8))[0]
    if length > MAX_WS_PAYLOAD:
        raise ValueError("frame too large")
    mask = recv_exact(reader, 4)
    payload = bytearray(recv_exact(reader, length))
    for i in range(length):
        payload[i] ^= mask[i % 4]
    return opcode, bytes(payload), fin


def read_ws_message(reader) -> tuple[int, bytes]:
    opcode, payload, fin = read_ws_frame(reader)
    if opcode in {0x8, 0x9, 0xA}:
        return opcode, payload
    if opcode not in {0x1, 0x2}:
        raise ValueError("unexpected opcode")
    chunks = [payload]
    total = len(payload)
    while not fin:
        next_opcode, payload, fin = read_ws_frame(reader)
        if next_opcode != 0x0:
            raise ValueError("expected continuation")
        total += len(payload)
        if total > MAX_WS_PAYLOAD:
            raise ValueError("frame too large")
        chunks.append(payload)
    return opcode, b"".join(chunks)


def send_ws_frame(sock: socket.socket, opcode: int, payload: bytes = b"") -> None:
    header = bytearray()
    header.append(0x80 | (opcode & 0x0F))
    length = len(payload)
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", length))
    sock.sendall(header + payload)


def send_ws_json(sock: socket.socket, payload: dict) -> None:
    data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    with STATE.send_lock:
        send_ws_frame(sock, 0x1, data)


def shortcuts_message() -> dict:
    return {"type": "shortcuts", "pages": STATE.shortcuts.get("pages", [])}


def save_and_push_shortcuts(layout: dict) -> dict:
    STATE.shortcuts = save_shortcuts(shortcuts_path(BASE_DIR), layout)
    with STATE.lock:
        sock = STATE.active_sock
    if sock is not None:
        try:
            send_ws_json(sock, shortcuts_message())
        except OSError:
            pass
    return STATE.shortcuts


# --- App state -------------------------------------------------------------

class PhonePadState:
    def __init__(self) -> None:
        self.pin = f"{secrets.randbelow(10 ** PIN_DIGITS):0{PIN_DIGITS}d}"
        self.port = 0
        self.urls: list[str] = []
        self.lan_ip = LOOPBACK_HOST
        self.lock = threading.Lock()
        self.active_sock: socket.socket | None = None
        self.pin_failures: dict[str, tuple[int, float]] = {}
        self.global_failures = 0
        self.global_lock_until = 0.0
        self.unauth_sockets = 0
        self.send_lock = threading.Lock()
        self.shortcuts = load_shortcuts(shortcuts_path(BASE_DIR))

    def info(self) -> dict:
        return {
            "app": "PhonePad",
            "version": APP_VERSION,
            "port": self.port,
            "urls": self.urls,
        }

    def origin_allowed(self, origin: str) -> bool:
        if not origin:
            return False
        allowed = {f"http://{LOOPBACK_HOST}:{self.port}"}
        if self.lan_ip:
            allowed.add(f"http://{self.lan_ip}:{self.port}")
        for url in self.urls:
            allowed.add(url.rstrip("/"))
        return origin.rstrip("/") in allowed

    def pin_locked(self, ip: str) -> bool:
        with self.lock:
            now = time.monotonic()
            if self.global_lock_until and now < self.global_lock_until:
                return True
            if self.global_lock_until and now >= self.global_lock_until:
                self.global_failures = 0
                self.global_lock_until = 0.0
            entry = self.pin_failures.get(ip)
            if entry is None:
                return False
            _count, lock_until = entry
            if lock_until and now < lock_until:
                return True
            if lock_until:
                self.pin_failures.pop(ip, None)
            return False

    def record_pin_failure(self, ip: str) -> bool:
        with self.lock:
            count, lock_until = self.pin_failures.get(ip, (0, 0.0))
            now = time.monotonic()
            if lock_until and now < lock_until:
                return True
            if lock_until and now >= lock_until:
                count = 0
            count += 1
            self.global_failures += 1
            locked = False
            if count >= PIN_MAX_FAILURES:
                self.pin_failures[ip] = (count, now + PIN_LOCKOUT_SEC)
                locked = True
            else:
                self.pin_failures[ip] = (count, 0.0)
            if self.global_failures >= PIN_GLOBAL_FAILURES:
                self.global_lock_until = now + PIN_LOCKOUT_SEC
                locked = True
            return locked

    def clear_pin_failures(self, ip: str) -> None:
        with self.lock:
            self.pin_failures.pop(ip, None)
            self.global_failures = 0
            self.global_lock_until = 0.0


STATE = PhonePadState()


def clamp_int(value: object, limit: int = 4000) -> int:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return 0
    return max(-limit, min(limit, number))


def handle_input_message(message: dict) -> None:
    kind = message.get("type")
    if kind == "move":
        mouse_move(clamp_int(message.get("dx")), clamp_int(message.get("dy")))
    elif kind == "scroll":
        mouse_scroll(clamp_int(message.get("dx"), 2400), clamp_int(message.get("dy"), 2400))
    elif kind == "button":
        button = str(message.get("button", ""))
        action = str(message.get("action", ""))
        if button in {"left", "right"} and action in {"down", "up", "click"}:
            mouse_button(button, action)
        elif button in {"back", "forward"} and action == "click":
            mouse_button(button, action)
    elif kind == "text":
        text = str(message.get("text", ""))
        if text:
            type_text(text[:MAX_TEXT_CHARS])
    elif kind == "key":
        name = str(message.get("key", ""))
        brightness = BRIGHTNESS_KEYS.get(name)
        if brightness is not None:
            queue_brightness_step(brightness)
            return
        vk = VK.get(name)
        if vk is not None:
            tap_vk(vk)
    elif kind == "combo":
        keys = message.get("keys")
        if isinstance(keys, list):
            send_combo([str(item) for item in keys[:4]])
    elif kind == "switch_window":
        switch_next_window()


def handle_websocket(handler: "PhonePadHandler") -> None:
    key = handler.headers.get("Sec-WebSocket-Key", "")
    upgrade = handler.headers.get("Upgrade", "")
    origin = handler.headers.get("Origin", "")
    if not key or upgrade.lower() != "websocket":
        handler.send_error(400, "Expected WebSocket upgrade")
        return
    if not STATE.origin_allowed(origin):
        handler.send_error(403, "Origin not allowed")
        return

    with STATE.lock:
        if STATE.unauth_sockets >= MAX_UNAUTH_SOCKETS:
            handler.send_error(503, "Too many pending connections")
            return
        STATE.unauth_sockets += 1

    sock = handler.connection
    authed = False
    counted_unauth = True
    deadline = time.monotonic() + AUTH_TIMEOUT_SEC
    client_ip = handler.client_address[0]

    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        accept = ws_accept_key(key)
        response = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n"
            "\r\n"
        )
        sock.sendall(response.encode("ascii"))
        handler.close_connection = True
        send_ws_json(sock, {"type": "hello"})
        if STATE.pin_locked(client_ip):
            send_ws_json(sock, {"type": "auth_fail", "reason": "locked"})
            return
        while True:
            if not authed and time.monotonic() > deadline:
                send_ws_json(sock, {"type": "auth_fail", "reason": "timeout"})
                break
            pending = bool(getattr(sock, "pending", lambda: 0)())
            ready, _, _ = select.select([sock], [], [], 1.0)
            if not ready and not pending:
                continue
            try:
                opcode, payload = read_ws_message(handler.rfile)
            except (ConnectionError, OSError, ValueError):
                break

            if opcode == 0x8:
                try:
                    send_ws_frame(sock, 0x8, payload[:2] if payload else b"")
                except OSError:
                    pass
                break
            if opcode == 0x9:
                send_ws_frame(sock, 0xA, payload)
                continue
            if opcode == 0xA:
                continue
            if opcode != 0x1:
                continue

            try:
                message = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(message, dict):
                continue

            if not authed:
                if STATE.pin_locked(client_ip):
                    send_ws_json(sock, {"type": "auth_fail", "reason": "locked"})
                    break
                if message.get("type") != "auth":
                    send_ws_json(sock, {"type": "auth_fail", "reason": "pin_required"})
                    continue
                offered = str(message.get("pin", "")).strip()
                pin_ok = len(offered) == len(STATE.pin) and secrets.compare_digest(
                    offered, STATE.pin
                )
                if pin_ok:
                    authed = True
                    if counted_unauth:
                        with STATE.lock:
                            STATE.unauth_sockets = max(0, STATE.unauth_sockets - 1)
                        counted_unauth = False
                    STATE.clear_pin_failures(client_ip)
                    with STATE.lock:
                        previous = STATE.active_sock
                        STATE.active_sock = sock
                    if previous is not None and previous is not sock:
                        try:
                            send_ws_json(previous, {"type": "replaced"})
                            previous.close()
                        except OSError:
                            pass
                    send_ws_json(sock, {"type": "auth_ok"})
                    send_ws_json(sock, shortcuts_message())
                    try:
                        prime_mouse_input()
                    except OSError:
                        pass
                else:
                    time.sleep(PIN_FAIL_DELAY_SEC)
                    locked = STATE.record_pin_failure(client_ip)
                    send_ws_json(
                        sock,
                        {"type": "auth_fail", "reason": "locked" if locked else "bad_pin"},
                    )
                    break
                continue

            try:
                handle_input_message(message)
            except OSError:
                send_ws_json(sock, {"type": "error", "reason": "input_failed"})
    finally:
        with STATE.lock:
            if STATE.active_sock is sock:
                STATE.active_sock = None
            if counted_unauth:
                STATE.unauth_sockets = max(0, STATE.unauth_sockets - 1)
        try:
            sock.close()
        except OSError:
            pass


class PhonePadServer(ThreadingHTTPServer):
    allow_reuse_address = False


class PhonePadHandler(BaseHTTPRequestHandler):
    server_version = f"PhonePad/{APP_VERSION}"

    def log_message(self, format: str, *args) -> None:
        if sys.stderr is None:
            return
        sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/ws":
            handle_websocket(self)
            return

        if path == "/api/info":
            if not is_loopback(self):
                self.send_error(403, "Host info is local only")
                return
            self._send_json(STATE.info())
            return

        if path == "/qr.svg":
            if not is_loopback(self):
                self.send_error(403, "QR code is local only")
                return
            url = STATE.urls[0] if STATE.urls else f"http://127.0.0.1:{STATE.port}/"
            self._send_bytes(to_svg(url).encode("utf-8"), "image/svg+xml")
            return

        if path in STATIC_FILES:
            self._send_static(STATIC_FILES[path])
            return

        self.send_error(404, "Not found")

    def _send_json(self, payload: dict) -> None:
        self._send_bytes(
            json.dumps(payload).encode("utf-8"),
            "application/json; charset=utf-8",
        )

    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")

    def _send_bytes(self, body: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, name: str) -> None:
        target = (STATIC_DIR / name).resolve()
        if STATIC_DIR.resolve() not in target.parents and target != STATIC_DIR.resolve():
            self.send_error(404, "Not found")
            return
        if not target.is_file():
            self.send_error(404, "Not found")
            return
        data = target.read_bytes()
        content_type = CONTENT_TYPES.get(target.suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(data)


def start_server() -> tuple[list[PhonePadServer], str]:
    port = PORT_START
    addresses = local_ipv4_addresses()
    lan_ip = preferred_lan_ip(addresses)
    urls = [f"http://{lan_ip}:{port}/"]
    for ip in addresses:
        url = f"http://{ip}:{port}/"
        if url not in urls:
            urls.append(url)

    STATE.port = port
    STATE.urls = urls
    STATE.lan_ip = lan_ip

    servers: list[PhonePadServer] = []
    hosts = [LOOPBACK_HOST]
    if lan_ip != LOOPBACK_HOST:
        hosts.append(lan_ip)
    for host in hosts:
        server = PhonePadServer((host, port), PhonePadHandler)
        thread = threading.Thread(
            target=server.serve_forever, name=f"phonepad-http-{host}", daemon=True
        )
        thread.start()
        servers.append(server)
    return servers, urls[0]


def stop_server(servers: list[PhonePadServer] | PhonePadServer) -> None:
    group = servers if isinstance(servers, list) else [servers]
    for server in group:
        server.shutdown()
        server.server_close()


def run() -> None:
    if sys.platform != "win32":
        raise SystemExit("PhonePad currently supports Windows only.")
    if ctypes.sizeof(INPUT) not in {28, 40}:
        raise SystemExit(f"Unexpected INPUT size: {ctypes.sizeof(INPUT)}")

    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    lan_ip = preferred_lan_ip(local_ipv4_addresses())
    if port_in_use(PORT_START, LOOPBACK_HOST) or (
        lan_ip != LOOPBACK_HOST and port_in_use(PORT_START, lan_ip)
    ):
        if existing_phonepad(PORT_START):
            if focus_existing_window():
                return
            raise SystemExit(
                "PhonePad is already running. Close the other PhonePad window before starting a new one."
            )
        raise SystemExit(
            f"Port {PORT_START} is already in use. Close the other program and try again."
        )

    servers, url = start_server()
    try:
        run_host_window(
            STATE.pin,
            url,
            BASE_DIR / "icon.ico",
            STATE.shortcuts,
            save_and_push_shortcuts,
        )
    finally:
        stop_server(servers)


def main() -> None:
    try:
        run()
    except SystemExit as exc:
        message = exc.code if isinstance(exc.code, str) else None
        if message:
            show_error(message)
            raise SystemExit(1) from None
        raise
    except Exception as exc:
        show_error(str(exc) or "PhonePad could not start.")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
