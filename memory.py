"""What was said today (no repeated jokes, callbacks), and how the people at home talk (her style learns from them)."""
import json
import os
import time
from config import ROOM

LOG = os.path.join(os.path.dirname(__file__), "memory.jsonl")
STYLE = os.path.join(os.path.dirname(__file__), "household.json")  # what she learned about how they talk, kept for good
LEARN_EVERY = 20  # new sentences from the family before she updates what she learned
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


def learned():
    if not os.path.exists(STYLE):
        return {"updated": 0.0, "profile": ""}
    with open(STYLE) as f:
        return json.load(f)


def learn(force=False):
    """Folds the family's new sentences into a short lasting profile of how they talk (one cheap model call)."""
    import config
    import openrouter
    old = learned()
    if not os.path.exists(LOG):
        return False
    lines = [json.loads(line) for line in open(LOG) if line.strip()]
    new = [x["text"] for x in lines if x["who"] == PEOPLE and x["t"] > old["updated"]]
    if not new or (len(new) < LEARN_EVERY and not force):
        return False
    answer = openrouter.chat_json({
        "model": config.TALK_MODEL,
        "messages": [{"role": "user", "content":
            "את בונה פרופיל של איך שמדברים בבית מסוים, כדי שעוזרת קולית תדבר כמוהם.\n"
            f"הפרופיל עד עכשיו:\n{old['profile'] or '(ריק)'}\n\nמשפטים חדשים שבני הבית אמרו:\n" + "\n".join(new[-200:]) +
            "\n\nעדכני את הפרופיל: מילים וסלנג שחוזרים, כינויים, איך פונים אליה, אורך וטון של משפטים, נושאים שחוזרים, "
            "ושמות של אנשים אם נאמרו. שמרי את מה שעדיין נכון מהפרופיל הקודם. עד 120 מילים, בנקודות, בלי ציטוטים ארוכים "
            "ובלי מידע רגיש (בריאות, כסף, סיסמאות). החזירי JSON: {\"profile\": \"...\"}"}],
        "max_tokens": 1500,
        "reasoning": {"effort": "low"},
        "response_format": {"type": "json_object"},
        "provider": {"zdr": True, "data_collection": "deny", "order": config.TALK_PROVIDERS},
    }, timeout=60)
    if not answer.get("profile"):
        return False
    with open(STYLE + ".tmp", "w") as f:  # write then rename: a crash never leaves half a file
        json.dump({"updated": max(x["t"] for x in lines if x["who"] == PEOPLE), "profile": answer["profile"]}, f, ensure_ascii=False)
    os.replace(STYLE + ".tmp", STYLE)
    print("memory: learned how they talk:", answer["profile"][:80].replace("\n", " "))
    return True


def prompt():
    text = ""
    profile = learned()["profile"]
    if profile:
        text += f"מה למדת לאורך זמן על איך שמדברים אצלנו בבית:\n{profile}\n"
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
