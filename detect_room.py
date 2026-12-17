"""Look at one camera frame and print which room it is, in Hebrew without "ה" (setup.sh saves it as ROOM)."""
import base64
import re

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


if __name__ == "__main__":
    assert clean("המטבח") == "מטבח" and clean("סלון.") == "סלון" and clean("kitchen") == "" and clean("הול") == "הול" and clean("לא ניתן לזהות") == ""
    cap = cv2.VideoCapture(config.CAMERA_URL)
    ok, frame = cap.read()
    cap.release()
    print(guess(frame) if ok else "")
