# PhonePad

Use an Android phone as the laptop trackpad and keyboard while the laptop is on the TV. The TV already shows the desktop, so the phone only sends mouse and keyboard input over the home Wi-Fi.

PhonePad runs on Windows with Python 3.10 or later, including Tcl/Tk. It uses the Python standard library only.

## Screenshots

The laptop window shows the Connect screen with the QR code and PIN, and the Shortcuts tab for editing the phone buttons. The PIN, QR code, and home Wi-Fi address in these pictures are blurred.

![PhonePad Connect screen on the laptop](photos/laptop-connect.png)

![PhonePad Shortcuts editor on the laptop](photos/laptop-shortcuts.png)

On the phone, enter the PIN, then use the full layout or trackpad only.

<p>
  <img src="photos/Screenshot_20261231-174306.png" alt="PhonePad PIN screen on the phone" width="240">
  <img src="photos/Screenshot_20261231-174317.png" alt="PhonePad trackpad and shortcut buttons on the phone" width="240">
  <img src="photos/Screenshot_20261231-174322.png" alt="PhonePad trackpad-only layout on the phone" width="240">
</p>

## Install

1. Install Python 3.10 or later from [python.org/downloads](https://www.python.org/downloads/). In the Windows installer, keep **tcl/tk and IDLE** selected, and tick **Add python.exe to PATH**.
2. Download this repository as a ZIP from GitHub and unzip it, or clone it with Git.
3. Open the PhonePad folder.

## Start

1. Connect the laptop and phone to the same Wi-Fi.
2. Double-click `Start PhonePad.bat` in this folder.
3. If Windows Firewall asks, allow Python on **private** networks.
4. The PhonePad window shows a QR code with the 4-digit PIN under it. Use the **Connect** tab for that screen, or the **Shortcuts** tab to change the phone shortcut buttons. The shortcut preview uses the same rounded buttons, colours, borders, and type as the phone.
5. Scan the QR code with the phone camera, open the page in Chrome, and enter the PIN. Chrome may say the page is not secure because PhonePad is served over HTTP on the home Wi-Fi. Browsers reserve the secure label for pages with a public HTTPS certificate. PhonePad still works as usual.

## Shortcut buttons

On the laptop, open the **Shortcuts** tab. The preview shows the phone keypad as it will look on the phone, including colours, borders, and label size. There is one page of 10 buttons in the same two rows. The buttons stay the same size; longer labels shrink so the text stays inside the key. A white ring marks the button you are editing and does not change the look saved for the phone.

- Click a button, then edit its label, colours, and border. Each colour row has a **Choose** button and a circle that shows the current colour. Press Enter in the label box to put the label on two lines.
- Click **Record shortcut**, then press the key or combo on the laptop keyboard. Escape cancels recording.
- **Pick action** opens a list for shortcuts recording cannot capture: **Change window**, **Escape**, **Volume mute**, **Volume down**, **Volume up**, **Brightness down**, **Brightness up**, and **Print screen**. Change window brings the next open window to the front. Brightness changes the laptop screen. **Clear** resets that button: blank label, no shortcut, default colours, and no border.
- Click **Save** to keep the selected button, including its label and border. Recording, colours, Clear, and Pick action also save straight away. If the phone is already connected, it updates immediately. Closing PhonePad, changing tabs, or picking another button also keeps any unsaved label or border. The next time the phone links, it uses the saved layout.

Keep the PhonePad window open while you use it. Close that window to stop PhonePad. If PhonePad is already running, starting it again brings the existing window forward.

The PIN stays the same until you restart PhonePad. Use it only on your home Wi-Fi, and stop PhonePad when you have finished. After 5 wrong PINs, that phone or computer has to wait a few minutes before it can try again. One phone can control the laptop at a time. If another phone enters the PIN, it takes over and the first phone is disconnected.

PhonePad is a trusted-LAN tool. Traffic is plain HTTP and `ws://`, so the PIN, typed text, and input events can be read by anyone who can watch the Wi-Fi. A correct PIN grants full keyboard and mouse control of the laptop, including the Windows key and arbitrary Unicode. Windows `SendInput` cannot drive elevated windows, such as an Administrator command prompt.

## Phone controls

- Drag on the pad to move the pointer. Speed has four settings: Slow, Normal, Fast, and Faster. It starts at Fast.
- Tap the button to the left of Speed to switch between the full layout and trackpad only. The full layout, with the shortcut keys and type box, is the default. Trackpad only hides those controls so the pad fills the screen. PhonePad remembers the last layout you chose.
- Tap to left-click. A pad tap still left-clicks while the phone keyboard is up.
- Tap and hold to press and hold the left mouse button. Keep holding and drag to select text or move a window, then lift to release.
- Two-finger tap to right-click.
- Two-finger drag to scroll.
- Tap and hold with two fingers, then swipe left to go back or swipe right to go forward.
- Swipe up or down on the scroll bar at the side of the trackpad to scroll. The bar is half the trackpad height and sits vertically in the centre of the space above Undo and Redo. On the left, its left side lines up with the left side of Undo. Tap the chevron at the top of that bar to move it to the other side. The scroll bar and the trackpad hint hide when the trackpad is too small.
- Tap the small **Undo** and **Redo** circles at the bottom left of the trackpad. Undo sends Ctrl+Z and Redo sends Ctrl+Y. If the phone keyboard is up, those buttons leave it open.
- The shortcut keys stay on screen under the trackpad in two rows of five. The first time you use PhonePad, they are blank. Change window brings the next open window to the front. Hold Backspace to keep deleting. Hold an arrow key to keep moving. Hold Volume down, Volume up, Brightness down, or Brightness up to keep changing that level. You can change these buttons from the laptop **Shortcuts** tab.
- Type or voice-type into the box under the shortcut keys. Extra text wraps onto new lines and the box grows, the same way it grows when you press Enter. After about five lines the box stops growing and scrolls. Tap **Send** to type that text on the laptop. Enter adds a new line and does not send.
- Tap the type box to bring up the phone keyboard. While the keyboard is up, tap **Send** to leave it open for the next message. After the keyboard is down, **Send** types the text and leaves the keyboard down. While the keyboard is up, using the trackpad, shortcut keys, Undo, Redo, the scroll bar, the speed slider, or the layout button leaves it open. Switching to trackpad only closes the phone keyboard. Hide it with the phone’s own keyboard control, such as Back or the hide-keyboard key. After the keyboard goes down, the type box is no longer focused.

## If the phone cannot connect

- Check that both devices are on the same Wi-Fi, not mobile data.
- Scan the QR code again, or type the URL shown under it, including the port number.
- Allow Python through Windows Firewall for private networks.
- Guest or isolated Wi-Fi networks often block phone-to-laptop connections.
- PhonePad cannot click or type into elevated windows. Close or lower those windows, or use the laptop keyboard and mouse for them.
