"""The Sara speaker app's screen and light sensor (same TCP port as her voice; see android/)."""
import socket
import threading
import time
import urllib.parse

import config

lux = -1.0  # the room's light from the phone, -1 when unknown


def command(line):
    # One line to the phone app, one line back ("ok", or the lux for LIGHT)
    host = urllib.parse.urlparse(config.PHONE).hostname
    with socket.create_connection((host, config.PHONE_SPEAKER_PORT), timeout=3) as s:
        s.settimeout(5)
        s.sendall((line.replace("\n", "\\n") + "\n").encode())
        return s.recv(64).decode().strip()


def dark():
    # The kitchen light is off: she keeps quiet like at night (her name still works)
    return 0 <= lux < config.DARK_LUX


def screen_text(state, timers, items):
    lines = [state]
    lines += [f"⏱ {label or 'טיימר'} {int(left) // 60}:{int(left) % 60:02d}" for left, label in timers]
    if items:
        lines.append("🛒 " + ", ".join(items))
    return "\n".join(lines)


def run(state):
    """Keeps the phone screen in step with state() -> text, and reads the light every 30 s."""
    global lux
    shown, sent, light_at = None, 0.0, 0.0
    while True:
        try:
            text = state()
            if text != shown or time.time() - sent > 30:  # resend now and then: the app may have restarted
                command("SHOW " + text)
                shown, sent = text, time.time()
            if time.time() - light_at > 30:
                lux, light_at = float(command("LIGHT")), time.time()
        except (OSError, ValueError):
            shown = None  # phone app not reachable (old version or off): try again soon
            time.sleep(10)
        time.sleep(1)


def start(state):
    if config.PHONE_SPEAKER:
        threading.Thread(target=run, args=(state,), daemon=True).start()


if __name__ == "__main__":
    assert screen_text("👂 מקשיבה", [(125, "פסטה")], ["חלב", "ביצים"]) == "👂 מקשיבה\n⏱ פסטה 2:05\n🛒 חלב, ביצים"
    lux = 2.0
    assert dark()
    lux = -1.0
    assert not dark()
    print("phone self-check ok")
