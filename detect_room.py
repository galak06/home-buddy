"""Look at one camera frame and print which room it is, in Hebrew without "ה" (setup.sh saves it as ROOM)."""
import base64
import os
import re
import sys
import time

import numpy as np

import cv2

import config
import openrouter
import vision


def guess(frame):
    # A tiny picture is enough to tell a kitchen from a living room, and nobody can be recognized in it
    small = cv2.resize(vision.blur_heads(frame.copy(), []), (256, int(frame.shape[0] * 256 / frame.shape[1])))
    ok, jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
    body = {
        "model": config.VISION_MODEL,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": 'איזה חדר בבית זה? ענה ב-JSON: {"room": "..."} במילה אחת בעברית בלי ה הידיעה, למשל מטבח, סלון, משרד, חדר ילדים, חדר שינה, מרפסת. אם התמונה חשוכה או שאי אפשר לדעת, החזר room ריק.'},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpg.tobytes()).decode()}},
        ]}],
        "max_tokens": 50,
        "reasoning": {"enabled": False},
        "response_format": {"type": "json_object"},
    }
    return clean(openrouter.chat_json(body).get("room", ""))


def clean(room):
    # Only Hebrew letters and spaces, without a leading "ה", so lines read במטבח / הסלון
    room = re.sub(r"[^א-ת ]", "", room).strip()
    if len(room.split()) > 2:
        return ""  # a sentence, not a room name ("לא ניתן לזהות")
    return room[1:] if room.startswith("ה") and len(room) > 3 else room


CHECK_SECONDS = 15
MOVED = 40  # mean gray change (0-255) of a tiny frame that means the camera now looks at something else


def thumb(frame):
    return cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (32, 18)).astype(np.float32)


def moved(a, b):
    return float(np.abs(a - b).mean()) > MOVED


def save(room):
    # ROOM in .env, the same file setup.sh writes
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    lines = [l for l in open(path) if not l.startswith("ROOM=")] if os.path.exists(path) else []
    with open(path, "w") as f:
        f.writelines(lines + [f"ROOM={room}\n"])


def watch(get_frame):
    """Checks the room at start and whenever the picture changes for good; a new room is saved and she restarts in it."""
    ref, last, check, maybe = None, None, True, ""
    while True:
        time.sleep(CHECK_SECONDS)
        frame = get_frame()
        if frame is None:
            continue
        now = thumb(frame)
        if ref is not None and moved(now, ref) and last is not None and not moved(now, last):
            check = True  # changed and then stayed: the phone was moved (a person walking by does not stay)
        last = now
        if not check:
            continue
        check, ref = False, now
        try:
            room = guess(frame)
        except Exception as e:
            print(f"room: check failed ({e})")
            continue
        if room and room != config.ROOM and room != maybe:
            maybe, check = room, True  # one more look before moving: a single odd answer must not restart her
            continue
        if room and room != config.ROOM:
            print(f"room: now in the {room} (was {config.ROOM}), restarting")
            save(room)
            os.execv(sys.executable, [sys.executable, "-u"] + sys.argv)  # every line is built with the room at start


if __name__ == "__main__":
    a = np.zeros((90, 160, 3), np.uint8)
    b = np.full((90, 160, 3), 200, np.uint8)
    assert moved(thumb(a), thumb(b)) and not moved(thumb(a), thumb(a))
    assert clean("המטבח") == "מטבח" and clean("סלון.") == "סלון" and clean("kitchen") == "" and clean("הול") == "הול" and clean("לא ניתן לזהות") == ""
    cap = cv2.VideoCapture(config.CAMERA_URL)
    ok, frame = cap.read()
    cap.release()
    print(guess(frame) if ok else "")
