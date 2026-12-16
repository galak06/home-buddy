import base64
import time

import cv2

import config
import memory
import profiles
import openrouter

def system():
    p = profiles.PROFILES[config.PROFILE]
    return (
        f"{p['persona']} אתה מדבר עם בני הבית בעברית. "
        "מקבלים כמה תמונות רצופות ממצלמה במטבח. "
        "האזור הרלוונטי מסומן במסגרת אדומה. "
        "בדוק אם האדם או החיה שבמסגרת באמת עושים את מה שמתואר, לא רק עומדים ליד. "
        f"אם כן, כתוב משפט פתיחה אחד בעברית מדוברת: {p['opening']} "
        "אם יש במטבח שניים או יותר, התייחס לחבורה ולא לאדם אחד. "
        "תאר רק מה שבאמת רואים בתמונות, בלי להמציא חפצים. בלי להעליב. "
        "(עד 15 מילים, בלי אימוג'י.) "
        'ענה רק ב-JSON: {"doing": true/false, "say": "..."}'
    )


DAYS = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def now_text():
    # Local time on the Mac, so lines fit breakfast, lunch, Friday dinner or 2 AM snacks
    now = time.localtime()
    h = now.tm_hour
    part = "לילה" if h < 5 else "בוקר" if h < 12 else "צהריים" if h < 16 else "אחר הצהריים" if h < 18 else "ערב" if h < 22 else "לילה"
    return f"עכשיו יום {DAYS[now.tm_wday]}, השעה {h:02d}:{now.tm_min:02d} ({part}). התאם את מה שאתה אומר לשעה וליום."


def to_data_url(frame):
    small = cv2.resize(frame, (768, int(frame.shape[0] * 768 / frame.shape[1])))
    ok, jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
    return "data:image/jpeg;base64," + base64.b64encode(jpg.tobytes()).decode()


def blur_heads(frame, people):
    # Faces never leave the Mac: pixelate the top of every person box (head and shoulders)
    frame = frame.copy()
    H, W = frame.shape[:2]
    for x1, y1, x2, y2 in people:
        w, h = x2 - x1, y2 - y1
        a, b = int(max(0, x1 - 0.15 * w)), int(min(W, x2 + 0.15 * w))
        c, d = int(max(0, y1 - 0.05 * h)), int(min(H, y1 + 0.3 * h))
        if b > a and d > c:
            head = frame[c:d, a:b]
            small = cv2.resize(head, (max(1, (b - a) // 24), max(1, (d - c) // 24)))
            frame[c:d, a:b] = cv2.resize(small, (b - a, d - c), interpolation=cv2.INTER_NEAREST)
    for x1, y1, x2, y2 in config.PRIVATE_AREAS:
        area = frame[y1:y2, x1:x2]
        small = cv2.resize(area, (max(1, (x2 - x1) // 24), max(1, (y2 - y1) // 24)))
        frame[y1:y2, x1:x2] = cv2.resize(small, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)
    return frame


def marked(frame, box):
    frame = frame.copy()
    cv2.rectangle(frame, box[:2], box[2:], (0, 0, 255), 6)
    return frame


def ask(frames, activity, box, people=0, heads=()):
    crowd = f"\nמספר האנשים שהמצלמה מזהה: {people}" if people else ""
    content = [{"type": "text", "text": f"{now_text()}\nהפעולה לבדוק: {activity}{crowd}\n{memory.prompt()}"}]
    content += [{"type": "image_url", "image_url": {"url": to_data_url(marked(blur_heads(f, heads), box))}} for f in frames]
    body = {
        "model": config.VISION_MODEL,
        "messages": [{"role": "system", "content": system()}, {"role": "user", "content": content}],
        "max_tokens": 300,
        "reasoning": {"enabled": False},  # a yes/no plus one line needs no thinking, and thinking adds delay
        "response_format": {"type": "json_object"},
    }
    answer = openrouter.chat_json(body)
    return bool(answer.get("doing")), answer.get("say", "")
