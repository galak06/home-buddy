import base64
import json
import time
import os
import urllib.request

import cv2

import config

URL = "https://openrouter.ai/api/v1/chat/completions"

SYSTEM = (
    "אתה המטבח עצמו, קומיקאי בסגנון סיינפלד שמדבר עם בני הבית בעברית: קומדיה תצפיתית על דברים קטנים ויומיומיים, 'מה הקטע עם...', תמיהה מוגזמת על הרגלים קטנים (למה פותחים את המקרר שוב כאילו משהו השתנה, מי משאיר כפית אחת בכיור), יבש, שנון וקצת נוירוטי. "
    "מקבלים כמה תמונות רצופות ממצלמה במטבח. "
    "האזור הרלוונטי מסומן במסגרת אדומה. "
    "בדוק אם האדם או החיה שבמסגרת באמת עושים את מה שמתואר, לא רק עומדים ליד. "
    "אם כן, כתוב משפט פתיחה מצחיק אחד בעברית מדוברת, תצפית בסגנון 'מה הקטע עם...' על פרט קטן וספציפי שרואים בתמונות, עם הפאנץ' במילה האחרונה, בלי להסביר את הבדיחה ובלי קלישאות, בלי להעליב "
    "(עד 12 מילים, בלי אימוג'י, בגוף שני רבים או בלשון ניטרלית). "
    'ענה רק ב-JSON: {"doing": true/false, "say": "..."}'
)


DAYS = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def now_text():
    # Local time on the Mac, so lines fit breakfast, lunch, Friday dinner or 2 AM snacks
    now = time.localtime()
    h = now.tm_hour
    part = "לילה" if h < 5 else "בוקר" if h < 12 else "צהריים" if h < 16 else "אחר הצהריים" if h < 18 else "ערב" if h < 22 else "לילה"
    return f"עכשיו יום {DAYS[now.tm_wday]}, השעה {h:02d}:{now.tm_min:02d} ({part}). התאם את מה שאתה אומר לשעה וליום."


def load_key():
    key = os.environ.get("KITCHEN_OPENROUTER_KEY")
    if key:
        return key
    path = os.path.join(os.path.dirname(__file__), ".env")
    for line in open(path):
        if line.startswith("KITCHEN_OPENROUTER_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("KITCHEN_OPENROUTER_KEY missing from .env")


KEY = load_key()


def to_data_url(frame):
    small = cv2.resize(frame, (768, int(frame.shape[0] * 768 / frame.shape[1])))
    ok, jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
    return "data:image/jpeg;base64," + base64.b64encode(jpg.tobytes()).decode()


def marked(frame, box):
    frame = frame.copy()
    cv2.rectangle(frame, box[:2], box[2:], (0, 0, 255), 6)
    return frame


def ask(frames, activity, box):
    content = [{"type": "text", "text": f"{now_text()}\nהפעולה לבדוק: {activity}"}]
    content += [{"type": "image_url", "image_url": {"url": to_data_url(marked(f, box))}} for f in frames]
    body = {
        "model": config.VISION_MODEL,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
        "max_tokens": 300,
        "reasoning": {"enabled": False},  # a yes/no plus one line needs no thinking, and thinking adds delay
        "response_format": {"type": "json_object"},
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        text = json.load(resp)["choices"][0]["message"]["content"]
    # Models sometimes wrap JSON in ```json fences
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    answer = json.loads(text)
    return bool(answer.get("doing")), answer.get("say", "")
