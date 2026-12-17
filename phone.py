"""The Sara speaker app's screen and light sensor (same TCP port as her voice; see android/).

The app says what it supports ("CAPS"); only those abilities are used, and the portal shows the rest as off.
An older app closes the socket on CAPS: then it is a speaker only.
"""
import socket
import threading
import time
import urllib.parse

import config

lux = -1.0  # the room's light from the phone, -1 when unknown
caps = set()  # what the phone app supports now: speaker, screen, light; empty when unreachable


def command(line):
    # One line to the phone app, one line back ("ok", the lux for LIGHT, the abilities for CAPS)
    host = urllib.parse.urlparse(config.PHONE).hostname
    with socket.create_connection((host, config.PHONE_SPEAKER_PORT), timeout=3) as s:
        s.settimeout(5)
        s.sendall((line.replace("\n", "\\n") + "\n").encode())
        return s.recv(64).decode().strip()


def check():
    # Asks the app what it can do. Reachable but silent on CAPS = the first version: speaker only.
    global caps
    try:
        answer = command("CAPS")
        caps = (set(answer.split()) if answer else {"speaker"}) | (caps & WEBCAM)
    except OSError:
        caps = caps & WEBCAM  # the speaker app is off, IP Webcam's sensors may still work
    return caps


moved_at = 0.0  # last time IP Webcam's own motion detection saw movement


WEBCAM = {"motion", "webcam_light"}  # abilities that come from IP Webcam's sensors, not from our app


def webcam_sensors():
    # IP Webcam's sensors (needs motion detection and data logging on there): {"motion_active": 0/1, "light": lux}.
    # Missing keys mean the phone does not report them: then the Mac does as before (detects every frame).
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(config.PHONE + "/sensors.json?sense=motion_active,light", timeout=3) as r:
            d = json.load(r)
        return {k: v["data"][-1][1][0] for k, v in d.items() if v.get("data")}
    except (OSError, ValueError, IndexError, TypeError, KeyError):
        return {}


def still():
    # Nothing moved for a minute by the phone's own detection: the Mac can skip its detection model.
    # Without phone motion support this is never True, so the old way (detect every frame) stays.
    return "motion" in caps and time.time() - moved_at > 60


def dark():
    # The kitchen light is off: she keeps quiet like at night (her name still works)
    return bool(caps & {"light", "webcam_light"}) and 0 <= lux < config.DARK_LUX


def screen_text(state, timers, items):
    lines = [state]
    lines += [f"⏱ {label or 'טיימר'} {int(left) // 60}:{int(left) % 60:02d}" for left, label in timers]
    if items:
        lines.append("🛒 " + ", ".join(items))
    return "\n".join(lines)


def run(state):
    """Keeps the phone screen in step with state() -> text, and reads the light every 30 s, if the app can."""
    global lux, moved_at
    shown, sent, light_at, checked = None, 0.0, 0.0, 0.0
    while True:
        try:
            sensed = webcam_sensors()
            if "motion_active" in sensed:
                caps.add("motion")
                if sensed["motion_active"]:
                    moved_at = time.time()
            else:
                caps.discard("motion")  # stopped reporting: back to detecting every frame at once
            if "light" in sensed and "light" not in caps:  # our app's own sensor wins when it has one
                caps.add("webcam_light")
                lux = float(sensed["light"])
            else:
                caps.discard("webcam_light")
            if config.PHONE_SPEAKER and time.time() - checked > 60:  # the app may be updated or restarted: ask again
                check()
                checked = time.time()
            if "screen" in caps:
                text = state()
                if text != shown or time.time() - sent > 30:  # resend now and then: the app may have restarted
                    command("SHOW " + text)
                    shown, sent = text, time.time()
            if "light" in caps and time.time() - light_at > 30:
                lux, light_at = float(command("LIGHT")), time.time()
        except (OSError, ValueError):
            shown, checked = None, 0.0  # lost the app: ask what it can do again
            time.sleep(10)
        time.sleep(1)


def start(state):
    # always: motion comes from IP Webcam, with or without the speaker app
    threading.Thread(target=run, args=(state,), daemon=True).start()


if __name__ == "__main__":
    assert screen_text("👂 מקשיבה", [(125, "פסטה")], ["חלב", "ביצים"]) == "👂 מקשיבה\n⏱ פסטה 2:05\n🛒 חלב, ביצים"
    lux, caps = 2.0, {"speaker", "screen", "light"}
    assert dark()
    caps = {"speaker"}
    assert not dark()  # no light sensor in this app version: never dark
    assert not still()  # no phone motion support: the Mac keeps detecting every frame
    caps, moved_at = {"motion"}, time.time() - 120
    assert still()
    lux, caps = -1.0, {"light"}
    assert not dark()
    print("phone self-check ok")
