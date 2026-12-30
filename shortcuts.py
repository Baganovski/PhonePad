"""Saved PhonePad shortcut buttons for the phone keypad."""

from __future__ import annotations

import json
import os
import re
import tempfile
from copy import deepcopy
from pathlib import Path

BUTTON_COUNT = 10
MAX_LABEL = 24
MAX_LABEL_LINES = 2
MAX_BORDER = 8
MAX_COMBO_KEYS = 4
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

DEFAULT_BG = "#1a1a1a"
DEFAULT_FG = "#ffffff"
DEFAULT_BORDER = "#ffffff"

SHORTCUTS_NAME = "shortcuts.json"


def _style(
    bg: str = DEFAULT_BG,
    fg: str = DEFAULT_FG,
    border_width: int = 0,
    border_color: str = DEFAULT_BORDER,
) -> dict:
    return {
        "bg": bg,
        "fg": fg,
        "borderWidth": border_width,
        "borderColor": border_color,
    }


def _button(label: str, action: dict, **style: object) -> dict:
    payload = {"label": label, "action": action}
    payload.update(_style(**style) if style else _style())
    return payload


def empty_button() -> dict:
    return _button("", {"type": "none"})


def empty_page() -> dict:
    return {"buttons": [empty_button() for _ in range(BUTTON_COUNT)]}


def default_layout() -> dict:
    return {"pages": [empty_page()]}


def shortcuts_path(base_dir: Path) -> Path:
    return base_dir / SHORTCUTS_NAME


def _clean_color(value: object, fallback: str) -> str:
    text = str(value or "").strip()
    if COLOR_RE.fullmatch(text):
        return "#" + text[1:].lower()
    return fallback


def _clean_border_width(value: object) -> int:
    try:
        width = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, min(MAX_BORDER, width))


def clean_label(value: object, *, keep_open_line: bool = False) -> str:
    raw = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(part.split()) for part in raw.split("\n")]
    if not keep_open_line:
        while len(lines) > 1 and lines[-1] == "":
            lines.pop()
    if len(lines) > MAX_LABEL_LINES:
        extra = " ".join(line for line in lines[MAX_LABEL_LINES:] if line)
        lines = lines[:MAX_LABEL_LINES]
        if extra:
            lines[-1] = " ".join(part for part in (lines[-1], extra) if part)
    cleaned: list[str] = []
    remaining = MAX_LABEL
    for index, line in enumerate(lines[:MAX_LABEL_LINES]):
        if remaining <= 0:
            break
        if index:
            remaining -= 1
            if remaining <= 0:
                break
        piece = line[:remaining]
        remaining -= len(piece)
        cleaned.append(piece)
    if not keep_open_line:
        while len(cleaned) > 1 and cleaned[-1] == "":
            cleaned.pop()
    return "\n".join(cleaned)


def _clean_label(value: object) -> str:
    return clean_label(value)


def _clean_key_name(value: object) -> str:
    return str(value or "").strip()


def _clean_action(value: object) -> dict:
    if not isinstance(value, dict):
        return {"type": "none"}
    kind = str(value.get("type", "")).strip()
    if kind == "switch_window":
        return {"type": "switch_window"}
    if kind == "key":
        key = _clean_key_name(value.get("key"))
        if key:
            return {"type": "key", "key": key}
        return {"type": "none"}
    if kind == "combo":
        raw_keys = value.get("keys")
        if not isinstance(raw_keys, list):
            return {"type": "none"}
        keys = [_clean_key_name(item) for item in raw_keys[:MAX_COMBO_KEYS]]
        keys = [key for key in keys if key]
        if len(keys) == 1:
            return {"type": "key", "key": keys[0]}
        if len(keys) >= 2:
            return {"type": "combo", "keys": keys}
        return {"type": "none"}
    return {"type": "none"}


def _clean_button(value: object) -> dict:
    source = value if isinstance(value, dict) else {}
    raw_action = source.get("action")
    was_page = isinstance(raw_action, dict) and str(raw_action.get("type", "")).strip() == "page"
    return {
        "label": "" if was_page else _clean_label(source.get("label")),
        "action": {"type": "none"} if was_page else _clean_action(raw_action),
        "bg": _clean_color(source.get("bg"), DEFAULT_BG),
        "fg": _clean_color(source.get("fg"), DEFAULT_FG),
        "borderWidth": _clean_border_width(source.get("borderWidth")),
        "borderColor": _clean_color(source.get("borderColor"), DEFAULT_BORDER),
    }


def _buttons_from_layout(value: object) -> list:
    source = value if isinstance(value, dict) else {}
    raw_pages = source.get("pages")
    if isinstance(raw_pages, list) and raw_pages:
        first = raw_pages[0] if isinstance(raw_pages[0], dict) else {}
        raw_buttons = first.get("buttons")
        if isinstance(raw_buttons, list):
            return raw_buttons
    raw_buttons = source.get("buttons")
    return raw_buttons if isinstance(raw_buttons, list) else []


def normalize_layout(value: object) -> dict:
    buttons_in = _buttons_from_layout(value)
    if not buttons_in and not (isinstance(value, dict) and (value.get("pages") or value.get("buttons"))):
        return default_layout()
    buttons = []
    for slot in range(BUTTON_COUNT):
        item = buttons_in[slot] if slot < len(buttons_in) else None
        buttons.append(_clean_button(item))
    if not buttons_in:
        return default_layout()
    return {"pages": [{"buttons": buttons}]}


def load_shortcuts(path: Path) -> dict:
    if not path.is_file():
        return default_layout()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return default_layout()
    return normalize_layout(payload)


def save_shortcuts(path: Path, layout: object) -> dict:
    cleaned = normalize_layout(layout)
    payload = json.dumps(cleaned, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return cleaned


def copy_layout(layout: object) -> dict:
    return deepcopy(normalize_layout(layout))
