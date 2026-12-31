(() => {
  const pinScreen = document.getElementById("pinScreen");
  const padScreen = document.getElementById("padScreen");
  const pinForm = document.getElementById("pinForm");
  const pinInput = document.getElementById("pinInput");
  const pinError = document.getElementById("pinError");
  const statusLabel = document.getElementById("statusLabel");
  const trackpad = document.getElementById("trackpad");
  const keyboardSheet = document.getElementById("keyboardSheet");
  const keysPage = document.getElementById("keysPage");
  const typeInput = document.getElementById("typeInput");
  const typeSendBtn = document.getElementById("typeSendBtn");
  const undoBtn = document.getElementById("undoBtn");
  const redoBtn = document.getElementById("redoBtn");
  const padScroll = document.getElementById("padScroll");
  const padScrollSideBtn = document.getElementById("padScrollSideBtn");
  const padScrollTrack = document.getElementById("padScrollTrack");
  const sensInput = document.getElementById("sensInput");
  const speedLabel = document.getElementById("speedLabel");
  const layoutBtn = document.getElementById("layoutBtn");
  const SCROLL_SIDE_KEY = "phonepad-scroll-side";
  const LAYOUT_KEY = "phonepad-layout";

  const TAP_MS = 280;
  const TWO_FINGER_TAP_MS = 360;
  const TWO_FINGER_HOLD_MS = TWO_FINGER_TAP_MS;
  const TAP_SLOP = 14;
  const TWO_FINGER_TAP_SLOP = 22;
  const TWO_FINGER_HOLD_SLOP = 44;
  const NAV_SWIPE_SLOP = 56;
  const SCROLL_SCALE = 1.6;
  const TYPE_LINE_HEIGHT = 22;
  const TYPE_MAX_LINES = 5;
  const TYPE_MIN_HEIGHT = 44;
  const TYPE_MAX_HEIGHT = TYPE_MIN_HEIGHT + TYPE_LINE_HEIGHT * (TYPE_MAX_LINES - 1);
  const SPEED_SLOW = 2.8;
  const SPEED_FAST = 5.2 * 1.4;
  const SPEED_RATIO = (SPEED_FAST / SPEED_SLOW) ** (1 / 3);
  const SPEED_LEVELS = [
    { name: "Slow", sensitivity: SPEED_SLOW },
    { name: "Normal", sensitivity: SPEED_SLOW * SPEED_RATIO },
    { name: "Fast", sensitivity: SPEED_SLOW * SPEED_RATIO ** 2 },
    { name: "Faster", sensitivity: SPEED_FAST },
  ];

  let socket = null;
  let authed = false;
  let sessionPin = "";
  let reconnectTimer = 0;
  let reconnectAttempts = 0;
  let wakeLock = null;
  let sensitivity = SPEED_LEVELS[2].sensitivity;
  let leftoverX = 0;
  let leftoverY = 0;
  let typeComposing = false;

  const pointers = new Map();
  let gesture = null;
  let sawTwoFingers = false;
  let padHoldTimer = 0;
  let padHolding = false;
  let twoFingerHoldTimer = 0;
  let padLayoutDeferred = false;

  function wsUrl() {
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    return `${protocol}//${location.host}/ws`;
  }

  function send(payload) {
    if (!socket || socket.readyState !== WebSocket.OPEN || !authed) {
      return;
    }
    socket.send(JSON.stringify(payload));
  }

  function setStatus(text) {
    statusLabel.textContent = text;
    statusLabel.hidden = text === "Connected";
  }

  function showPin(message) {
    releasePadHold();
    authed = false;
    padScreen.hidden = true;
    pinScreen.hidden = false;
    pinError.hidden = !message;
    pinError.textContent = message || "";
    pinInput.focus();
  }

  function showPad() {
    pinInput.blur();
    pinScreen.hidden = true;
    padScreen.hidden = false;
    setStatus("Connected");
    hideTypeKeyboard();
    requestWakeLock();
    rememberClosedViewport();
    resizeTypeInput();
    syncViewport();
    syncPadScrollVisibility();
    fitAllKeyLabels();
  }

  function dismissPhoneKeypad() {
    if (document.activeElement === pinInput || document.activeElement === typeInput) {
      document.activeElement.blur();
    }
    pinInput.blur();
    typeInput.blur();
  }

  let lastViewportHeight = window.visualViewport ? window.visualViewport.height : window.innerHeight;
  let lastInnerHeight = window.innerHeight;
  let closedViewportHeight = lastViewportHeight;
  let closedInnerHeight = lastInnerHeight;
  let releasingTypeFocus = false;
  let typeKeyboardHoldTimer = 0;
  let typeKeyboardWatchTimer = 0;
  const TYPE_KEYBOARD_HOLD_MS = 180;
  const TYPE_KEYBOARD_WATCH_MS = 160;
  const KEYBOARD_VIEWPORT_DELTA = 80;

  function currentViewportHeight() {
    return window.visualViewport ? window.visualViewport.height : window.innerHeight;
  }

  function rememberClosedViewport() {
    const height = currentViewportHeight();
    const inner = window.innerHeight;
    if (
      closedViewportHeight - height > KEYBOARD_VIEWPORT_DELTA ||
      closedInnerHeight - inner > KEYBOARD_VIEWPORT_DELTA
    ) {
      return;
    }
    closedViewportHeight = height;
    closedInnerHeight = inner;
  }

  function viewportGrewEnough(height, inner) {
    return height - lastViewportHeight > 120 || inner - lastInnerHeight > 120;
  }

  function padGestureActive() {
    return pointers.size > 0 || gesture !== null;
  }

  function deferPadLayoutIfGesturing() {
    if (!padGestureActive()) {
      return false;
    }
    padLayoutDeferred = true;
    return true;
  }

  function stopTypeKeyboardWatch() {
    if (typeKeyboardWatchTimer) {
      window.clearInterval(typeKeyboardWatchTimer);
      typeKeyboardWatchTimer = 0;
    }
  }

  function startTypeKeyboardWatch() {
    if (typeKeyboardWatchTimer) {
      return;
    }
    typeKeyboardWatchTimer = window.setInterval(() => {
      syncTypeKeyboardState();
    }, TYPE_KEYBOARD_WATCH_MS);
  }

  function typeKeyboardDismissedByOs() {
    return osKeyboardSeen && !osKeyboardLikelyVisible() && !holdingTypeKeyboard;
  }

  function typeKeyboardShouldStayOpen() {
    if (holdingTypeKeyboard || osKeyboardLikelyVisible()) {
      return true;
    }
    if (typeKeyboardDismissedByOs()) {
      return false;
    }
    return !osKeyboardSeen && typeKeyboardOpen;
  }

  function syncTypeKeyboardState() {
    const height = currentViewportHeight();
    const inner = window.innerHeight;
    const typeFocused = document.activeElement === typeInput || typeKeyboardOpen;
    noteOsKeyboardVisible();
    if (
      !releasingTypeFocus &&
      typeFocused &&
      viewportGrewEnough(height, inner)
    ) {
      scheduleTypeKeyboardHoldCheck();
    } else if (!viewportGrewEnough(height, inner) && osKeyboardLikelyVisible()) {
      cancelTypeKeyboardHoldCheck();
    }
    lastViewportHeight = height;
    lastInnerHeight = inner;
    if (
      typeKeyboardDismissedByOs() &&
      !typeComposing &&
      (typeKeyboardOpen || document.activeElement === typeInput)
    ) {
      hideTypeKeyboard();
      return;
    }
    if (!typeKeyboardOpen && !osKeyboardLikelyVisible()) {
      rememberClosedViewport();
    }
    if (typeKeyboardOpen || document.activeElement === typeInput) {
      startTypeKeyboardWatch();
    } else {
      stopTypeKeyboardWatch();
    }
  }

  function syncViewport() {
    syncTypeKeyboardState();
    if (deferPadLayoutIfGesturing()) {
      return;
    }
    const viewport = window.visualViewport;
    if (!viewport || padScreen.hidden) {
      padScreen.style.height = "";
      padScreen.style.transform = "";
      padScreen.classList.remove("os-keyboard");
      return;
    }
    padScreen.style.height = `${viewport.height}px`;
    padScreen.style.transform = viewport.offsetTop ? `translateY(${viewport.offsetTop}px)` : "";
    const keyboardVisible =
      typeKeyboardOpen &&
      (osKeyboardLikelyVisible() ||
        holdingTypeKeyboard ||
        (!osKeyboardSeen && document.activeElement === typeInput));
    padScreen.classList.toggle("os-keyboard", Boolean(keyboardVisible));
    window.scrollTo(0, 0);
    syncPadScrollVisibility();
  }

  const HOLD_REPEAT_KEYS = new Set([
    "Backspace",
    "ArrowUp",
    "ArrowDown",
    "ArrowLeft",
    "ArrowRight",
    "VolumeDown",
    "VolumeUp",
    "BrightnessDown",
    "BrightnessUp",
  ]);
  const EMPTY_SHORTCUT = {
    label: "",
    action: { type: "none" },
    bg: "#1a1a1a",
    fg: "#ffffff",
    borderWidth: 0,
    borderColor: "#ffffff",
  };
  const DEFAULT_SHORTCUTS = {
    pages: [
      {
        buttons: Array.from({ length: 10 }, () => ({ ...EMPTY_SHORTCUT, action: { type: "none" } })),
      },
    ],
  };
  let shortcutPages = DEFAULT_SHORTCUTS.pages;
  const KEY_HOLD_DELAY_MS = 380;
  const KEY_REPEAT_MS = 70;
  let keyHoldTimer = 0;
  let keyRepeatTimer = 0;
  let keyHoldPointerId = null;

  function stopKeyRepeat() {
    if (keyHoldTimer) {
      window.clearTimeout(keyHoldTimer);
      keyHoldTimer = 0;
    }
    if (keyRepeatTimer) {
      window.clearInterval(keyRepeatTimer);
      keyRepeatTimer = 0;
    }
    keyHoldPointerId = null;
  }

  function sendLaptopKey(key) {
    send({ type: "key", key });
  }

  function startKeyRepeat(pointerId, key) {
    stopKeyRepeat();
    keyHoldPointerId = pointerId;
    sendLaptopKey(key);
    keyHoldTimer = window.setTimeout(() => {
      keyHoldTimer = 0;
      keyRepeatTimer = window.setInterval(() => {
        sendLaptopKey(key);
      }, KEY_REPEAT_MS);
    }, KEY_HOLD_DELAY_MS);
  }

  let typeKeyboardOpen = false;
  let holdingTypeKeyboard = false;
  let osKeyboardSeen = false;

  function cancelTypeKeyboardHoldCheck() {
    if (typeKeyboardHoldTimer) {
      window.clearTimeout(typeKeyboardHoldTimer);
      typeKeyboardHoldTimer = 0;
    }
  }

  function noteOsKeyboardVisible() {
    if (osKeyboardLikelyVisible()) {
      osKeyboardSeen = true;
    }
  }

  function scheduleTypeKeyboardHoldCheck() {
    if (typeKeyboardHoldTimer) {
      return;
    }
    typeKeyboardHoldTimer = window.setTimeout(() => {
      typeKeyboardHoldTimer = 0;
      if (holdingTypeKeyboard || osKeyboardLikelyVisible()) {
        typeKeyboardOpen = true;
        noteOsKeyboardVisible();
        if (document.activeElement !== typeInput) {
          keepTypeKeyboard();
        }
        return;
      }
      if (!osKeyboardSeen && document.activeElement === typeInput) {
        typeKeyboardOpen = true;
        return;
      }
      if (typeComposing) {
        scheduleTypeKeyboardHoldCheck();
        return;
      }
      hideTypeKeyboard();
    }, TYPE_KEYBOARD_HOLD_MS);
  }

  function blurTypeInput() {
    releasingTypeFocus = true;
    typeInput.blur();
    if (document.activeElement === typeInput) {
      typeInput.setAttribute("readonly", "readonly");
      typeInput.blur();
      typeInput.removeAttribute("readonly");
    }
    releasingTypeFocus = false;
  }

  function hideTypeKeyboard() {
    cancelTypeKeyboardHoldCheck();
    stopTypeKeyboardWatch();
    typeKeyboardOpen = false;
    holdingTypeKeyboard = false;
    osKeyboardSeen = false;
    typeComposing = false;
    blurTypeInput();
    rememberClosedViewport();
    syncViewport();
  }

  function markTypeKeyboardOpen() {
    typeKeyboardOpen = true;
    noteOsKeyboardVisible();
    startTypeKeyboardWatch();
  }

  function osKeyboardLikelyVisible() {
    const height = currentViewportHeight();
    const inner = window.innerHeight;
    const viewport = window.visualViewport;
    const overlayInset = viewport
      ? Math.max(0, inner - viewport.height - viewport.offsetTop)
      : 0;
    return (
      closedViewportHeight - height > KEYBOARD_VIEWPORT_DELTA ||
      closedInnerHeight - inner > KEYBOARD_VIEWPORT_DELTA ||
      overlayInset > KEYBOARD_VIEWPORT_DELTA
    );
  }

  function beginHoldTypeKeyboard() {
    if (typeKeyboardDismissedByOs()) {
      if (typeKeyboardOpen || document.activeElement === typeInput) {
        hideTypeKeyboard();
      }
      return;
    }
    if (typeKeyboardOpen || document.activeElement === typeInput) {
      holdingTypeKeyboard = true;
      typeKeyboardOpen = true;
    }
  }

  function keepTypeKeyboard() {
    if (padScreen.classList.contains("pad-only")) {
      hideTypeKeyboard();
      return;
    }
    if (typeKeyboardDismissedByOs()) {
      hideTypeKeyboard();
      return;
    }
    if (!typeKeyboardOpen && !holdingTypeKeyboard) {
      holdingTypeKeyboard = false;
      return;
    }
    typeKeyboardOpen = true;
    if (document.activeElement !== typeInput) {
      releasingTypeFocus = true;
      typeInput.focus({ preventScroll: true });
      releasingTypeFocus = false;
    }
    window.setTimeout(() => {
      holdingTypeKeyboard = false;
    }, 350);
    syncViewport();
  }

  function isTypeFieldTarget(target) {
    return target === typeInput || (target instanceof Node && typeInput.contains(target));
  }

  function isSendButtonTarget(target) {
    return target === typeSendBtn || (target instanceof Node && typeSendBtn.contains(target));
  }

  function isSpeedSliderTarget(target) {
    return target === sensInput || (target instanceof Node && sensInput.contains(target));
  }

  function isLayoutButtonTarget(target) {
    return target === layoutBtn || (target instanceof Node && layoutBtn.contains(target));
  }

  async function requestWakeLock() {
    try {
      if (navigator.wakeLock) {
        wakeLock = await navigator.wakeLock.request("screen");
      }
    } catch (_err) {
      wakeLock = null;
    }
  }

  function clearReconnect() {
    if (reconnectTimer) {
      window.clearTimeout(reconnectTimer);
      reconnectTimer = 0;
    }
    reconnectAttempts = 0;
  }

  function scheduleReconnect() {
    if (!sessionPin || reconnectAttempts >= 4) {
      sessionPin = "";
      showPin("Connection lost. Enter the PIN to reconnect.");
      return;
    }
    reconnectAttempts += 1;
    setStatus("Reconnecting");
    reconnectTimer = window.setTimeout(() => {
      reconnectTimer = 0;
      connect(sessionPin, true);
    }, 400 * reconnectAttempts);
  }

  function connect(pin, retrying) {
    if (socket) {
      socket.onclose = null;
      socket.close();
    }
    if (!retrying) {
      clearReconnect();
      pinError.hidden = true;
    }
    const next = new WebSocket(wsUrl());
    socket = next;
    next.addEventListener("open", () => {
      if (socket !== next) {
        return;
      }
      next.send(JSON.stringify({ type: "auth", pin }));
    });
    next.addEventListener("message", (event) => {
      if (socket !== next) {
        return;
      }
      let message;
      try {
        message = JSON.parse(event.data);
      } catch (_err) {
        return;
      }
      if (message.type === "auth_ok") {
        authed = true;
        sessionPin = pin;
        clearReconnect();
        showPad();
      } else if (message.type === "shortcuts") {
        applyShortcuts(message);
      } else if (message.type === "auth_fail") {
        const reason = message.reason;
        sessionPin = "";
        clearReconnect();
        if (reason === "locked") {
          showPin("Too many wrong PINs. Wait a few minutes and try again.");
        } else if (reason === "timeout") {
          showPin("Connection timed out. Enter the PIN to try again.");
        } else {
          showPin("Wrong PIN. Check the number on the TV.");
        }
        next.close();
      } else if (message.type === "replaced") {
        authed = false;
        sessionPin = "";
        clearReconnect();
        showPin("Another phone took over this session.");
      }
    });
    next.addEventListener("close", () => {
      if (socket !== next) {
        return;
      }
      stopKeyRepeat();
      releasePadHold();
      if (authed || retrying) {
        authed = false;
        scheduleReconnect();
      }
    });
  }

  pinForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const pin = pinInput.value.trim();
    if (!/^\d{4}$/.test(pin)) {
      pinError.hidden = false;
      pinError.textContent = "Enter the 4-digit PIN.";
      return;
    }
    connect(pin);
  });

  function applySpeed(level) {
    const index = Math.min(Math.max(Number(level) || 3, 1), 4) - 1;
    const speed = SPEED_LEVELS[index];
    sensInput.value = String(index + 1);
    sensInput.setAttribute("aria-valuetext", speed.name);
    speedLabel.textContent = speed.name;
    sensitivity = speed.sensitivity;
  }

  applySpeed(sensInput.value);
  sensInput.addEventListener("input", () => {
    applySpeed(sensInput.value);
  });

  let padOnly = false;

  function applyPadLayout(nextPadOnly, persist) {
    padOnly = Boolean(nextPadOnly);
    padScreen.classList.toggle("pad-only", padOnly);
    layoutBtn.setAttribute("aria-pressed", padOnly ? "true" : "false");
    layoutBtn.setAttribute(
      "aria-label",
      padOnly ? "Show shortcuts and type box" : "Show trackpad only"
    );
    if (persist) {
      try {
        localStorage.setItem(LAYOUT_KEY, padOnly ? "pad" : "full");
      } catch (_err) {
        /* Ignore private-mode storage failures. */
      }
    }
    if (padOnly) {
      hideTypeKeyboard();
    }
    if (!padScreen.hidden) {
      syncViewport();
      syncPadScrollVisibility();
      if (!padOnly) {
        fitAllKeyLabels();
      }
    }
  }

  try {
    applyPadLayout(localStorage.getItem(LAYOUT_KEY) === "pad", false);
  } catch (_err) {
    applyPadLayout(false, false);
  }

  function swallowLayoutToggle(event) {
    event.preventDefault();
    event.stopPropagation();
  }

  layoutBtn.addEventListener("pointerdown", (event) => {
    swallowLayoutToggle(event);
    beginHoldTypeKeyboard();
  });
  layoutBtn.addEventListener("pointerup", (event) => {
    swallowLayoutToggle(event);
    applyPadLayout(!padOnly, true);
    if (!padOnly) {
      keepTypeKeyboard();
    }
  });
  layoutBtn.addEventListener("pointercancel", (event) => {
    swallowLayoutToggle(event);
    keepTypeKeyboard();
  });
  layoutBtn.addEventListener("click", swallowLayoutToggle);
  sensInput.addEventListener("pointerdown", () => {
    beginHoldTypeKeyboard();
  });
  sensInput.addEventListener("pointerup", () => {
    keepTypeKeyboard();
  });
  sensInput.addEventListener("pointercancel", () => {
    keepTypeKeyboard();
  });
  sensInput.addEventListener("change", () => {
    keepTypeKeyboard();
  });

  function pointerList() {
    return [...pointers.values()];
  }

  function clearPadHoldTimer() {
    if (padHoldTimer) {
      window.clearTimeout(padHoldTimer);
      padHoldTimer = 0;
    }
  }

  function clearTwoFingerHoldTimer() {
    if (twoFingerHoldTimer) {
      window.clearTimeout(twoFingerHoldTimer);
      twoFingerHoldTimer = 0;
    }
  }

  function releasePadHold() {
    clearPadHoldTimer();
    clearTwoFingerHoldTimer();
    if (!padHolding) {
      return;
    }
    padHolding = false;
    send({ type: "button", button: "left", action: "up" });
  }

  function capturePadPointer(pointerId) {
    try {
      trackpad.setPointerCapture(pointerId);
    } catch (_err) {
      /* Keep the gesture even if this pointer can no longer be captured. */
    }
  }

  function resetPadGestureState() {
    releasePadHold();
    pointers.clear();
    gesture = null;
    sawTwoFingers = false;
    leftoverX = 0;
    leftoverY = 0;
    clearNavReady();
  }

  function dropStalePadPointers(event) {
    if (pointers.size === 0) {
      return;
    }
    if (!event.isPrimary && !pointers.has(event.pointerId)) {
      return;
    }
    resetPadGestureState();
  }

  function flushPadLayout() {
    if (padGestureActive() || !padLayoutDeferred) {
      return;
    }
    padLayoutDeferred = false;
    syncViewport();
    syncPadScrollVisibility();
    fitAllKeyLabels();
  }

  function beginPadHold() {
    padHoldTimer = 0;
    if (!gesture || gesture.kind !== "pending" || gesture.moved || pointers.size !== 1) {
      return;
    }
    gesture.kind = "hold";
    padHolding = true;
    send({ type: "button", button: "left", action: "down" });
  }

  function armPadHold() {
    clearPadHoldTimer();
    padHoldTimer = window.setTimeout(beginPadHold, TAP_MS);
  }

  function clearNavReady() {
    trackpad.classList.remove("nav-ready");
  }

  function beginTwoFingerHold() {
    twoFingerHoldTimer = 0;
    if (
      !gesture ||
      gesture.kind !== "two" ||
      gesture.moved ||
      gesture.scroll ||
      pointers.size < 2
    ) {
      return;
    }
    const mid = midpoint(pointerList());
    gesture.kind = "two-hold";
    gesture.moved = true;
    gesture.holdX = mid.x;
    gesture.holdY = mid.y;
    gesture.lastX = mid.x;
    gesture.lastY = mid.y;
    trackpad.classList.add("nav-ready");
  }

  function armTwoFingerHold() {
    clearTwoFingerHoldTimer();
    twoFingerHoldTimer = window.setTimeout(beginTwoFingerHold, TWO_FINGER_HOLD_MS);
  }

  function sendNavSwipe(dx) {
    send({ type: "button", button: dx < 0 ? "back" : "forward", action: "click" });
  }

  function startGesture() {
    const points = pointerList();
    const now = performance.now();
    clearNavReady();
    if (points.length === 1) {
      clearTwoFingerHoldTimer();
      gesture = {
        kind: "pending",
        startX: points[0].x,
        startY: points[0].y,
        lastX: points[0].x,
        lastY: points[0].y,
        startTime: now,
        moved: false,
      };
      armPadHold();
    } else if (points.length >= 2) {
      releasePadHold();
      sawTwoFingers = true;
      const mid = midpoint(points);
      gesture = {
        kind: "two",
        startX: mid.x,
        startY: mid.y,
        lastX: mid.x,
        lastY: mid.y,
        startTime: now,
        moved: false,
        scroll: false,
        navFired: false,
      };
      armTwoFingerHold();
    }
  }

  function midpoint(points) {
    return {
      x: (points[0].x + points[1].x) / 2,
      y: (points[0].y + points[1].y) / 2,
    };
  }

  function moveCursor(dx, dy) {
    leftoverX += dx * sensitivity;
    leftoverY += dy * sensitivity;
    const sendX = leftoverX | 0;
    const sendY = leftoverY | 0;
    leftoverX -= sendX;
    leftoverY -= sendY;
    if (sendX || sendY) {
      send({ type: "move", dx: sendX, dy: sendY });
    }
  }

  trackpad.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    dropStalePadPointers(event);
    capturePadPointer(event.pointerId);
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    startGesture();
  });

  trackpad.addEventListener("pointermove", (event) => {
    if (!pointers.has(event.pointerId) || !gesture) {
      return;
    }
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const points = pointerList();

    if (points.length === 1 && (gesture.kind === "pending" || gesture.kind === "move" || gesture.kind === "hold")) {
      const dx = event.clientX - gesture.lastX;
      const dy = event.clientY - gesture.lastY;
      const dist = Math.hypot(event.clientX - gesture.startX, event.clientY - gesture.startY);
      gesture.lastX = event.clientX;
      gesture.lastY = event.clientY;
      if (gesture.kind !== "hold" && dist > TAP_SLOP) {
        clearPadHoldTimer();
        gesture.moved = true;
        gesture.kind = "move";
      }
      if (gesture.kind === "move" || gesture.kind === "hold") {
        moveCursor(dx, dy);
      }
      return;
    }

    if (points.length >= 2 && (gesture.kind === "two-hold" || gesture.kind === "nav")) {
      const mid = midpoint(points);
      const dx = mid.x - gesture.holdX;
      const dy = mid.y - gesture.holdY;
      gesture.lastX = mid.x;
      gesture.lastY = mid.y;
      if (!gesture.navFired && Math.abs(dx) >= NAV_SWIPE_SLOP && Math.abs(dx) > Math.abs(dy)) {
        gesture.navFired = true;
        gesture.kind = "nav";
        sendNavSwipe(dx);
      }
      return;
    }

    if (points.length >= 2 && gesture.kind === "two") {
      const mid = midpoint(points);
      const dx = mid.x - gesture.lastX;
      const dy = mid.y - gesture.lastY;
      const dist = Math.hypot(mid.x - gesture.startX, mid.y - gesture.startY);
      gesture.lastX = mid.x;
      gesture.lastY = mid.y;
      if (dist > TWO_FINGER_HOLD_SLOP) {
        clearTwoFingerHoldTimer();
        gesture.moved = true;
        gesture.scroll = true;
      } else if (dist > TWO_FINGER_TAP_SLOP) {
        gesture.moved = true;
      }
      if (gesture.scroll) {
        send({
          type: "scroll",
          dx: Math.round(-dx * SCROLL_SCALE * 8),
          dy: Math.round(-dy * SCROLL_SCALE * 8),
        });
      }
    }
  });

  function endPointer(event) {
    if (!pointers.has(event.pointerId)) {
      return;
    }
    pointers.delete(event.pointerId);
    if (!gesture) {
      return;
    }
    const elapsed = performance.now() - gesture.startTime;
    if (pointers.size === 0) {
      const twoFingerTap = sawTwoFingers || gesture.kind === "two";
      const tapLimit = twoFingerTap ? TWO_FINGER_TAP_MS : TAP_MS;
      if (padHolding) {
        releasePadHold();
      } else {
        clearPadHoldTimer();
        clearTwoFingerHoldTimer();
        if (!gesture.moved && elapsed <= tapLimit) {
          if (twoFingerTap) {
            send({ type: "button", button: "right", action: "click" });
          } else {
            send({ type: "button", button: "left", action: "click" });
          }
        }
      }
      gesture = null;
      sawTwoFingers = false;
      leftoverX = 0;
      leftoverY = 0;
      clearNavReady();
      flushPadLayout();
      keepTypeKeyboard();
    } else if (!sawTwoFingers && gesture.kind !== "two") {
      startGesture();
    }
  }

  trackpad.addEventListener("pointerup", endPointer);
  trackpad.addEventListener("pointercancel", endPointer);
  trackpad.addEventListener("lostpointercapture", endPointer);

  function bindPadCombo(element, keys) {
    const swallow = (event) => {
      event.preventDefault();
      event.stopPropagation();
    };
    element.addEventListener("pointerdown", (event) => {
      swallow(event);
    });
    element.addEventListener("pointermove", swallow);
    element.addEventListener("pointerup", (event) => {
      swallow(event);
      send({ type: "combo", keys });
      keepTypeKeyboard();
    });
    element.addEventListener("pointercancel", (event) => {
      swallow(event);
      keepTypeKeyboard();
    });
    element.addEventListener("click", swallow);
  }

  bindPadCombo(undoBtn, ["Control", "z"]);
  bindPadCombo(redoBtn, ["Control", "y"]);

  let padScrollSide = "right";
  let padScrollPointerId = null;
  let padScrollLastY = 0;
  const PAD_SCROLL_MIN_HEIGHT = 160;
  const PAD_SCROLL_MIN_ROOM = 120;
  const PAD_HINT_GAP = 8;
  const padHint = trackpad.querySelector("p");

  function hintFitsPad(padRect, undoTop) {
    if (!padHint) {
      return true;
    }
    const hintRect = padHint.getBoundingClientRect();
    return (
      hintRect.height > 0 &&
      hintRect.top >= padRect.top + PAD_HINT_GAP &&
      hintRect.bottom <= undoTop - PAD_HINT_GAP
    );
  }

  function syncPadScrollVisibility() {
    if (padScreen.hidden) {
      return;
    }
    if (deferPadLayoutIfGesturing()) {
      return;
    }
    const padRect = trackpad.getBoundingClientRect();
    const undoTop = undoBtn.getBoundingClientRect().top;
    const room = undoTop - padRect.top;
    trackpad.classList.remove("scroll-hidden");
    const tooSmall =
      padRect.height < PAD_SCROLL_MIN_HEIGHT ||
      room < PAD_SCROLL_MIN_ROOM ||
      !hintFitsPad(padRect, undoTop);
    padScroll.hidden = tooSmall;
    trackpad.classList.toggle("scroll-hidden", tooSmall);
    if (tooSmall) {
      padScrollPointerId = null;
      padScroll.classList.remove("is-scrolling");
    }
  }

  function applyPadScrollSide(side) {
    padScrollSide = side === "left" ? "left" : "right";
    padScroll.dataset.side = padScrollSide;
    const nextSide = padScrollSide === "right" ? "left" : "right";
    padScrollSideBtn.setAttribute("aria-label", `Move scroll bar to the ${nextSide}`);
    padScrollSideBtn.querySelector("path").setAttribute(
      "d",
      padScrollSide === "right" ? "M14 6 8 12l6 6" : "M10 6l6 6-6 6"
    );
    try {
      localStorage.setItem(SCROLL_SIDE_KEY, padScrollSide);
    } catch (_err) {
      /* Ignore private-mode storage failures. */
    }
  }

  try {
    applyPadScrollSide(localStorage.getItem(SCROLL_SIDE_KEY) || "right");
  } catch (_err) {
    applyPadScrollSide("right");
  }

  function swallowPadScroll(event) {
    event.preventDefault();
    event.stopPropagation();
  }

  padScrollSideBtn.addEventListener("pointerdown", (event) => {
    swallowPadScroll(event);
  });
  padScrollSideBtn.addEventListener("pointerup", (event) => {
    swallowPadScroll(event);
    applyPadScrollSide(padScrollSide === "right" ? "left" : "right");
    keepTypeKeyboard();
  });
  padScrollSideBtn.addEventListener("pointercancel", (event) => {
    swallowPadScroll(event);
    keepTypeKeyboard();
  });
  padScrollSideBtn.addEventListener("click", swallowPadScroll);

  padScrollTrack.addEventListener("pointerdown", (event) => {
    swallowPadScroll(event);
    try {
      padScrollTrack.setPointerCapture(event.pointerId);
    } catch (_err) {
      /* Keep scrolling even if this pointer can no longer be captured. */
    }
    padScrollPointerId = event.pointerId;
    padScrollLastY = event.clientY;
    padScroll.classList.add("is-scrolling");
  });
  padScrollTrack.addEventListener("pointermove", (event) => {
    if (padScrollPointerId !== event.pointerId) {
      return;
    }
    swallowPadScroll(event);
    const dy = event.clientY - padScrollLastY;
    padScrollLastY = event.clientY;
    if (dy) {
      send({
        type: "scroll",
        dx: 0,
        dy: Math.round(-dy * SCROLL_SCALE * 8),
      });
    }
  });
  function endPadScroll(event) {
    if (padScrollPointerId !== event.pointerId) {
      return;
    }
    swallowPadScroll(event);
    padScrollPointerId = null;
    padScroll.classList.remove("is-scrolling");
    keepTypeKeyboard();
  }
  padScrollTrack.addEventListener("pointerup", endPadScroll);
  padScrollTrack.addEventListener("pointercancel", endPadScroll);

  if (window.ResizeObserver) {
    new ResizeObserver(syncPadScrollVisibility).observe(trackpad);
  }
  syncPadScrollVisibility();

  typeInput.addEventListener("focus", () => {
    markTypeKeyboardOpen();
    lastViewportHeight = window.visualViewport ? window.visualViewport.height : window.innerHeight;
    lastInnerHeight = window.innerHeight;
    cancelTypeKeyboardHoldCheck();
    resizeTypeInput();
    syncViewport();
  });
  typeInput.addEventListener("blur", () => {
    if (releasingTypeFocus) {
      syncViewport();
      return;
    }
    if (holdingTypeKeyboard) {
      window.requestAnimationFrame(() => {
        if (holdingTypeKeyboard) {
          keepTypeKeyboard();
        }
      });
      scheduleTypeKeyboardHoldCheck();
      return;
    }
    if (typeKeyboardOpen) {
      if (typeKeyboardDismissedByOs()) {
        hideTypeKeyboard();
        return;
      }
      scheduleTypeKeyboardHoldCheck();
      syncViewport();
      return;
    }
    typeKeyboardOpen = false;
    syncViewport();
  });

  padScreen.addEventListener(
    "pointerdown",
    (event) => {
      if (isSendButtonTarget(event.target)) {
        return;
      }
      if (!typeKeyboardOpen && document.activeElement !== typeInput) {
        return;
      }
      if (typeKeyboardDismissedByOs()) {
        hideTypeKeyboard();
        return;
      }
      beginHoldTypeKeyboard();
      if (
        !isTypeFieldTarget(event.target) &&
        !isSpeedSliderTarget(event.target) &&
        !isLayoutButtonTarget(event.target)
      ) {
        event.preventDefault();
      }
    },
    true
  );

  padScreen.addEventListener(
    "pointerup",
    () => {
      keepTypeKeyboard();
    },
    true
  );
  padScreen.addEventListener(
    "pointercancel",
    () => {
      keepTypeKeyboard();
    },
    true
  );

  keyboardSheet.addEventListener("pointerdown", (event) => {
    const button = event.target.closest("button");
    if (!button) {
      return;
    }
    event.preventDefault();
    if (HOLD_REPEAT_KEYS.has(button.dataset.key)) {
      button.setPointerCapture(event.pointerId);
      startKeyRepeat(event.pointerId, button.dataset.key);
    }
  });

  keyboardSheet.addEventListener("contextmenu", (event) => {
    event.preventDefault();
  });

  function applyButtonStyle(button, item) {
    button.style.setProperty("--btn-bg", item.bg || "#1a1a1a");
    button.style.setProperty("--btn-fg", item.fg || "#ffffff");
    button.style.setProperty("--btn-border-width", `${Number(item.borderWidth) || 0}px`);
    button.style.setProperty("--btn-border", item.borderColor || "#ffffff");
  }

  const KEY_LABEL_MAX = 14;
  const KEY_LABEL_MIN = 8;
  const ARROW_LABEL_MAX = 22;
  const BACKSPACE_LABEL_MAX = 18;

  function preferredKeyFontSize(item) {
    const action = item.action || {};
    const label = String(item.label || "");
    if (action.type === "key" && String(action.key || "").startsWith("Arrow") && label.length <= 2) {
      return ARROW_LABEL_MAX;
    }
    if (action.type === "key" && action.key === "Backspace" && label.length <= 2) {
      return BACKSPACE_LABEL_MAX;
    }
    return KEY_LABEL_MAX;
  }

  function keyLabelIsMultiline(button) {
    return String(button.textContent || "").includes("\n");
  }

  function buttonClassName(item) {
    const action = item.action || {};
    const label = String(item.label || "");
    if (action.type === "key" && String(action.key || "").startsWith("Arrow") && label.length <= 2) {
      return "key-arrow";
    }
    if (action.type === "key" && action.key === "Backspace" && label.length <= 2) {
      return "key-backspace";
    }
    return "";
  }

  function keyLabelFits(button) {
    return button.scrollWidth <= button.clientWidth + 1 && button.scrollHeight <= button.clientHeight + 1;
  }

  function fitKeyLabel(button) {
    const maxSize = Number(button.dataset.fontMax || KEY_LABEL_MAX);
    const multiline = keyLabelIsMultiline(button);
    button.style.whiteSpace = multiline ? "pre-line" : "nowrap";
    button.classList.remove("key-long");
    let size = maxSize;
    button.style.fontSize = `${size}px`;
    if (button.clientWidth < 8 || button.clientHeight < 8) {
      return;
    }
    while (size > KEY_LABEL_MIN && !keyLabelFits(button)) {
      size -= 1;
      button.style.fontSize = `${size}px`;
    }
    if (!keyLabelFits(button)) {
      button.classList.add("key-long");
      button.style.whiteSpace = multiline ? "pre-line" : "normal";
      size = Math.min(size, KEY_LABEL_MAX);
      button.style.fontSize = `${size}px`;
      while (size > KEY_LABEL_MIN && !keyLabelFits(button)) {
        size -= 1;
        button.style.fontSize = `${size}px`;
      }
    }
  }

  function fitAllKeyLabels() {
    keysPage.querySelectorAll("button").forEach((button) => {
      fitKeyLabel(button);
    });
  }

  function renderShortcutPage() {
    const pages = shortcutPages.length ? shortcutPages : DEFAULT_SHORTCUTS.pages;
    const page = pages[0] || DEFAULT_SHORTCUTS.pages[0];
    const buttons = Array.isArray(page.buttons) ? page.buttons : [];
    keysPage.replaceChildren();
    for (let row = 0; row < 2; row += 1) {
      const rowEl = document.createElement("div");
      rowEl.className = "key-row";
      for (let col = 0; col < 5; col += 1) {
        const slot = row * 5 + col;
        const item = buttons[slot] || { label: "", action: { type: "none" } };
        const button = document.createElement("button");
        button.type = "button";
        button.tabIndex = -1;
        const extraClass = buttonClassName(item);
        if (extraClass) {
          button.className = extraClass;
        }
        const action = item.action || {};
        button.dataset.fontMax = String(preferredKeyFontSize(item));
        button.textContent = item.label || "";
        if (action.type === "switch_window") {
          button.dataset.action = "switch-window";
        } else if (action.type === "key" && action.key) {
          button.dataset.key = action.key;
        } else if (action.type === "combo" && Array.isArray(action.keys)) {
          button.dataset.combo = action.keys.join(",");
        }
        applyButtonStyle(button, item);
        rowEl.append(button);
      }
      keysPage.append(rowEl);
    }
    fitAllKeyLabels();
  }

  function applyShortcuts(message) {
    const pages = Array.isArray(message.pages) ? message.pages.filter((page) => page && Array.isArray(page.buttons)) : [];
    shortcutPages = pages.length ? pages : DEFAULT_SHORTCUTS.pages;
    renderShortcutPage();
  }

  renderShortcutPage();

  keyboardSheet.addEventListener("pointerup", (event) => {
    const button = event.target.closest("button");
    if (!button) {
      return;
    }
    event.preventDefault();
    if (HOLD_REPEAT_KEYS.has(button.dataset.key)) {
      stopKeyRepeat();
    } else if (button.dataset.action === "switch-window") {
      send({ type: "switch_window" });
    } else if (button.dataset.key) {
      sendLaptopKey(button.dataset.key);
    } else if (button.dataset.combo) {
      send({ type: "combo", keys: button.dataset.combo.split(",") });
    }
    keepTypeKeyboard();
  });

  keyboardSheet.addEventListener("pointercancel", (event) => {
    if (keyHoldPointerId === event.pointerId) {
      stopKeyRepeat();
    }
    keepTypeKeyboard();
  });

  function resizeTypeInput() {
    typeInput.style.height = "auto";
    const next = Math.min(Math.max(typeInput.scrollHeight, TYPE_MIN_HEIGHT), TYPE_MAX_HEIGHT);
    typeInput.style.height = `${next}px`;
    typeInput.style.overflowY = typeInput.scrollHeight > TYPE_MAX_HEIGHT ? "auto" : "hidden";
  }

  function syncSendButton() {
    typeSendBtn.disabled = !typeInput.value;
  }

  function sendTextChunks(text) {
    for (let i = 0; i < text.length; i += 200) {
      send({ type: "text", text: text.slice(i, i + 200) });
    }
  }

  function sendComposeText() {
    const text = typeInput.value;
    if (!text) {
      return;
    }
    const lines = text.split("\n");
    lines.forEach((line, index) => {
      if (line) {
        sendTextChunks(line);
      }
      if (index < lines.length - 1) {
        sendLaptopKey("Enter");
      }
    });
    typeInput.value = "";
    typeComposing = false;
    resizeTypeInput();
    syncSendButton();
    if (typeKeyboardShouldStayOpen()) {
      keepTypeKeyboard();
      typeInput.focus({ preventScroll: true });
      return;
    }
    hideTypeKeyboard();
  }

  typeInput.addEventListener("input", () => {
    resizeTypeInput();
    syncSendButton();
  });
  typeInput.addEventListener("compositionstart", () => {
    typeComposing = true;
  });
  typeInput.addEventListener("compositionupdate", () => {
    typeComposing = true;
    resizeTypeInput();
    syncSendButton();
  });
  typeInput.addEventListener("compositionend", () => {
    typeComposing = false;
    resizeTypeInput();
    syncSendButton();
  });
  typeInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      window.requestAnimationFrame(resizeTypeInput);
    }
  });

  typeSendBtn.addEventListener("pointerdown", (event) => {
    event.stopPropagation();
    if (typeKeyboardShouldStayOpen()) {
      event.preventDefault();
      beginHoldTypeKeyboard();
      return;
    }
    hideTypeKeyboard();
  });
  typeSendBtn.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    sendComposeText();
    if (typeKeyboardShouldStayOpen()) {
      keepTypeKeyboard();
    }
  });

  resizeTypeInput();
  syncSendButton();

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState !== "visible") {
      stopKeyRepeat();
      releasePadHold();
      return;
    }
    if (authed) {
      requestWakeLock();
      syncViewport();
      fitAllKeyLabels();
    }
  });

  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", () => {
      syncViewport();
      if (!padGestureActive()) {
        fitAllKeyLabels();
      }
    });
    window.visualViewport.addEventListener("scroll", syncViewport);
  }
  window.addEventListener("resize", () => {
    resizeTypeInput();
    syncViewport();
    if (!padGestureActive()) {
      syncPadScrollVisibility();
      fitAllKeyLabels();
    }
  });
  window.addEventListener("orientationchange", () => {
    window.setTimeout(() => {
      const height = currentViewportHeight();
      const inner = window.innerHeight;
      if (!typeKeyboardOpen) {
        closedViewportHeight = height;
        closedInnerHeight = inner;
      } else {
        closedViewportHeight = Math.max(closedViewportHeight, height, window.screen.height || height);
        closedInnerHeight = Math.max(closedInnerHeight, inner, window.screen.height || inner);
      }
      lastViewportHeight = height;
      lastInnerHeight = inner;
      if (typeKeyboardOpen && osKeyboardSeen && !osKeyboardLikelyVisible() && !holdingTypeKeyboard) {
        hideTypeKeyboard();
      }
      resizeTypeInput();
      syncViewport();
      fitAllKeyLabels();
    }, 350);
  });

  pinInput.focus();
})();
