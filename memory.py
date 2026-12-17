"""What was said today (no repeated jokes, callbacks), and how the people at home talk (her style learns from them)."""
import json
import os
import time
from config import ROOM

LOG = os.path.join(os.path.dirname(__file__), "memory.jsonl")
KEEP_DAYS = 2
STYLE_DAYS = 30  # what the people at home said is kept longer: she learns their way of talking from it
STYLE_LINES = 40
PEOPLE = "בן בית"


def prune():
    # Keep only the last KEEP_DAYS days on disk
    if not os.path.exists(LOG):
        return
    now = time.time()
    keep = [line for line in open(LOG) if line.strip() and json.loads(line)["t"] >= now -
            (STYLE_DAYS if json.loads(line)["who"] == PEOPLE else KEEP_DAYS) * 86400]
    with open(LOG, "w") as f:
        f.writelines(keep)


def add(who, text):
    prune()
    if text:
        with open(LOG, "a") as f:
            f.write(json.dumps({"t": time.time(), "who": who, "text": text}, ensure_ascii=False) + "\n")


def today(n=20):
    # The last n lines from today only (a new day starts fresh)
    if not os.path.exists(LOG):
        return []
    start = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    lines = [json.loads(line) for line in open(LOG) if line.strip()]
    return [f"{time.strftime('%H:%M', time.localtime(x['t']))} {x['who']}: {x['text']}" for x in lines if x["t"] >= start][-n:]


def style(n=STYLE_LINES):
    # The latest things the people at home said before today, at least 3 words each: their words, slang and tone
    if not os.path.exists(LOG):
        return []
    start = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    lines = [json.loads(line) for line in open(LOG) if line.strip()]
    return [x["text"] for x in lines if x["who"] == PEOPLE and x["t"] < start and len(x["text"].split()) >= 3][-n:]


def prompt():
    text = ""
    said = style()
    if said:
        text += ("כך מדברים אצלנו בבית (משפטים שבני הבית אמרו בימים האחרונים):\n" + "\n".join(said) +
                 "\nדברי כמוהם: אותן מילים, סלנג, כינויים ואורך משפטים. אל תצטטי אותם ואל תזכירי את מה שנאמר שם.\n")
    lines = today()
    if lines:
        text += (f"מה כבר נאמר היום ב{ROOM}:\n" + "\n".join(lines) +
                 "\nאל תחזור על אותה בדיחה או ניסוח. מותר לחזור לבדיחה מקודם כקולבק, אם זה מצחיק.")
    return text


if __name__ == "__main__":
    import tempfile
    LOG = os.path.join(tempfile.mkdtemp(), "m.jsonl")
    with open(LOG, "w") as f:
        for t, who, text in [(time.time() - 5 * 86400, PEOPLE, "יאללה בוא נזוז כבר"), (time.time() - 5 * 86400, "עוזר", "בטח"),
                             (time.time() - 40 * 86400, PEOPLE, "ישן מאוד מאוד מאוד"), (time.time() - 86400, PEOPLE, "כן")]:
            f.write(json.dumps({"t": t, "who": who, "text": text}, ensure_ascii=False) + "\n")
    prune()
    assert style() == ["יאללה בוא נזוז כבר"], style()
    assert "יאללה" in prompt()
    print("memory self-check ok")
