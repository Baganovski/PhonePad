import io
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import server
import shortcuts


def masked_frame(payload: bytes, opcode: int = 0x1, fin: bool = True) -> bytes:
    mask = b"\x01\x02\x03\x04"
    header = bytearray()
    header.append((0x80 if fin else 0x00) | opcode)
    header.append(0x80 | len(payload))
    masked = bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
    return bytes(header) + mask + masked


class PhonePadServerTests(unittest.TestCase):
    def setUp(self) -> None:
        server.STATE.pin = "1234"
        server.STATE.port = 8780
        server.STATE.lan_ip = "192.168.4.78"
        server.STATE.urls = ["http://192.168.4.78:8780/"]
        server.STATE.pin_failures.clear()
        server.STATE.global_failures = 0
        server.STATE.global_lock_until = 0.0
        server.STATE.unauth_sockets = 0
        server.STATE.active_sock = None

    def test_info_hides_pin(self) -> None:
        info = server.STATE.info()
        self.assertEqual(info["app"], "PhonePad")
        self.assertEqual(info["version"], "1.0.0")
        self.assertNotIn("pin", info)

    def test_origin_allowed(self) -> None:
        self.assertTrue(server.STATE.origin_allowed("http://192.168.4.78:8780"))
        self.assertTrue(server.STATE.origin_allowed("http://127.0.0.1:8780"))
        self.assertFalse(server.STATE.origin_allowed("http://evil.example"))
        self.assertFalse(server.STATE.origin_allowed("https://192.168.4.78:8780"))
        self.assertFalse(server.STATE.origin_allowed(""))

    def test_pin_lockout(self) -> None:
        ip = "192.168.4.76"
        locked = False
        for _ in range(server.PIN_MAX_FAILURES):
            locked = server.STATE.record_pin_failure(ip)
        self.assertTrue(locked)
        self.assertTrue(server.STATE.pin_locked(ip))
        server.STATE.clear_pin_failures(ip)
        self.assertFalse(server.STATE.pin_locked(ip))

    def test_text_limit_constant(self) -> None:
        self.assertEqual(server.MAX_TEXT_CHARS, 8000)
        self.assertGreater(server.MAX_TEXT_CHARS, 200)

    def test_print_screen_key_mapped(self) -> None:
        self.assertEqual(server.VK["PrintScreen"], 0x2C)
        self.assertIn(0x2C, server.EXTENDED_VK)

    def test_volume_keys_mapped(self) -> None:
        self.assertEqual(server.VK["VolumeDown"], 0xAE)
        self.assertEqual(server.VK["VolumeUp"], 0xAF)
        self.assertEqual(server.VK["VolumeMute"], 0xAD)
        self.assertIn(0xAE, server.EXTENDED_VK)
        self.assertIn(0xAF, server.EXTENDED_VK)
        self.assertIn(0xAD, server.EXTENDED_VK)

    def test_brightness_steps_stay_in_range(self) -> None:
        self.assertEqual(server.stepped_brightness(40, 1), 50)
        self.assertEqual(server.stepped_brightness(40, -1), 30)
        self.assertEqual(server.stepped_brightness(4, -1), 0)
        self.assertEqual(server.stepped_brightness(96, 1), 100)

    def test_brightness_keys_queue_a_step(self) -> None:
        with patch.object(server, "queue_brightness_step") as queued:
            server.handle_input_message({"type": "key", "key": "BrightnessDown"})
            server.handle_input_message({"type": "key", "key": "BrightnessUp"})
        queued.assert_any_call(-1)
        queued.assert_any_call(1)

    def test_switchable_window_rejects_empty(self) -> None:
        self.assertFalse(server.is_switchable_window(0))

    def test_back_forward_buttons_mapped(self) -> None:
        self.assertEqual(server.XBUTTON1, 0x0001)
        self.assertEqual(server.XBUTTON2, 0x0002)
        self.assertEqual(server.MOUSEEVENTF_XDOWN, 0x0080)
        self.assertEqual(server.MOUSEEVENTF_XUP, 0x0100)

    def test_back_forward_click_messages(self) -> None:
        with patch.object(server, "mouse_button") as mouse_button:
            server.handle_input_message({"type": "button", "button": "back", "action": "click"})
            server.handle_input_message({"type": "button", "button": "forward", "action": "click"})
            server.handle_input_message({"type": "button", "button": "back", "action": "down"})
        self.assertEqual(
            mouse_button.call_args_list,
            [
                unittest.mock.call("back", "click"),
                unittest.mock.call("forward", "click"),
            ],
        )

    def _virtual_desktop_metrics(self, metric: int) -> int:
        return {
            server.SM_XVIRTUALSCREEN: -1920,
            server.SM_YVIRTUALSCREEN: 0,
            server.SM_CXVIRTUALSCREEN: 4480,
            server.SM_CYVIRTUALSCREEN: 1440,
        }[metric]

    def _mouse_events(self, batches: list[list[server.INPUT]]) -> list[tuple[int, int, int]]:
        events: list[tuple[int, int, int]] = []
        for batch in batches:
            for item in batch:
                events.append(
                    (int(item.union.mi.dwFlags), int(item.union.mi.dx), int(item.union.mi.dy))
                )
        return events

    def test_left_click_primes_with_virtual_desktop_move(self) -> None:
        batches: list[list[server.INPUT]] = []
        move_flags = (
            server.MOUSEEVENTF_MOVE | server.MOUSEEVENTF_ABSOLUTE | server.MOUSEEVENTF_VIRTUALDESK
        )
        with (
            patch.object(server, "cursor_pos", return_value=(100, 200)),
            patch.object(server.user32, "GetSystemMetrics", side_effect=self._virtual_desktop_metrics),
            patch.object(server, "_send", side_effect=lambda inputs: batches.append(list(inputs))),
        ):
            expected_x, expected_y = server._absolute_virtual_pos(100, 200)
            server.handle_input_message({"type": "button", "button": "left", "action": "click"})
        events = self._mouse_events(batches)
        self.assertEqual(
            events,
            [
                (move_flags, expected_x, expected_y),
                (server.MOUSEEVENTF_LEFTDOWN, 0, 0),
                (move_flags, expected_x, expected_y),
                (server.MOUSEEVENTF_LEFTUP, 0, 0),
            ],
        )

    def test_prime_mouse_input_sends_virtual_desktop_move(self) -> None:
        batches: list[list[server.INPUT]] = []
        move_flags = (
            server.MOUSEEVENTF_MOVE | server.MOUSEEVENTF_ABSOLUTE | server.MOUSEEVENTF_VIRTUALDESK
        )
        with (
            patch.object(server, "cursor_pos", return_value=(-1800, 40)),
            patch.object(server.user32, "GetSystemMetrics", side_effect=self._virtual_desktop_metrics),
            patch.object(server, "_send", side_effect=lambda inputs: batches.append(list(inputs))),
        ):
            expected_x, expected_y = server._absolute_virtual_pos(-1800, 40)
            server.prime_mouse_input()
        self.assertEqual(self._mouse_events(batches), [(move_flags, expected_x, expected_y)])

    def test_masked_fragmented_message(self) -> None:
        first = masked_frame(b'{"type":', fin=False)
        second = masked_frame(b'"auth"}', opcode=0x0, fin=True)
        opcode, payload = server.read_ws_message(io.BytesIO(first + second))
        self.assertEqual(opcode, 0x1)
        self.assertEqual(payload, b'{"type":"auth"}')

    def test_unmasked_frame_rejected(self) -> None:
        frame = bytes([0x81, 0x01, 0x7B])
        with self.assertRaises(ValueError):
            server.read_ws_frame(io.BytesIO(frame))

    def _ws_handler(self, key: str = "dGhlIHNhbXBsZSBub25jZQ==", sendall=None):
        class FakeSock:
            def __init__(self) -> None:
                self.closed = False

            def setsockopt(self, *args) -> None:
                return None

            def sendall(self, data: bytes) -> None:
                if sendall is not None:
                    sendall(data)

            def close(self) -> None:
                self.closed = True

        class FakeHandler:
            def __init__(self) -> None:
                self.headers = {
                    "Sec-WebSocket-Key": key,
                    "Upgrade": "websocket",
                    "Origin": "http://192.168.4.78:8780",
                }
                self.connection = FakeSock()
                self.client_address = ("192.168.4.76", 54321)
                self.close_connection = False
                self.rfile = io.BytesIO()
                self.errors: list[tuple[int, str]] = []

            def send_error(self, code: int, message: str) -> None:
                self.errors.append((code, message))

        return FakeHandler()

    def test_bad_websocket_key_releases_unauth_socket(self) -> None:
        handler = self._ws_handler(key="not-ascii-\xff")
        with self.assertRaises(UnicodeEncodeError):
            server.handle_websocket(handler)
        self.assertEqual(server.STATE.unauth_sockets, 0)
        self.assertTrue(handler.connection.closed)

    def test_failed_websocket_handshake_releases_unauth_socket(self) -> None:
        def boom(_data: bytes) -> None:
            raise OSError("handshake failed")

        handler = self._ws_handler(sendall=boom)
        with self.assertRaises(OSError):
            server.handle_websocket(handler)
        self.assertEqual(server.STATE.unauth_sockets, 0)
        self.assertTrue(handler.connection.closed)

    def test_pin_is_four_digits(self) -> None:
        self.assertEqual(server.PIN_DIGITS, 4)
        fresh = server.PhonePadState()
        self.assertEqual(len(fresh.pin), 4)
        self.assertTrue(fresh.pin.isdigit())

    def test_recordable_keys_mapped(self) -> None:
        self.assertEqual(server.VK["1"], ord("1"))
        self.assertEqual(server.VK["F5"], 0x74)
        self.assertEqual(server.VK["Insert"], 0x2D)
        self.assertIn("Comma", server.VK)
        self.assertIn(0x2D, server.EXTENDED_VK)

    def test_shortcuts_message_uses_saved_pages(self) -> None:
        server.STATE.shortcuts = shortcuts.default_layout()
        payload = server.shortcuts_message()
        self.assertEqual(payload["type"], "shortcuts")
        self.assertEqual(len(payload["pages"]), 1)
        self.assertEqual(len(payload["pages"][0]["buttons"]), 10)
        self.assertEqual(payload["pages"][0]["buttons"][4]["action"]["type"], "none")
        self.assertEqual(payload["pages"][0]["buttons"][4]["label"], "")


class ShortcutLayoutTests(unittest.TestCase):
    def test_default_layout_matches_current_pages(self) -> None:
        layout = shortcuts.normalize_layout(shortcuts.default_layout())
        self.assertEqual(len(layout["pages"]), 1)
        buttons = layout["pages"][0]["buttons"]
        self.assertEqual(len(buttons), 10)
        for button in buttons:
            self.assertEqual(button["label"], "")
            self.assertEqual(button["action"], {"type": "none"})

    def test_old_page_button_becomes_editable(self) -> None:
        layout = shortcuts.normalize_layout(
            {
                "pages": [
                    {
                        "buttons": [
                            {"label": "A", "action": {"type": "key", "key": "a"}},
                            {},
                            {},
                            {},
                            {"label": "1/2", "action": {"type": "page"}},
                        ]
                    },
                    {"buttons": [{"label": "B", "action": {"type": "key", "key": "b"}}]},
                ]
            }
        )
        buttons = layout["pages"][0]["buttons"]
        self.assertEqual(len(layout["pages"]), 1)
        self.assertEqual(buttons[0]["label"], "A")
        self.assertEqual(buttons[4]["action"], {"type": "none"})
        self.assertEqual(buttons[4]["label"], "")

    def test_invalid_layout_falls_back_to_default(self) -> None:
        layout = shortcuts.normalize_layout({"pages": []})
        self.assertEqual(len(layout["pages"]), 1)
        self.assertEqual(layout["pages"][0]["buttons"][0]["label"], "")
        self.assertEqual(layout["pages"][0]["buttons"][0]["action"], {"type": "none"})

    def test_missing_file_loads_blank_buttons(self) -> None:
        folder = os.path.join(os.path.dirname(__file__), "_shortcut_tmp")
        os.makedirs(folder, exist_ok=True)
        path = Path(folder) / "missing-shortcuts.json"
        try:
            loaded = shortcuts.load_shortcuts(path)
            buttons = loaded["pages"][0]["buttons"]
            self.assertEqual(len(buttons), 10)
            self.assertTrue(all(button["label"] == "" for button in buttons))
            self.assertTrue(all(button["action"] == {"type": "none"} for button in buttons))
        finally:
            if os.path.isdir(folder):
                for name in os.listdir(folder):
                    os.remove(os.path.join(folder, name))
                os.rmdir(folder)

    def test_colour_and_border_limits(self) -> None:
        layout = shortcuts.normalize_layout(
            {
                "pages": [
                    {
                        "buttons": [
                            {
                                "label": "Esc",
                                "action": {"type": "key", "key": "Escape"},
                                "bg": "red",
                                "fg": "#GGHHII",
                                "borderWidth": 99,
                                "borderColor": "#abc",
                            }
                        ]
                    }
                ]
            }
        )
        button = layout["pages"][0]["buttons"][0]
        self.assertEqual(button["bg"], shortcuts.DEFAULT_BG)
        self.assertEqual(button["fg"], shortcuts.DEFAULT_FG)
        self.assertEqual(button["borderWidth"], shortcuts.MAX_BORDER)
        self.assertEqual(button["borderColor"], shortcuts.DEFAULT_BORDER)

    def test_save_and_load_round_trip(self) -> None:
        folder = os.path.join(os.path.dirname(__file__), "_shortcut_tmp")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "shortcuts.json")
        try:
            saved = shortcuts.save_shortcuts(
                Path(path),
                {"pages": [shortcuts.default_layout()["pages"][0]]},
            )
            loaded = shortcuts.load_shortcuts(Path(path))
            self.assertEqual(saved["pages"][0]["buttons"][9]["label"], "")
            self.assertEqual(loaded, saved)
            leftovers = [name for name in os.listdir(folder) if name.endswith(".tmp")]
            self.assertEqual(leftovers, [])
        finally:
            if os.path.isdir(folder):
                for name in os.listdir(folder):
                    os.remove(os.path.join(folder, name))
                os.rmdir(folder)

    def test_failed_save_keeps_previous_file(self) -> None:
        folder = os.path.join(os.path.dirname(__file__), "_shortcut_tmp")
        os.makedirs(folder, exist_ok=True)
        path = Path(folder) / "shortcuts.json"
        try:
            original_layout = shortcuts.default_layout()
            original_layout["pages"][0]["buttons"][0]["label"] = "Keep"
            original = shortcuts.save_shortcuts(path, original_layout)
            changed = shortcuts.default_layout()
            changed["pages"][0]["buttons"][0]["label"] = "Changed"
            with patch("shortcuts.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    shortcuts.save_shortcuts(path, changed)
            loaded = shortcuts.load_shortcuts(path)
            self.assertEqual(loaded, original)
            self.assertEqual(loaded["pages"][0]["buttons"][0]["label"], "Keep")
        finally:
            if os.path.isdir(folder):
                for name in os.listdir(folder):
                    os.remove(os.path.join(folder, name))
                os.rmdir(folder)

    def test_long_label_limit(self) -> None:
        layout = shortcuts.normalize_layout(
            {
                "pages": [
                    {
                        "buttons": [
                            {
                                "label": "Ctrl+Shift+Alt+F12 extra",
                                "action": {"type": "combo", "keys": ["Control", "Shift", "Alt", "F12"]},
                            }
                        ]
                    }
                ]
            }
        )
        self.assertEqual(shortcuts.MAX_LABEL, 24)
        self.assertEqual(layout["pages"][0]["buttons"][0]["label"], "Ctrl+Shift+Alt+F12 extra")

    def test_label_can_keep_two_lines(self) -> None:
        layout = shortcuts.normalize_layout(
            {
                "pages": [
                    {
                        "buttons": [
                            {"label": "Bright\nDown", "action": {"type": "key", "key": "BrightnessDown"}},
                        ]
                    }
                ]
            }
        )
        self.assertEqual(layout["pages"][0]["buttons"][0]["label"], "Bright\nDown")
        self.assertEqual(shortcuts.clean_label("One\nTwo\nThree"), "One\nTwo Three")


class ShortcutRecordingTests(unittest.TestCase):
    def test_numlock_state_is_not_treated_as_win(self) -> None:
        import host_ui

        event = type("Event", (), {"state": 0x0008})()
        with patch.object(host_ui, "key_is_down", return_value=False):
            self.assertEqual(host_ui.modifiers_from_event(event, set()), [])

    def test_held_win_is_recorded(self) -> None:
        import host_ui

        event = type("Event", (), {"state": 0})()
        with patch.object(host_ui, "key_is_down", return_value=False):
            self.assertEqual(host_ui.modifiers_from_event(event, {"Win"}), ["Win"])

    def test_word_labels_use_the_same_starting_size(self) -> None:
        import host_ui

        self.assertEqual(
            host_ui.preview_label_style({"label": "Backspace", "action": {"type": "key", "key": "Backspace"}}),
            (14, False),
        )
        self.assertEqual(
            host_ui.preview_label_style({"label": "⌫", "action": {"type": "key", "key": "Backspace"}}),
            (18, False),
        )
        self.assertEqual(
            host_ui.preview_label_style({"label": "Change window", "action": {"type": "switch_window"}}),
            (14, False),
        )

    def test_long_label_shrinks_to_fit(self) -> None:
        import tkinter as tk

        import host_ui

        root = tk.Tk()
        root.withdraw()
        try:
            font, wrap, text = host_ui.fitted_label_font(
                "Backspace",
                "Segoe UI",
                14,
                "bold",
                48,
                28,
                False,
            )
            self.assertLessEqual(font[1], 14)
            self.assertTrue(text)
            self.assertTrue(wrap or font[1] < 14)
        finally:
            root.destroy()

    def test_combo_auto_label_stays_readable(self) -> None:
        import host_ui

        label = host_ui.auto_button_label(
            {"type": "combo", "keys": ["Control", "Shift", "l"]}
        )
        self.assertEqual(label, "Ctrl+Shift+L")
        self.assertLessEqual(len(label), 24)


class ConnectScreenTests(unittest.TestCase):
    def test_connect_screen_shows_wifi_notice_and_license(self) -> None:
        import host_ui

        window = host_ui.HostWindow(
            "1234",
            "http://127.0.0.1:8780/",
            Path(__file__).resolve().parents[1] / "icon.ico",
            shortcuts.default_layout(),
            lambda layout: layout,
        )
        window.root.withdraw()
        try:
            window._show_tab("connect")
            self.assertEqual(
                window.info_wifi.cget("text"),
                "Use only on your home Wi-Fi, and close PhonePad when you have finished.",
            )
            self.assertEqual(window.info_version.cget("text"), "Version 1.0.0")
            self.assertEqual(window.info_license.cget("text"), "MIT License")
            footer_labels = window.info_footer.pack_slaves()
            self.assertEqual(footer_labels, [window.info_version, window.info_license])
            padx = window.info_license.pack_info()["padx"]
            left_pad = padx[0] if isinstance(padx, tuple) else int(str(padx).split()[0])
            self.assertEqual(int(left_pad), 32)
        finally:
            window.root.destroy()


class ShortcutEditorSaveTests(unittest.TestCase):
    def _window(self, saved: list) -> object:
        import host_ui

        window = host_ui.HostWindow(
            "1234",
            "http://127.0.0.1:8780/",
            Path(__file__).resolve().parents[1] / "icon.ico",
            shortcuts.default_layout(),
            lambda layout: saved.append(layout) or layout,
        )
        window.root.withdraw()
        window._show_tab("shortcuts")
        return window

    def test_save_button_keeps_typed_label_and_border(self) -> None:
        saved: list = []
        window = self._window(saved)
        try:
            window._set_label_editor("Notes")
            window.border_var.set(3)
            window._save_editor()
            button = window.layout["pages"][0]["buttons"][0]
            self.assertEqual(button["label"], "Notes")
            self.assertEqual(button["borderWidth"], 3)
            self.assertTrue(saved)
            self.assertEqual(saved[-1]["pages"][0]["buttons"][0]["label"], "Notes")
        finally:
            window.root.destroy()

    def test_clicking_away_saves_pending_label(self) -> None:
        saved: list = []
        window = self._window(saved)
        try:
            window._set_label_editor("Away")
            window._on_label_commit()
            self.assertEqual(window.layout["pages"][0]["buttons"][0]["label"], "Away")
            self.assertEqual(saved[-1]["pages"][0]["buttons"][0]["label"], "Away")
        finally:
            window.root.destroy()

    def test_selecting_another_button_keeps_pending_label(self) -> None:
        saved: list = []
        window = self._window(saved)
        try:
            window._set_label_editor("Hello")
            window._select_slot(1)
            self.assertEqual(window.layout["pages"][0]["buttons"][0]["label"], "Hello")
            self.assertEqual(saved[-1]["pages"][0]["buttons"][0]["label"], "Hello")
        finally:
            window.root.destroy()

    def test_close_writes_pending_label(self) -> None:
        saved: list = []
        window = self._window(saved)
        window._set_label_editor("Keep me")
        window._on_close()
        self.assertTrue(saved)
        self.assertEqual(saved[-1]["pages"][0]["buttons"][0]["label"], "Keep me")

    def test_saved_layout_loads_from_disk(self) -> None:
        folder = os.path.join(os.path.dirname(__file__), "_shortcut_tmp")
        os.makedirs(folder, exist_ok=True)
        path = Path(folder) / "shortcuts.json"
        saved: list = []
        window = self._window(saved)
        try:
            window._set_label_editor("Disk")
            window._save_editor()
            shortcuts.save_shortcuts(path, window.layout)
            loaded = shortcuts.load_shortcuts(path)
            self.assertEqual(loaded["pages"][0]["buttons"][0]["label"], "Disk")
        finally:
            window.root.destroy()
            if os.path.isdir(folder):
                for name in os.listdir(folder):
                    os.remove(os.path.join(folder, name))
                os.rmdir(folder)


class ShortcutPickerTests(unittest.TestCase):
    def _window(self, saved: list) -> object:
        import host_ui

        window = host_ui.HostWindow(
            "1234",
            "http://127.0.0.1:8780/",
            Path(__file__).resolve().parents[1] / "icon.ico",
            shortcuts.default_layout(),
            lambda layout: saved.append(layout) or layout,
        )
        window.root.withdraw()
        window._show_tab("shortcuts")
        return window

    def test_picker_lists_unrecordable_actions(self) -> None:
        import host_ui

        saved: list = []
        window = self._window(saved)
        try:
            labels = [
                window.pick_menu.entrycget(index, "label")
                for index in range(window.pick_menu.index("end") + 1)
            ]
            self.assertEqual(
                labels,
                [
                    "Change window",
                    "Escape",
                    "Volume mute",
                    "Volume down",
                    "Volume up",
                    "Brightness down",
                    "Brightness up",
                    "Print screen",
                ],
            )
            self.assertEqual(window.pick_btn._text, "Pick action")
            self.assertEqual(
                host_ui.PICKER_KEYS,
                (
                    ("Escape", "Escape"),
                    ("Volume mute", "VolumeMute"),
                    ("Volume down", "VolumeDown"),
                    ("Volume up", "VolumeUp"),
                    ("Brightness down", "BrightnessDown"),
                    ("Brightness up", "BrightnessUp"),
                    ("Print screen", "PrintScreen"),
                ),
            )
        finally:
            window.root.destroy()

    def test_picker_saves_change_window_and_keys(self) -> None:
        saved: list = []
        window = self._window(saved)
        try:
            window._set_switch_window()
            button = window.layout["pages"][0]["buttons"][0]
            self.assertEqual(button["action"], {"type": "switch_window"})
            self.assertEqual(button["label"], "Change window")

            expected = (
                ("Escape", "Esc"),
                ("VolumeMute", "Mute"),
                ("VolumeDown", "Vol-"),
                ("VolumeUp", "Vol+"),
                ("BrightnessDown", "Brt-"),
                ("BrightnessUp", "Brt+"),
                ("PrintScreen", "Print"),
            )
            for slot, (key, label) in enumerate(expected, start=1):
                window._select_slot(slot)
                window._set_picked_key(key)
                button = window.layout["pages"][0]["buttons"][slot]
                self.assertEqual(button["action"], {"type": "key", "key": key})
                self.assertEqual(button["label"], label)
            self.assertTrue(saved)
            self.assertEqual(
                saved[-1]["pages"][0]["buttons"][7]["action"],
                {"type": "key", "key": "PrintScreen"},
            )
        finally:
            window.root.destroy()

    def test_picker_keeps_an_existing_label(self) -> None:
        saved: list = []
        window = self._window(saved)
        try:
            window._set_label_editor("Quiet")
            window._set_picked_key("VolumeMute")
            button = window.layout["pages"][0]["buttons"][0]
            self.assertEqual(button["label"], "Quiet")
            self.assertEqual(button["action"], {"type": "key", "key": "VolumeMute"})
        finally:
            window.root.destroy()

    def test_enter_puts_the_label_on_two_lines(self) -> None:
        saved: list = []
        window = self._window(saved)
        try:
            window._set_label_editor("Bright")
            window._on_label_return()
            window.label_entry.insert("insert", "Down")
            window._save_editor()
            button = window.layout["pages"][0]["buttons"][0]
            self.assertEqual(button["label"], "Bright\nDown")
            window._on_label_return()
            self.assertEqual(window._label_editor_value().count("\n"), 1)
        finally:
            window.root.destroy()

    def test_escape_still_cancels_recording(self) -> None:
        saved: list = []
        window = self._window(saved)
        try:
            window._start_recording()
            event = type("Event", (), {"keysym": "Escape", "state": 0})()
            window._on_key_press(event)
            self.assertFalse(window.recording)
            button = window.layout["pages"][0]["buttons"][0]
            self.assertEqual(button["action"], {"type": "none"})
            self.assertEqual(button["label"], "")
            if saved:
                self.assertEqual(saved[-1]["pages"][0]["buttons"][0]["action"], {"type": "none"})
        finally:
            window.root.destroy()


if __name__ == "__main__":
    unittest.main()
